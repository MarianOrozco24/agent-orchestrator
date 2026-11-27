---
tags: [herramienta, mcp]
---
# delegar_analisis

Le hace una pregunta al [[Worker de análisis (Gemini)]] sobre muchos archivos.

| Parámetro | Qué es |
|---|---|
| `raiz_proyecto` | Ruta absoluta |
| `pregunta` | Qué querés saber; pedí rutas y nombres concretos |
| `archivos` | Rutas puntuales |
| `patrones_glob` | Ej. `["src/**/*.py", "models/**/*.sql"]` |

Devuelve la respuesta más el costo, los archivos leídos y los omitidos. No escribe nada.

**Ejemplo:** "¿Qué modelos dbt dependen de `stg_ventas` y qué columnas usan?" con `patrones_glob=["models/**/*.sql"]`.
