---
tags: [herramienta, mcp]
---
# delegar_codigo

Le pasa una tarea al [[Worker de código (DeepSeek)]] y escribe los archivos que devuelve.

| Parámetro | Qué es |
|---|---|
| `raiz_proyecto` | Ruta **absoluta** del proyecto |
| `tarea` | Especificación autosuficiente (si es un reintento, con el error exacto) |
| `archivos_salida` | Los únicos archivos que puede escribir (de 1 a 3) |
| `archivos_contexto` | Archivos de solo lectura que necesita ver (tests, interfaces) |
| `dificultad` | `normal` (flash) o `alta` (pro, solo como escalado) |

## Devuelve
Un resumen, nunca el código: archivos escritos, rechazados, no devueltos, notas del worker, costo y ahorro estimado. Avisos posibles:
- **RESPUESTA CORTADA:** se alcanzó el tope de salida → partir la tarea.
- **AVISO pro:** se pidió `alta` antes de tiempo y se usó flash ([[Reintentos y escalado]]).

## Reglas del servidor
- Rechaza rutas fuera del proyecto y archivos que no estén en `archivos_salida` ([[Seguridad]]).
- Cuenta los intentos con flash por cada combinación de proyecto y archivos.
