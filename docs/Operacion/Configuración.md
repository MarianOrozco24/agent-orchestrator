---
tags: [operacion]
---
# Configuración

Archivo: `~/.agent-orchestator/.env`. Después de cambiarlo, reiniciá `claude`.

| Variable | Default | Para qué |
|---|---|---|
| `OPENROUTER_API_KEY` | (la pide el setup) | Acceso a los workers |
| `MODELO_CODIGO` | `~deepseek/deepseek-flash-latest` | [[Worker de código (DeepSeek)]] normal |
| `MODELO_CODIGO_PRO` | `~deepseek/deepseek-pro-latest` | Escalado |
| `MODELO_ANALISIS` | `~google/gemini-flash-latest` | [[Worker de análisis (Gemini)]] |
| `MAX_CHARS_CONTEXTO` | `400000` | Tope de contexto por llamada |
| `MAX_TOKENS_SALIDA` | `32000` | Tope de salida (si el modelo no lo acepta, usa 16.000) |
| `PERMITIR_PRO` | `true` | `false` = nunca usar el pro |
| `PRECIO_OPUS_ENTRADA` / `_SALIDA` | `4` / `20` | USD por millón, para [[Costos y medición]] |
| `TESTS_PREFIJOS_EXTRA` | (vacío) | Runners extra para [[correr_tests]], separados por coma |

Los alias `~...-latest` siempre apuntan a la última versión. Los slugs están en openrouter.ai/models.

**Modelo del subagente:** se cambia con `model:` en `~/.claude/agents/ejecutor-tareas.md` (`sonnet` o `haiku`).
