---
tags: [agente, worker]
modelo: DeepSeek Flash / DeepSeek Pro (OpenRouter)
---
# Worker de código (DeepSeek)

**Se usa a través de:** [[delegar_codigo]].
**Rol:** escribir tests y código. No ve la conversación: solo recibe la tarea, los archivos que puede escribir y los de contexto.

## Dos niveles
| Perfil | Variable | Default | Cuándo |
|---|---|---|---|
| `codigo` | `MODELO_CODIGO` | `~deepseek/deepseek-flash-latest` | Siempre, de entrada |
| `codigo_pro` | `MODELO_CODIGO_PRO` | `~deepseek/deepseek-pro-latest` | Solo tras 2 fallos con flash (ver [[Reintentos y escalado]]) |

El pro es unas **8 veces más caro**. Se puede apagar con `PERMITIR_PRO=false` (ver [[Configuración]]).

## Formato de respuesta
Devuelve archivos completos con este formato, que el servidor parsea:
```
=== FILE: ruta/archivo.py ===
<contenido completo>
=== END FILE ===
=== NOTAS ===
<supuestos o dudas>
```

## Límites
- Solo escribe los archivos de `archivos_salida`, siempre dentro del proyecto ([[Seguridad]]).
- Tope de salida: `MAX_TOKENS_SALIDA` (32.000). Si lo alcanza, la respuesta vuelve marcada como **CORTADA** y los archivos incompletos no se escriben.
