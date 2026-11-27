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
import subprocess
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from mcp.server.mcpserver import MCPServer
from openai import BadRequestError, OpenAI

from agent_orchestator import config

config.cargar()

MODELOS = {
    "codigo": config.get("MODELO_CODIGO"),
    "codigo_pro": config.get("MODELO_CODIGO_PRO"),
    "analisis": config.get("MODELO_ANALISIS"),
}
MAX_CHARS_CONTEXTO = int(config.get("MAX_CHARS_CONTEXTO"))
MAX_TOKENS_SALIDA = int(config.get("MAX_TOKENS_SALIDA"))
PERMITIR_PRO = config.get("PERMITIR_PRO").strip().lower() in ("1", "true", "si", "yes")
INTENTOS_FLASH_ANTES_DE_PRO = 2
_intentos: dict[tuple, int] = {}  # (raiz, archivos_salida) -> llamadas con flash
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


def _llamar(perfil: str, system: str, user: str, max_tokens: int | None = None) -> tuple[str, dict]:
    modelo = MODELOS[perfil]
    t0 = time.time()
    tope = max_tokens or MAX_TOKENS_SALIDA

    def _pedir(tope_tokens: int):
        return _get_cliente().chat.completions.create(
            model=modelo,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=tope_tokens,
            temperature=0.2,
            extra_body={"usage": {"include": True}},
        )

    try:
        resp = _pedir(tope)
    except BadRequestError as e:
        # Si el modelo no acepta un tope tan alto, reintenta una vez con 16000
        if tope > 16000 and "token" in str(e).lower():
            resp = _pedir(16000)
        else:
            raise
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
        "cortada": resp.choices[0].finish_reason == "length",
    }
    return texto, registro


def _est(texto: str) -> int:
    """Estimacion de tokens de Claude (~4 caracteres por token)."""
    return (len(texto) + 3) // 4


def _registrar(reg: dict, evitado_out: int = 0, evitado_in: int = 0,
               extra_out: int = 0, extra_in: int = 0) -> None:
    """Guarda la llamada con la estimacion de tokens de Opus ahorrados.

    evitado_out: tokens que Opus NO tuvo que escribir (codigo generado por el worker).
    evitado_in:  tokens que Opus NO tuvo que leer (archivos que leyo el worker).
    extra_out:   tokens que Opus SI escribio para delegar (la especificacion).
    extra_in:    tokens que Opus SI leyo de vuelta (el resultado de la herramienta).
    """
    reg.update(opus_out_evitado=evitado_out, opus_in_evitado=evitado_in,
               opus_out_extra=extra_out, opus_in_extra=extra_in)
    _log(reg)


def _ahorro_neto(r: dict) -> tuple[int, int]:
    """(salida, entrada) netas ahorradas. Registros viejos: se estima con los tokens del worker."""
    if "opus_out_evitado" in r:
        return (r["opus_out_evitado"] - r["opus_out_extra"],
                r["opus_in_evitado"] - r["opus_in_extra"])
    if r.get("perfil", "").startswith("codigo"):
        return (r.get("tokens_salida") or 0, 0)
    if r.get("perfil") == "analisis":
        return (0, r.get("tokens_entrada") or 0)
    return (0, 0)


def _usd_opus(out_tok: int, in_tok: int) -> float:
    return (out_tok * float(config.get("PRECIO_OPUS_SALIDA"))
            + in_tok * float(config.get("PRECIO_OPUS_ENTRADA"))) / 1_000_000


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
    txt = (
        f"modelo={reg['modelo']} | tokens in/out={reg['tokens_entrada']}/"
        f"{reg['tokens_salida']} | costo={costo} | {reg['segundos']}s"
    )
    if "opus_out_evitado" in reg:
        out_n, in_n = _ahorro_neto(reg)
        txt += f" | ahorro Opus ~{out_n} out / ~{in_n} in tok"
    return txt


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
        dificultad: "normal" (flash, muy barato) o "alta" (pro, ~8x mas caro). "alta" solo se
            acepta despues de 2 intentos fallidos con flash sobre los mismos archivos_salida;
            antes de eso se usa flash igual. Puede estar deshabilitado con PERMITIR_PRO=false.

    Devuelve un resumen: archivos escritos, notas del worker y costo. No devuelve el codigo:
    revisalo leyendo los archivos o con git diff.
    """
    raiz = _raiz(raiz_proyecto)
    clave = (str(raiz), tuple(sorted(_norm(r) for r in archivos_salida)))
    previos = _intentos.get(clave, 0)
    aviso_pro = ""
    if dificultad == "alta" and not PERMITIR_PRO:
        aviso_pro = "AVISO: modelo pro deshabilitado (PERMITIR_PRO=false); se uso flash."
    elif dificultad == "alta" and previos < INTENTOS_FLASH_ANTES_DE_PRO:
        aviso_pro = (f"AVISO: el pro solo se habilita despues de {INTENTOS_FLASH_ANTES_DE_PRO} "
                     f"intentos con flash sobre estos archivos (llevas {previos}); se uso flash.")
    perfil = "codigo_pro" if dificultad == "alta" and not aviso_pro else "codigo"
    if perfil == "codigo":
        _intentos[clave] = previos + 1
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
    # Lo que Opus escribio para delegar (argumentos de la herramienta)
    spec = tarea + json.dumps([archivos_salida, archivos_contexto, raiz_proyecto, dificultad])

    if not archivos:
        if reg["cortada"]:
            resultado = (f"ERROR: RESPUESTA CORTADA en el tope de {MAX_TOKENS_SALIDA} tokens, "
                         "no se escribio nada. Dividi la tarea en menos archivos por llamada.")
        else:
            resultado = (
                "ERROR: el worker no devolvio archivos en el formato esperado.\n"
                f"Respuesta (recortada):\n{texto[:800]}"
            )
        if aviso_pro:
            resultado += "\n" + aviso_pro
        _registrar(reg, extra_out=_est(spec), extra_in=_est(resultado))
        return f"{_costo_txt(reg)}\n{resultado}"

    escritos, rechazados, codigo_escrito = [], [], ""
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
        codigo_escrito += contenido

    salida = ["OK" if escritos else "SIN CAMBIOS", "{COSTO}"]
    salida.append("Escritos: " + (", ".join(escritos) or "ninguno"))
    if rechazados:
        salida.append("Rechazados (fuera de archivos_salida): " + ", ".join(rechazados))
    faltantes = permitidos - {_norm(r) for r in archivos}
    if faltantes:
        salida.append("No devueltos por el worker: " + ", ".join(sorted(faltantes)))
    if notas:
        salida.append("Notas del worker:\n" + notas)
    if reg["cortada"]:
        salida.append(f"RESPUESTA CORTADA: el worker llego al tope de {MAX_TOKENS_SALIDA} tokens de salida. "
            "Los archivos incompletos NO se escribieron. Dividi la tarea en menos archivos "
            "por llamada (o subi MAX_TOKENS_SALIDA).")
    if aviso_pro:
        salida.append(aviso_pro)
    resultado = "\n".join(salida)
    _registrar(reg, evitado_out=_est(codigo_escrito),
               extra_out=_est(spec), extra_in=_est(resultado) + 40)
    return resultado.replace("{COSTO}", _costo_txt(reg), 1)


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
    texto, reg = _llamar("analisis", system, user)
    if reg["cortada"]:
        texto += "\n\n[RESPUESTA CORTADA por el tope de tokens: hace una pregunta mas acotada]"
    extra = f"\n(Omitidos: {', '.join(omitidos[:20])})" if omitidos else ""
    spec = pregunta + json.dumps([archivos, patrones_glob, raiz_proyecto])
    cuerpo = f"archivos leidos={len(bloques)}{extra}\n\n{texto}"
    _registrar(reg, evitado_in=_est("".join(bloques)),
               extra_out=_est(spec), extra_in=_est(cuerpo) + 40)
    return f"{_costo_txt(reg)} | {cuerpo}"


@mcp.tool()
def correr_tests(raiz_proyecto: str, comando: str | None = None, timeout_seg: int = 600) -> str:
    """Corre los tests del proyecto y devuelve SOLO un resumen corto (no la salida completa).

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto.
        comando: comando de tests. Si se omite, se detecta (pytest / npm test / go test / cargo test).
            Solo se aceptan comandos que empiecen con un runner de tests conocido.
        timeout_seg: tiempo maximo de ejecucion.

    Devuelve: PASARON / FALLARON, la linea de resumen y, si falla, los errores clave
    (recortados). Usalo en vez de correr los tests con Bash para ahorrar contexto.
    """
    raiz = _raiz(raiz_proyecto)
    cmd = (comando or _detectar_tests(raiz) or "").strip()
    if not cmd:
        return "ERROR: no detecte como correr los tests. Pasa `comando` (ej. 'python -m pytest')."
    if re.search(r"[;&|`$<>\n]", cmd):
        return "ERROR: el comando no puede encadenar ni redirigir (; & | ` $ < >). Pasa un solo comando de tests."
    if not cmd.lower().startswith(_PREFIJOS_TESTS):
        return ("ERROR: comando no permitido por seguridad. Debe empezar con: "
                + ", ".join(_PREFIJOS_TESTS) + ". (Agrega otros en TESTS_PREFIJOS_EXTRA)")
    t0 = time.time()
    try:
        r = subprocess.run(cmd, shell=True, cwd=raiz, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=timeout_seg)
    except subprocess.TimeoutExpired:
        return f"FALLARON: timeout de {timeout_seg}s con `{cmd}`."
    salida = ((r.stdout or "") + "\n" + (r.stderr or "")).replace("\r\n", "\n")
    resumen = _resumir_tests(salida, r.returncode)
    estado = "PASARON" if r.returncode == 0 else f"FALLARON (exit {r.returncode})"
    texto = f"{estado} | `{cmd}` | {round(time.time() - t0, 1)}s\n{resumen}"
    _registrar(
        {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "perfil": "tests",
         "modelo": "local-tests", "tokens_entrada": 0, "tokens_salida": 0, "costo_usd": 0.0,
         "segundos": round(time.time() - t0, 1), "cortada": False},
        evitado_in=max(0, _est(salida) - _est(texto)),
    )
    return texto


_PREFIJOS_TESTS = tuple(
    ["pytest", "python -m pytest", "python3 -m pytest", "py -m pytest", "uv run pytest",
     "poetry run pytest", "npm test", "npm run test", "pnpm test", "yarn test", "npx vitest",
     "npx jest", "go test", "cargo test", "dbt test", "dbt build", "ruff", "python -m unittest"]
    + [x.strip().lower() for x in os.getenv("TESTS_PREFIJOS_EXTRA", "").split(",") if x.strip()]
)


def _detectar_tests(raiz: Path) -> str | None:
    if any((raiz / f).exists() for f in ("pytest.ini", "conftest.py", "tests", "test")) or \
            "pytest" in ((raiz / "pyproject.toml").read_text(encoding="utf-8", errors="replace")
                         if (raiz / "pyproject.toml").exists() else ""):
        py = "python" if os.name == "nt" else "python3"
        return f"{py} -m pytest -q --tb=short -p no:cacheprovider"
    if (raiz / "package.json").exists():
        return "npm test --silent"
    if (raiz / "go.mod").exists():
        return "go test ./..."
    if (raiz / "Cargo.toml").exists():
        return "cargo test -q"
    return None


def _resumir_tests(salida: str, codigo: int, max_chars: int = 2500) -> str:
    lineas = [l for l in salida.splitlines() if l.strip()]
    # linea de resumen tipica (pytest: "3 failed, 10 passed in 0.5s"; jest/go/cargo similares)
    resumen = next((l.strip(" =") for l in reversed(lineas)
                    if re.search(r"\b(passed|failed|error|ok|FAIL|PASS|tests?)\b", l)), "")
    if codigo == 0:
        return resumen or "(sin linea de resumen)"
    claves = [l for l in lineas if re.match(
        r"^(FAILED|ERROR|E\s|>\s|FAIL|---\s*FAIL|.*Error:|.*error\[|.*assert)", l.strip())]
    if not claves:  # sin patron conocido: ultimas lineas
        claves = lineas[-30:]
    cuerpo = "\n".join(claves)
    if len(cuerpo) > max_chars:
        cuerpo = cuerpo[:max_chars] + "\n... (recortado)"
    return f"{resumen}\n{cuerpo}".strip()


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
    gasto = sum(m["usd"] for m in por_modelo.values())
    lineas.append(f"TOTAL workers: USD {gasto:.4f}")

    # --- ahorro de Claude ---
    ev_out = sum(r.get("opus_out_evitado", _ahorro_neto(r)[0]) for r in regs)
    ev_in = sum(r.get("opus_in_evitado", _ahorro_neto(r)[1]) for r in regs)
    ex_out = sum(r.get("opus_out_extra", 0) for r in regs)
    ex_in = sum(r.get("opus_in_extra", 0) for r in regs)
    neto_out, neto_in = ev_out - ex_out, ev_in - ex_in
    usd_opus = _usd_opus(neto_out, neto_in)
    lineas += [
        "",
        "Ahorro estimado de Claude (Opus):",
        f"- Salida evitada:  {ev_out:>9,} tok  (codigo que escribieron los workers)",
        f"- Entrada evitada: {ev_in:>9,} tok  (archivos que leyeron los workers)",
        f"- Costo de delegar: +{ex_out:,} salida / +{ex_in:,} entrada (specs y resultados)",
        f"- NETO: {neto_out:,} tok de salida y {neto_in:,} de entrada",
        f"- Equivalente a precio API de Opus: USD {usd_opus:.4f}  vs  workers USD {gasto:.4f}"
        f"  ->  ahorro neto USD {usd_opus - gasto:.4f}",
        "  (estimado: ~4 caracteres por token; no incluye lo que Opus lee al revisar el codigo)",
    ]
    lineas.append(f"\nUltimas {min(ultimos, len(regs))}:")
    for r in regs[-ultimos:]:
        lineas.append(f"- {r['fecha']} [{r['perfil']}] {_costo_txt(r)}")
    return "\n".join(lineas)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
