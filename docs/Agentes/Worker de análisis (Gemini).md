---
tags: [agente, worker]
modelo: Gemini Flash (OpenRouter)
---
# Worker de análisis (Gemini)

**Se usa a través de:** [[delegar_analisis]].
**Modelo:** `MODELO_ANALISIS` = `~google/gemini-flash-latest` (más de 1 millón de tokens de contexto).
**Rol:** leer mucho código y responder preguntas concretas, con rutas y nombres de funciones.

## Cuándo usarlo
- Entender un proyecto antes de planificar (lo usa el [[Orquestador (Opus)]]).
- Buscar dónde se hace algo o revisar consistencia (lo usa el [[Ejecutor de tareas (Sonnet)]]).

## Por qué ahorra
Los archivos los lee Gemini, que es barato. Claude solo lee la respuesta. Se registra como **entrada evitada** en [[Costos y medición]].

## Límites
- Saltea archivos de más de 300 KB.
- Tope total de contexto: `MAX_CHARS_CONTEXTO` (400.000 caracteres).
- No escribe archivos.
