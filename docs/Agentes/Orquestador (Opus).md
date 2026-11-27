---
tags: [agente]
modelo: Claude Opus
definido_en: ~/.claude/commands/orquestar.md
---
# Orquestador (Opus)

**Modelo:** Claude Opus, la sesión principal de Claude Code.
**Se activa con:** `/orquestar <pedido>`.
**Rol:** pensar. Entiende el pedido, arma el plan y coordina. No ejecuta.

## Hace
1. **Entender:** lo mínimo para planificar. Usa [[delegar_analisis]] en lugar de leer archivos.
2. **Planificar:** escribe `PLAN.md`. Por cada tarea pone:
   - objetivo y especificación (firmas, comportamiento, casos borde, librerías),
   - archivos de salida (de 1 a 3) y de contexto,
   - criterio de aceptación (qué tests tienen que pasar),
   - dependencias.
3. **Ejecutar:** lanza un [[Ejecutor de tareas (Sonnet)]] por tarea, en paralelo si son independientes.
4. **Coordinar:** con cada reporte, marca OK en `PLAN.md` o resuelve las BLOQUEADAS (re-especifica, parte la tarea o cambia el enfoque).
5. **Cerrar:** llama a [[ver_costos]] y da un resumen de 10 líneas como máximo.

## No hace (reglas de [[Ahorro de tokens]])
- Leer archivos de implementación o salidas de tests (salvo una tarea BLOQUEADA).
- Escribir código o tests.
- Correr tests.
- Narrar cada paso.

## Excepción
Cambios triviales (de 1 a 3 líneas) los hace directo, sin plan.

## Si algo sale mal
- Un subagente devuelve BLOQUEADA → ver [[Reintentos y escalado]].
- El MCP no responde → ver [[Problemas comunes]].
