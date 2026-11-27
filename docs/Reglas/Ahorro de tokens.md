---
tags: [reglas]
---
# Ahorro de tokens

Idea central: **cada token lo gasta el modelo más barato que pueda hacer bien ese trabajo.**

| Trabajo | Quién | Por qué |
|---|---|---|
| Entender y planificar | Opus | Es donde más importa la calidad |
| Ejecutar, reintentar y revisar | Sonnet | Contexto propio y más barato |
| Escribir código y tests | DeepSeek | Muy barato por token |
| Leer muchos archivos | Gemini | Mucho contexto y barato |

## Mecanismos
1. **Subagente:** el ida y vuelta queda en el contexto de Sonnet; Opus solo lee reportes. Ver [[Ejecutor de tareas (Sonnet)]].
2. **[[correr_tests]] resume:** solo la línea final y los errores clave.
3. **[[delegar_codigo]] no devuelve código:** solo un resumen.
4. **Revisión liviana:** diff stat más tests; el código completo solo cuando hace falta.
5. **Pro solo como escalado:** ver [[Reintentos y escalado]].
6. **Sin narración:** mensajes cortos.

Medición: [[Costos y medición]].
