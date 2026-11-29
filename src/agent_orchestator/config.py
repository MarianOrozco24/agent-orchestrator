"""Rutas y configuracion. Todo vive en ~/.agent-orchestator (o AGENT_ORCH_HOME)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

APP_HOME = Path(os.getenv("AGENT_ORCH_HOME") or Path.home() / ".agent-orchestator")
ENV_FILE = APP_HOME / ".env"
LOG_COSTOS = APP_HOME / "logs" / "costos.jsonl"
PKG_DIR = Path(__file__).resolve().parent

DEFAULTS = {
    "MODELO_CODIGO": "~deepseek/deepseek-flash-latest",
    "MODELO_CODIGO_PRO": "~deepseek/deepseek-pro-latest",
    # Slugs fijos (sin "-latest"): un alias puede pasar solo a un modelo mas caro.
    "MODELO_LECTURA": "google/gemini-3.8-flash",
    "MODELO_ANALISIS_PROFUNDO": "google/gemini-4-hydrogen",
    "MAX_CHARS_CONTEXTO": "400000",
    "MAX_TOKENS_SALIDA": "32000",
    "MAX_TOKENS_LECTURA": "4000",
    "MAX_TOKENS_ANALISIS": "8000",
    # Tope diario (USD) de analisis_profundo. 0 = sin tope.
    "MAX_USD_ANALISIS_DIA": "1",
    "PERMITIR_PRO": "true",
    # Precio API de Claude Opus 5.5 (USD por millon de tokens), para calcular el ahorro
    "PRECIO_OPUS_ENTRADA": "4",
    "PRECIO_OPUS_SALIDA": "20",
}

ENV_TEMPLATE = """# Configuracion de agent-orchestator
# API key de OpenRouter (https://openrouter.ai/keys)
OPENROUTER_API_KEY={key}

# Modelos (slugs de https://openrouter.ai/models). Usa slugs fijos: los "~...-latest" cambian solos.
MODELO_CODIGO={MODELO_CODIGO}
MODELO_CODIGO_PRO={MODELO_CODIGO_PRO}
# Lectura de codigo (barato): estructura, ubicar cosas, resumir. Herramienta leer_codigo.
MODELO_LECTURA={MODELO_LECTURA}
# Analisis profundo (caro). Solo lo usa Opus con analisis_profundo cuando hace falta razonar.
MODELO_ANALISIS_PROFUNDO={MODELO_ANALISIS_PROFUNDO}

# Tope de caracteres de contexto por llamada a un worker
MAX_CHARS_CONTEXTO={MAX_CHARS_CONTEXTO}

# Tope de tokens de salida por llamada (si se corta, la llamada se paga igual y no sirve)
MAX_TOKENS_SALIDA={MAX_TOKENS_SALIDA}
# Topes de salida de leer_codigo y analisis_profundo
MAX_TOKENS_LECTURA={MAX_TOKENS_LECTURA}
MAX_TOKENS_ANALISIS={MAX_TOKENS_ANALISIS}

# Tope diario en USD para analisis_profundo (0 = sin tope)
MAX_USD_ANALISIS_DIA={MAX_USD_ANALISIS_DIA}

# Modelo pro: solo se usa tras 2 intentos fallidos con flash. false = nunca.
PERMITIR_PRO={PERMITIR_PRO}

# Precio API de Claude Opus (USD por millon de tokens), para estimar el ahorro en /costos
PRECIO_OPUS_ENTRADA={PRECIO_OPUS_ENTRADA}
PRECIO_OPUS_SALIDA={PRECIO_OPUS_SALIDA}
"""


def cargar() -> None:
    load_dotenv(ENV_FILE, override=False)


def get(nombre: str) -> str:
    return os.getenv(nombre) or DEFAULTS.get(nombre, "")


def key_valida(key: str | None) -> bool:
    return bool(key) and "PEGAR" not in key and len(key.strip()) > 10
