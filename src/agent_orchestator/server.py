"""Servidor MCP "workers".

Claude Code (Opus) es el orquestador. Este servidor le da herramientas para
delegar trabajo a modelos baratos via OpenRouter:

- delegar_codigo:   un worker (DeepSeek) escribe/modifica archivos concretos.
- delegar_analisis: un worker de mucho contexto (Gemini) lee archivos y responde.
- ver_costos:       resumen de tokens y costo de lo delegado.
"""
from __future__ import annotations

import glob as globmod
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from openai import OpenAI

from agent_orchestator import config

config.cargar()

MODELOS = {
    "codigo": config.get("MODELO_CODIGO"),
    "codigo_pro": config.get("MODELO_CODIGO_PRO"),
    "analisis": config.get("MODELO_ANALISIS"),
}
MAX_CHARS_CONTEXTO = int(config.get("MAX_CHARS_CONTEXTO"))
MAX_BYTES_ARCHIVO = 300_000  # archivos mas grandes se saltean en el analisis
LOG_COSTOS = config.LOG_COSTOS

mcp = MCPServer("workers")
_cliente: OpenAI | None = None


# ----------------------------------------------------------------- utilidades
def _get_cliente() -> OpenAI:
    global _cliente
    if _cliente is None:
        key = os.getenv("OPENROUTER_API_KEY", "")
        if not config.key_valida(key):
            raise RuntimeError(
                f"Falta OPENROUTER_API_KEY en {config.ENV_FILE}. Corre: agent-orchestator setup"
            )
        _cliente = OpenAI(
            base_url="https://openrouter.ai/api/v1",
            api_key=key,
            default_headers={"X-Title": "agent-orchestator"},
        )
    return _cliente


def _log(registro: dict) -> None:
    LOG_COSTOS.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_COSTOS, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def _llamar(perfil: str, system: str, user: str, max_tokens: int = 16000) -> tuple[str, dict]:
    modelo = MODELOS[perfil]
    t0 = time.time()
    resp = _get_cliente().chat.completions.create(
        model=modelo,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        max_tokens=max_tokens,
        temperature=0.2,
        extra_body={"usage": {"include": True}},
    )
    texto = (resp.choices[0].message.content or "").replace("\r\n", "\n")
    u = resp.usage
    registro = {
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "perfil": perfil,
        "modelo": resp.model or modelo,
        "tokens_entrada": getattr(u, "prompt_tokens", None),
        "tokens_salida": getattr(u, "completion_tokens", None),
        "costo_usd": getattr(u, "cost", None),
        "segundos": round(time.time() - t0, 1),
    }
    _log(registro)
    return texto, registro


def _raiz(raiz_proyecto: str) -> Path:
    raiz = Path(raiz_proyecto).expanduser().resolve()
    if not raiz.is_dir():
        raise ValueError(f"raiz_proyecto no existe o no es carpeta: {raiz}")
    return raiz


def _dentro(raiz: Path, rel: str) -> Path:
    """Resuelve una ruta relativa y garantiza que quede dentro de la raiz."""
    p = (raiz / rel).resolve()
    if p != raiz and raiz not in p.parents:
        raise ValueError(f"Ruta fuera del proyecto: {rel}")
    return p


def _norm(rel: str) -> str:
    """Normaliza una ruta relativa: barras '/' y sin prefijo './'."""
    rel = rel.strip().replace("\\", "/")
    while rel.startswith("./"):
        rel = rel[2:]
    return rel


def _leer(p: Path) -> str:
    return p.read_text(encoding="utf-8", errors="replace")


def _bloque(rel: str, contenido: str) -> str:
    return f"=== FILE: {rel} ===\n{contenido}\n=== END FILE ===\n"


_PATRON_ARCHIVO = re.compile(
    r"^=== FILE: (.+?) ===[ \t]*\n(.*?)^=== END FILE ===", re.S | re.M
)
_PATRON_NOTAS = re.compile(r"^=== NOTAS ===\s*\n(.*)\Z", re.S | re.M)


def _sacar_fences(contenido: str) -> str:
    """Si el modelo envolvio el archivo en ```...```, lo saca."""
    lineas = contenido.strip("\n").split("\n")
    if len(lineas) >= 2 and lineas[0].startswith("```") and lineas[-1].strip() == "```":
        return "\n".join(lineas[1:-1])
    return contenido


def parsear_archivos(texto: str) -> tuple[dict[str, str], str]:
    archivos = {}
    for m in _PATRON_ARCHIVO.finditer(texto):
        ruta = _norm(m.group(1).strip().strip("`"))
        contenido = _sacar_fences(m.group(2))
        if not contenido.endswith("\n"):
            contenido += "\n"
        archivos[ruta] = contenido
    notas_m = _PATRON_NOTAS.search(texto)
    notas = notas_m.group(1).strip() if notas_m else ""
    return archivos, notas


def _costo_txt(reg: dict) -> str:
    c = reg.get("costo_usd")
    costo = f"USD {c:.5f}" if isinstance(c, (int, float)) else "s/d"
    return (
        f"modelo={reg['modelo']} | tokens in/out={reg['tokens_entrada']}/"
        f"{reg['tokens_salida']} | costo={costo} | {reg['segundos']}s"
    )


SYSTEM_CODIGO = """Sos un programador senior que ejecuta UNA tarea concreta asignada por un orquestador.

Reglas estrictas:
- Devolve SOLO archivos completos, en este formato exacto (sin texto antes):
=== FILE: ruta/relativa.ext ===
<contenido completo del archivo>
=== END FILE ===
- Solo podes escribir los archivos listados como "Archivos de salida permitidos".
- Siempre el contenido COMPLETO del archivo, nunca fragmentos ni "...resto igual".
- No uses bloques ``` dentro del formato.
- Respeta firmas, nombres y estilo existentes. Codigo claro, con manejo de errores razonable.
- Al final, opcionalmente, una seccion:
=== NOTAS ===
<2-5 lineas: supuestos, dudas o cosas que el orquestador deberia revisar>"""


# ---------------------------------------------------------------- herramientas
@mcp.tool()
def delegar_codigo(
    raiz_proyecto: str,
    tarea: str,
    archivos_salida: list[str],
    archivos_contexto: list[str] | None = None,
    dificultad: str = "normal",
) -> str:
    """Delega a un modelo barato (DeepSeek) escribir o modificar archivos de codigo.

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto (tu directorio de trabajo).
        tarea: especificacion autosuficiente: que hacer, firmas, comportamiento esperado,
            restricciones, casos borde y, si es un reintento, el error exacto de los tests.
        archivos_salida: rutas relativas que el worker puede crear/reescribir (las unicas que se escriben).
        archivos_contexto: rutas relativas de solo lectura que el worker necesita ver (tests, interfaces, etc).
        dificultad: "normal" (modelo flash, muy barato) o "alta" (modelo pro, para logica compleja).

    Devuelve un resumen: archivos escritos, notas del worker y costo. No devuelve el codigo:
    revisalo leyendo los archivos o con git diff.
    """
    raiz = _raiz(raiz_proyecto)
    perfil = "codigo_pro" if dificultad == "alta" else "codigo"
    permitidos = {_norm(r) for r in archivos_salida}
    if not permitidos:
        return "ERROR: archivos_salida no puede estar vacio."

    partes = [f"# Tarea\n{tarea}\n", "# Archivos de salida permitidos"]
    partes += [f"- {r}" for r in sorted(permitidos)]
    partes.append("")

    total = 0
    for rel in sorted(permitidos):
        p = _dentro(raiz, rel)
        if p.is_file():
            c = _leer(p)
            total += len(c)
            partes.append("# Contenido actual (a modificar)\n" + _bloque(rel, c))
    for rel in archivos_contexto or []:
        p = _dentro(raiz, rel)
        if not p.is_file():
            partes.append(f"(contexto no encontrado: {rel})")
            continue
        c = _leer(p)
        total += len(c)
        if total > MAX_CHARS_CONTEXTO:
            partes.append(f"(contexto omitido por tamanio: {rel})")
            continue
        partes.append("# Contexto (solo lectura)\n" + _bloque(rel, c))

    texto, reg = _llamar(perfil, SYSTEM_CODIGO, "\n".join(partes))
    archivos, notas = parsear_archivos(texto)

    if not archivos:
        return (
            "ERROR: el worker no devolvio archivos en el formato esperado.\n"
            f"{_costo_txt(reg)}\nRespuesta (recortada):\n{texto[:800]}"
        )

    escritos, rechazados = [], []
    for rel, contenido in archivos.items():
        rel_norm = _norm(rel)
        if rel_norm not in permitidos:
            rechazados.append(rel)
            continue
        p = _dentro(raiz, rel_norm)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(contenido)
        escritos.append(f"{rel_norm} ({contenido.count(chr(10))} lineas)")

    salida = ["OK" if escritos else "SIN CAMBIOS", _costo_txt(reg)]
    salida.append("Escritos: " + (", ".join(escritos) or "ninguno"))
    if rechazados:
        salida.append("Rechazados (fuera de archivos_salida): " + ", ".join(rechazados))
    faltantes = permitidos - {_norm(r) for r in archivos}
    if faltantes:
        salida.append("No devueltos por el worker: " + ", ".join(sorted(faltantes)))
    if notas:
        salida.append("Notas del worker:\n" + notas)
    return "\n".join(salida)


@mcp.tool()
def delegar_analisis(
    raiz_proyecto: str,
    pregunta: str,
    archivos: list[str] | None = None,
    patrones_glob: list[str] | None = None,
) -> str:
    """Delega a un modelo de mucho contexto (Gemini) leer muchos archivos y responder.

    Usalo para entender una base de codigo grande, buscar donde se hace algo,
    resumir modulos o revisar consistencia, sin gastar contexto del orquestador.

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto.
        pregunta: que queres saber; pedi la respuesta con rutas y nombres concretos.
        archivos: rutas relativas puntuales.
        patrones_glob: patrones relativos, ej. ["src/**/*.py", "models/**/*.sql"].
    """
    raiz = _raiz(raiz_proyecto)
    rutas: list[str] = list(archivos or [])
    for patron in patrones_glob or []:
        for p in sorted(globmod.glob(str(raiz / patron), recursive=True)):
            if Path(p).is_file():
                rutas.append(str(Path(p).resolve().relative_to(raiz)).replace("\\", "/"))

    vistos, bloques, omitidos, total = set(), [], [], 0
    for rel in rutas:
        if rel in vistos:
            continue
        vistos.add(rel)
        p = _dentro(raiz, rel)
        if not p.is_file() or p.stat().st_size > MAX_BYTES_ARCHIVO:
            omitidos.append(rel)
            continue
        c = _leer(p)
        if total + len(c) > MAX_CHARS_CONTEXTO:
            omitidos.append(rel)
            continue
        total += len(c)
        bloques.append(_bloque(rel, c))

    if not bloques:
        return "ERROR: no se pudo leer ningun archivo (revisa rutas/patrones)."

    system = (
        "Sos un analista de codigo. Responde la pregunta usando SOLO los archivos dados. "
        "Se concreto: cita rutas, funciones y lineas relevantes. Si algo no esta en los "
        "archivos, decilo. Respuesta breve y estructurada."
    )
    user = f"# Pregunta\n{pregunta}\n\n# Archivos\n" + "\n".join(bloques)
    texto, reg = _llamar("analisis", system, user, max_tokens=8000)
    extra = f"\n(Omitidos: {', '.join(omitidos[:20])})" if omitidos else ""
    return f"{_costo_txt(reg)} | archivos leidos={len(bloques)}{extra}\n\n{texto}"


@mcp.tool()
def ver_costos(ultimos: int = 10) -> str:
    """Resumen de tokens y costo de todo lo delegado a los workers, y las ultimas llamadas."""
    if not LOG_COSTOS.exists():
        return "Todavia no hay llamadas registradas."
    regs = [json.loads(l) for l in LOG_COSTOS.read_text(encoding="utf-8").splitlines() if l.strip()]
    por_modelo = defaultdict(lambda: {"llamadas": 0, "in": 0, "out": 0, "usd": 0.0})
    for r in regs:
        m = por_modelo[r["modelo"]]
        m["llamadas"] += 1
        m["in"] += r.get("tokens_entrada") or 0
        m["out"] += r.get("tokens_salida") or 0
        m["usd"] += r.get("costo_usd") or 0.0
    lineas = ["Totales por modelo:"]
    for modelo, m in sorted(por_modelo.items()):
        lineas.append(
            f"- {modelo}: {m['llamadas']} llamadas, {m['in']}/{m['out']} tokens, USD {m['usd']:.4f}"
        )
    lineas.append(f"TOTAL: USD {sum(m['usd'] for m in por_modelo.values()):.4f}")
    lineas.append(f"\nUltimas {min(ultimos, len(regs))}:")
    for r in regs[-ultimos:]:
        lineas.append(f"- {r['fecha']} [{r['perfil']}] {_costo_txt(r)}")
    return "\n".join(lineas)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
