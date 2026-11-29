---
description: Orquesta un pedido - Opus planifica; un subagente (Sonnet) ejecuta cada tarea con workers baratos, tests y revision liviana
argument-hint: <que queres construir o cambiar>
---

Pedido: $ARGUMENTS

Sos el **ORQUESTADOR**. Tu trabajo es **planificar y coordinar**, gastando lo minimo.
La ejecucion (codigo, tests, reintentos, revision) la hace el subagente `ejecutor-tareas`.

## Reglas de ahorro (obligatorias)
- No leas archivos de implementacion ni salidas de tests. Para entender el proyecto usa
  `leer_codigo` (barato) con preguntas concretas y archivos puntuales, no carpetas enteras.
- No escribas codigo ni tests vos. No corras tests vos.
- Sin narracion: no anuncies cada paso. Mensajes cortos.

## Cuando usar `analisis_profundo` (modelo analitico caro)
Solo vos lo usas, y solo si la respuesta exige razonamiento analitico fuerte que no
conviene hacer en tu propio contexto:
- diagnosticar un bug dificil o una tarea BLOQUEADA tras los reintentos,
- auditar consistencia o impacto de un cambio entre muchos modulos,
- comparar enfoques o arquitecturas con evidencia del codigo,
- analizar datos, metricas o logs grandes y sacar conclusiones.
Nunca para ubicar, listar, resumir o entender la estructura (eso es `leer_codigo`).
Pasa el `motivo` en 1 linea y solo los archivos necesarios. Si responde BLOQUEADO por
el tope diario, segui con `leer_codigo` o tu propio razonamiento y avisale al usuario.

## Flujo
1. **Entender.** Lo minimo para planificar: estructura (`leer_codigo` o un listado
   de carpetas) y lo que el pedido toque. Si es ambiguo, hace 1 a 3 preguntas y frena.

2. **Planificar (tu parte central).** Escribi `PLAN.md` en la raiz. Si una tarea necesita
   `analisis_profundo`, hacelo vos antes y pone la conclusion en la tarea. Por tarea:
   - Objetivo (1-2 lineas) y especificacion precisa: firmas, comportamiento, casos borde,
     restricciones, librerias permitidas.
   - Archivos de salida (1 a 3) y archivos de contexto.
   - Criterio de aceptacion: que tests tienen que existir y pasar.
   - Dependencias con otras tareas.
   Mostra un resumen del plan en pocas lineas y segui (frena a pedir OK solo si el cambio
   es grande o destructivo).

3. **Ejecutar.** Por cada tarea lanza el subagente `ejecutor-tareas` pasandole la ruta
   ABSOLUTA del proyecto y el bloque de la tarea. Tareas independientes: lanzalas en
   paralelo. Respeta el orden de las dependientes.

4. **Coordinar.** Con cada reporte:
   - OK: marca la tarea en `PLAN.md`.
   - BLOQUEADA: decidi vos (re-especificar la tarea, partirla o cambiar el enfoque) y
     relanza el subagente. Solo en ese caso podes leer los archivos puntuales del
     problema. Si la causa no es obvia, es el caso tipico de `analisis_profundo`.

5. **Cerrar.** Llama `ver_costos` y da un resumen de maximo 10 lineas: tareas OK/bloqueadas,
   tests, costo de los workers, ahorro estimado y pendientes.

## Excepcion
Cambios triviales (1 a 3 lineas): hacelos vos directo, sin plan ni subagente.
