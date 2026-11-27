---
tags: [operacion]
---
# Costos y medición

Se ven con `/costos` o con `agent-orchestator costos`. Ver [[ver_costos]].

## Qué se mide
- **Gasto en workers:** tokens y USD reales que reporta OpenRouter, por modelo.
- **Salida evitada:** código que escribieron los workers y que Claude no tuvo que escribir.
- **Entrada evitada:** archivos que leyó Gemini y salidas de tests que no se leyeron.
- **Costo de delegar:** lo que Claude sí gastó escribiendo la especificación y leyendo los resultados. Se resta.
- **Neto en USD**, a precio API de Opus, comparado con el gasto en workers.

## Cómo leerlo
- Es una **estimación** (~4 caracteres por token).
- No incluye lo que se lee al revisar.
- Con la suscripción no se paga por token: el ahorro se traduce en que **los límites de uso rinden más**.
- Para comparar sesiones también sirve `/cost` de Claude Code.

## Dónde se guarda
`~/.agent-orchestator/logs/costos.jsonl`: una línea por llamada, con fecha, perfil, modelo, tokens, costo y campos de ahorro.
