---
description: Orquesta un pedido - Opus planifica y revisa, workers baratos (DeepSeek/Gemini) escriben el codigo, los tests validan
argument-hint: <que queres construir o cambiar>
---

Pedido: $ARGUMENTS

En esta tarea sos el **ORQUESTADOR**. Tu trabajo es pensar, planificar, delegar y revisar.
El codigo de implementacion lo escriben los workers del servidor MCP `workers`.

## Flujo

1. **Entender.** Lee solo lo necesario del proyecto. Si el proyecto es grande, usa
   `delegar_analisis` (Gemini) en vez de leer todo vos. Si el pedido es ambiguo,
   hace 1 a 3 preguntas antes de seguir.

2. **Planificar.** Escribi o actualiza `PLAN.md` en la raiz con tareas numeradas.
   Cada tarea: objetivo, archivos de salida, archivos de contexto, criterio de
   aceptacion (que test la valida). Tareas chicas: idealmente 1 a 3 archivos cada una.
   Mostra un resumen corto del plan y segui (solo frena a pedir OK si el cambio es
   grande o destructivo).

3. **Tests como especificacion.** Si la tarea no tiene tests, escribilos vos (cortos y
   precisos): son el contrato que el worker tiene que cumplir.

4. **Delegar.** Para cada tarea llama `delegar_codigo` con:
   - `raiz_proyecto`: ruta ABSOLUTA del directorio de trabajo actual.
   - `tarea`: especificacion autosuficiente (firmas, comportamiento, casos borde,
     estilo, librerias permitidas). El worker NO ve esta conversacion.
   - `archivos_salida`: exactamente los archivos que puede escribir.
   - `archivos_contexto`: el minimo necesario (tests, interfaces, modelos relacionados).
   - `dificultad`: SIEMPRE "normal" en el primer intento. "alta" (modelo pro, ~8x mas
     caro) solo como escalado, despues de 2 fallos con flash; el servidor lo hace cumplir.
   - Tareas de 1 a 3 archivos por llamada. Si la respuesta vuelve "CORTADA", dividi la
     tarea en llamadas con menos archivos.
   Tareas independientes podes delegarlas en paralelo.

5. **Validar.** Corre tests / linter del proyecto. Si fallan, volve a delegar la misma
   tarea incluyendo el error EXACTO y que corregir. Maximo 3 intentos por tarea; al
   tercer fallo resolvelo vos y anotalo en el resumen.

6. **Revisar.** Lee lo que escribio el worker (archivo o `git diff`): bugs, seguridad,
   cosas fuera de alcance, consistencia con el resto del proyecto.

7. **Cerrar.** Marca las tareas en `PLAN.md` y da un resumen corto: que se hizo,
   resultado de los tests, costo de los workers y ahorro estimado de Opus
   (`ver_costos`, mostra solo el bloque de esta tarea si se puede) y pendientes.

## Excepciones
- Cambios triviales (1 a 3 lineas, un typo, un import): hacelos vos directo.
- Si el servidor `workers` no responde o falla la API key, avisame y no sigas a ciegas.
