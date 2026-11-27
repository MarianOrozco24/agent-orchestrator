---
tags: [agente, subagente]
modelo: Claude Sonnet
definido_en: ~/.claude/agents/ejecutor-tareas.md
---
# Ejecutor de tareas (Sonnet)

**Modelo:** Claude Sonnet (se cambia con `model:` en el archivo del agente; `haiku` sale más barato pero revisa peor).
**Lo lanza:** el [[Orquestador (Opus)]], una instancia por tarea.
**Rol:** llevar **una** tarea de `PLAN.md` de punta a punta y devolver un reporte corto.

## Por qué existe
Todo el ida y vuelta (llamadas, errores, reintentos) queda **en su propio contexto**. Opus solo recibe el reporte final. Es la principal pieza de [[Ahorro de tokens]].

## Pasos
1. **Contexto mínimo:** lee su bloque de `PLAN.md` y los archivos de contexto indicados.
2. **Tests primero:** si faltan, se los pide al [[Worker de código (DeepSeek)]] con [[delegar_codigo]].
3. **Implementar:** [[delegar_codigo]], siempre con `dificultad="normal"`.
4. **Validar:** [[correr_tests]] (nunca con Bash). Si falla, sigue [[Reintentos y escalado]].
5. **Revisión liviana:** `git diff --stat` más el resultado de los tests. Lee el código completo solo si:
   - algo falló,
   - toca seguridad, credenciales, borrado de datos, SQL armado con strings o red,
   - o el cambio supera ~300 líneas.

## Reporte (máximo 8 líneas)
```
Tarea <N>: OK | BLOQUEADA
Archivos: ...
Tests: <resumen de correr_tests>
Intentos: flash x, pro y
Revision: liviana | completa: motivo - hallazgos
Notas: lo que Opus tenga que decidir
```
