---
tags: [operacion]
---
# Problemas comunes

| Síntoma | Causa | Solución |
|---|---|---|
| `/orquestar` no aparece | Faltan los comandos | `agent-orchestator setup` y reiniciar `claude` |
| Opus no encuentra `delegar_codigo` | MCP no registrado o `claude` abierto desde antes | `agent-orchestator status`; reiniciar `claude` |
| "Falta OPENROUTER_API_KEY" | Sin key | `agent-orchestator setup --nueva-key` |
| Errores 401/402 de OpenRouter | Key inválida o sin saldo | Revisar la key o cargar saldo |
| RESPUESTA CORTADA | Tarea muy grande | Partir la tarea; subir `MAX_TOKENS_SALIDA` |
| Se usa mucho el pro | Muchos fallos con flash | Mejorar la especificación en `PLAN.md`; `PERMITIR_PRO=false` |
| `correr_tests`: comando no permitido | Runner no conocido | Agregarlo en `TESTS_PREFIJOS_EXTRA` |
| `agent-orchestator` no se reconoce | PATH no actualizado | Abrir una terminal nueva |
| Error de `uv update-shell` en PowerShell | Versión vieja del instalador | Usar el `install.ps1` actual |

Diagnóstico rápido: `agent-orchestator status` y `agent-orchestator test`.
