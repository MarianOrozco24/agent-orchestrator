"""Servidor MCP "workers".

Claude Code (Opus) es el orquestador. Este servidor le da herramientas para
delegar trabajo a modelos baratos via OpenRouter:

- delegar_codigo:   un worker (DeepSeek) escribe/modifica archivos concretos.
- leer_codigo:      un worker barato (Gemini Flash) lee archivos y responde (ubicar, resumir).
- analisis_profundo: un modelo analitico caro (Gemini Hydrogen). Solo para Opus, con motivo
                    y tope diario en USD.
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
    "lectura": config.get("MODELO_LECTURA"),
    "analisis_profundo": config.get("MODELO_ANALISIS_PROFUNDO"),
}
PERFILES_LECTURA = ("analisis", "lectura", "analisis_profundo")  # "analisis" = registros viejos
MAX_CHARS_CONTEXTO = int(config.get("MAX_CHARS_CONTEXTO"))
MAX_TOKENS_SALIDA = int(config.get("MAX_TOKENS_SALIDA"))
MAX_TOKENS_LECTURA = int(config.get("MAX_TOKENS_LECTURA"))
MAX_TOKENS_ANALISIS = int(config.get("MAX_TOKENS_ANALISIS"))
MAX_USD_ANALISIS_DIA = float(config.get("MAX_USD_ANALISIS_DIA") or 0)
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
            # HTTP-Referer + X-Title: asi OpenRouter muestra la app en los logs (no "Unknown")
            default_headers={"HTTP-Referer": "https://github.com/agent-orchestator",
                             "X-Title": "agent-orchestator"},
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
    if r.get("perfil") in PERFILES_LECTURA:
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


_PATRON_TAREA_PLAN = re.compile(r"^##\s*Tarea\s+(\S+?)\s*[:.\-]", re.I | re.M)


def _lista_rutas(valor: str) -> list[str]:
    valor = valor.strip()
    if valor in ("", "-", "ninguno", "ninguna"):
        return []
    return [_norm(x.strip().strip("`")) for x in valor.split(",") if x.strip().strip("`")]


def tarea_desde_plan(raiz: Path, numero: str) -> tuple[str, list[str], list[str]]:
    """Saca de PLAN.md el bloque '## Tarea N: ...' -> (especificacion, salida, contexto)."""
    plan = raiz / "PLAN.md"
    if not plan.is_file():
        raise ValueError(f"No existe {plan}")
    texto = _leer(plan).replace("\r\n", "\n")
    numero = str(numero).strip().lstrip("#")
    encabezados = list(_PATRON_TAREA_PLAN.finditer(texto))
    for i, m in enumerate(encabezados):
        if m.group(1) != numero:
            continue
        fin = encabezados[i + 1].start() if i + 1 < len(encabezados) else len(texto)
        # cortar tambien en el proximo encabezado de nivel 1-2 que no sea una tarea
        otro = re.search(r"^#{1,2}\s", texto[m.end():fin], re.M)
        if otro:
            fin = m.end() + otro.start()
        bloque = texto[m.start():fin].strip()
        salida, contexto, spec = [], [], []
        for linea in bloque.splitlines():
            etiqueta = re.match(r"^\s*[-*]?\s*\**(Salida|Contexto|Depende)\**\s*:\s*\**\s*(.*)$",
                                linea, re.I)
            if etiqueta and etiqueta.group(1).lower() == "salida":
                salida = _lista_rutas(etiqueta.group(2))
            elif etiqueta and etiqueta.group(1).lower() == "contexto":
                contexto = _lista_rutas(etiqueta.group(2))
            elif not etiqueta:
                spec.append(linea)
        if not salida:
            raise ValueError(f"La Tarea {numero} de PLAN.md no tiene linea 'Salida: ...'")
        return "\n".join(spec).strip(), salida, contexto
    raise ValueError(f"No encontre '## Tarea {numero}:' en PLAN.md")


# ---------------------------------------------------------------- herramientas
@mcp.tool()
def delegar_codigo(
    raiz_proyecto: str,
    tarea: str = "",
    archivos_salida: list[str] | None = None,
    archivos_contexto: list[str] | None = None,
    dificultad: str = "normal",
    tarea_plan: str | None = None,
) -> str:
    """Delega a un modelo barato (DeepSeek) escribir o modificar archivos de codigo.

    Forma preferida (no reescribas la especificacion): tarea_plan="3". El servidor lee de
    PLAN.md el bloque '## Tarea 3: ...' con sus lineas 'Salida:' y 'Contexto:'.

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto (tu directorio de trabajo).
        tarea: con tarea_plan, solo lo que se agrega (ej. el error exacto de los tests en un
            reintento). Sin tarea_plan: especificacion autosuficiente.
        archivos_salida: rutas relativas que el worker puede crear/reescribir. Con tarea_plan
            se toman de 'Salida:' si se omiten.
        archivos_contexto: rutas relativas de solo lectura. Con tarea_plan se toman de
            'Contexto:' si se omiten.
        dificultad: "normal" (flash, muy barato) o "alta" (pro, ~8x mas caro). "alta" solo se
            acepta despues de 2 intentos fallidos con flash sobre los mismos archivos_salida;
            antes de eso se usa flash igual. Puede estar deshabilitado con PERMITIR_PRO=false.
        tarea_plan: numero de tarea de PLAN.md.

    Devuelve un resumen: archivos escritos, notas del worker y costo. No devuelve el codigo.
    """
    raiz = _raiz(raiz_proyecto)
    tarea_claude = tarea  # lo que Claude escribio de verdad en esta llamada
    if tarea_plan:
        try:
            spec_plan, salida_plan, contexto_plan = tarea_desde_plan(raiz, tarea_plan)
        except ValueError as e:
            return f"ERROR PLAN.md: {e}"
        archivos_salida = archivos_salida or salida_plan
        archivos_contexto = archivos_contexto if archivos_contexto is not None else contexto_plan
        tarea = spec_plan + (f"\n\n# Correccion pedida (reintento)\n{tarea}" if tarea.strip() else "")
    archivos_salida = archivos_salida or []
    if not tarea.strip():
        return "ERROR: falta `tarea` o `tarea_plan`."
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
    spec = tarea_claude + json.dumps([tarea_plan, raiz_proyecto, dificultad] if tarea_plan else
                                     [archivos_salida, archivos_contexto, raiz_proyecto, dificultad])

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


def _juntar_archivos(raiz: Path, archivos: list[str] | None,
                     patrones_glob: list[str] | None) -> tuple[list[str], list[str]]:
    """Lee archivos puntuales y patrones glob. Devuelve (bloques, omitidos)."""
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
    return bloques, omitidos


def _gasto_hoy(perfil: str) -> float:
    """USD gastados hoy (UTC) en un perfil, segun el log de costos."""
    if not LOG_COSTOS.exists():
        return 0.0
    hoy = datetime.now(timezone.utc).date().isoformat()
    total = 0.0
    for linea in LOG_COSTOS.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(linea)
        except ValueError:
            continue
        if r.get("perfil") == perfil and str(r.get("fecha", "")).startswith(hoy):
            total += r.get("costo_usd") or 0.0
    return total


def _consultar(perfil: str, system: str, raiz_proyecto: str, pregunta: str,
               archivos: list[str] | None, patrones_glob: list[str] | None,
               max_tokens: int, extra_spec: str = "") -> str:
    raiz = _raiz(raiz_proyecto)
    bloques, omitidos = _juntar_archivos(raiz, archivos, patrones_glob)
    if not bloques:
        return "ERROR: no se pudo leer ningun archivo (revisa rutas/patrones)."
    user = f"# Pregunta\n{pregunta}\n\n# Archivos\n" + "\n".join(bloques)
    texto, reg = _llamar(perfil, system, user, max_tokens=max_tokens)
    if reg["cortada"]:
        texto += "\n\n[RESPUESTA CORTADA por el tope de tokens: hace una pregunta mas acotada]"
    extra = f"\n(Omitidos: {', '.join(omitidos[:20])})" if omitidos else ""
    spec = pregunta + extra_spec + json.dumps([archivos, patrones_glob, raiz_proyecto])
    cuerpo = f"archivos leidos={len(bloques)}{extra}\n\n{texto}"
    _registrar(reg, evitado_in=_est("".join(bloques)),
               extra_out=_est(spec), extra_in=_est(cuerpo) + 40)
    return f"{_costo_txt(reg)} | {cuerpo}"


@mcp.tool()
def leer_codigo(
    raiz_proyecto: str,
    pregunta: str,
    archivos: list[str] | None = None,
    patrones_glob: list[str] | None = None,
) -> str:
    """Un worker BARATO (Gemini Flash) lee archivos y responde. Es la herramienta por
    defecto para entender codigo sin gastar contexto propio.

    Usalo para: ver la estructura, ubicar donde se hace algo, resumir modulos, listar
    funciones/dependencias, sacar datos concretos de archivos.

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto.
        pregunta: que queres saber; pedi la respuesta con rutas y nombres concretos.
        archivos: rutas relativas puntuales (preferilas a los globs amplios).
        patrones_glob: patrones relativos, ej. ["src/**/*.py", "models/**/*.sql"].
    """
    system = (
        "Sos un lector de codigo. Responde la pregunta usando SOLO los archivos dados. "
        "Cita rutas, funciones y lineas. Si algo no esta en los archivos, decilo. "
        "Respuesta breve: maximo 30 lineas, sin repetir codigo salvo fragmentos cortos."
    )
    return _consultar("lectura", system, raiz_proyecto, pregunta, archivos, patrones_glob,
                      MAX_TOKENS_LECTURA)


@mcp.tool()
def analisis_profundo(
    raiz_proyecto: str,
    pregunta: str,
    motivo: str,
    archivos: list[str] | None = None,
    patrones_glob: list[str] | None = None,
) -> str:
    """Modelo analitico CARO (Gemini Hydrogen, ~2x leer_codigo). SOLO para el orquestador
    (Opus) y solo cuando la tarea necesita razonamiento analitico fuerte que no conviene
    hacer vos:
      - diagnosticar un bug dificil o un fallo que ya resistio 2 intentos,
      - auditar consistencia o impacto de un cambio entre muchos modulos,
      - comparar enfoques/arquitecturas con evidencia del codigo,
      - analizar datos, metricas o logs grandes y sacar conclusiones.
    NUNCA para ubicar codigo, resumir, listar o entender la estructura: eso es leer_codigo.
    Pasale solo los archivos necesarios (no carpetas enteras). Tiene tope diario en USD.

    Args:
        raiz_proyecto: ruta ABSOLUTA de la carpeta del proyecto.
        pregunta: el problema analitico concreto y que forma de respuesta esperas.
        motivo: en 1 linea, por que leer_codigo o tu propio razonamiento no alcanzan.
        archivos: rutas relativas puntuales.
        patrones_glob: patrones relativos acotados.
    """
    if len(motivo.strip()) < 15:
        return "ERROR: falta un motivo concreto (1 linea) de por que hace falta analisis profundo."
    if MAX_USD_ANALISIS_DIA > 0:
        gastado = _gasto_hoy("analisis_profundo")
        if gastado >= MAX_USD_ANALISIS_DIA:
            return (f"BLOQUEADO: analisis_profundo ya gasto USD {gastado:.3f} hoy "
                    f"(tope MAX_USD_ANALISIS_DIA={MAX_USD_ANALISIS_DIA}). Usa leer_codigo "
                    "o razona vos; si hace falta, pedile al usuario que suba el tope.")
    system = (
        "Sos un analista senior. Resolve el problema usando SOLO los archivos dados. "
        "Razona con evidencia: cita rutas, funciones y lineas. Distingui hechos de "
        "supuestos. Termina con una conclusion accionable. Sin relleno."
    )
    return _consultar("analisis_profundo", system, raiz_proyecto, pregunta, archivos,
                      patrones_glob, MAX_TOKENS_ANALISIS, extra_spec=motivo)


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

    por_perfil = defaultdict(lambda: [0, 0.0])
    for r in regs:
        por_perfil[r.get("perfil", "?")][0] += 1
        por_perfil[r.get("perfil", "?")][1] += r.get("costo_usd") or 0.0
    lineas.append("Por herramienta: " + ", ".join(
        f"{p} {n} llamadas USD {u:.4f}" for p, (n, u) in sorted(por_perfil.items())))
    if MAX_USD_ANALISIS_DIA > 0:
        lineas.append(f"analisis_profundo hoy: USD {_gasto_hoy('analisis_profundo'):.4f} "
                      f"de {MAX_USD_ANALISIS_DIA} de tope")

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
        "  (estimado: ~4 caracteres por token. NO incluye los tokens propios de Claude:",
        "   el contexto del orquestador y de cada subagente. Medilo con /cost en Claude Code)",
    ]
    lineas.append(f"\nUltimas {min(ultimos, len(regs))}:")
    for r in regs[-ultimos:]:
        lineas.append(f"- {r['fecha']} [{r['perfil']}] {_costo_txt(r)}")
    return "\n".join(lineas)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
