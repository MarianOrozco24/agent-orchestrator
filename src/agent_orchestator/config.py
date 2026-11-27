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
    "MODELO_ANALISIS": "~google/gemini-flash-latest",
    "MAX_CHARS_CONTEXTO": "400000",
    "MAX_TOKENS_SALIDA": "32000",
    "PERMITIR_PRO": "true",
    # Precio API de Claude Opus 5.5 (USD por millon de tokens), para calcular el ahorro
    "PRECIO_OPUS_ENTRADA": "4",
    "PRECIO_OPUS_SALIDA": "20",
}

ENV_TEMPLATE = """# Configuracion de agent-orchestator
# API key de OpenRouter (https://openrouter.ai/keys)
OPENROUTER_API_KEY={key}

# Modelos (slugs de https://openrouter.ai/models). Los "~...-latest" apuntan siempre a la ultima version.
MODELO_CODIGO={MODELO_CODIGO}
MODELO_CODIGO_PRO={MODELO_CODIGO_PRO}
MODELO_ANALISIS={MODELO_ANALISIS}

# Tope de caracteres de contexto por llamada a un worker
MAX_CHARS_CONTEXTO={MAX_CHARS_CONTEXTO}

# Tope de tokens de salida por llamada (si se corta, la llamada se paga igual y no sirve)
MAX_TOKENS_SALIDA={MAX_TOKENS_SALIDA}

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
