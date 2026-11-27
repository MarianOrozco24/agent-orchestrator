---
tags: [flujo]
---
# Flujo de /orquestar

```mermaid
sequenceDiagram
    actor U as Vos
    participant O as Opus (orquestador)
    participant G as Gemini (análisis)
    participant E as Sonnet (ejecutor)
    participant D as DeepSeek (código)
    participant T as correr_tests

    U->>O: /orquestar pedido
    O->>G: delegar_analisis (entender el proyecto)
    G-->>O: respuesta corta
    O->>O: escribe PLAN.md
    loop por cada tarea (en paralelo si son independientes)
        O->>E: tarea N + ruta del proyecto
        E->>D: delegar_codigo (tests)
        E->>D: delegar_codigo (implementación)
        E->>T: correr_tests
        alt fallan
            E->>D: reintento con el error exacto
            E->>T: correr_tests
        end
        E-->>O: reporte (OK o BLOQUEADA)
    end
    O->>O: marca PLAN.md, ver_costos
    O-->>U: resumen final
```

## Paso a paso
1. Escribís `/orquestar <pedido>`.
2. El [[Orquestador (Opus)]] entiende el proyecto (con [[delegar_analisis]]) y escribe `PLAN.md`.
3. Por cada tarea lanza un [[Ejecutor de tareas (Sonnet)]].
4. El ejecutor pide tests y código al [[Worker de código (DeepSeek)]] y valida con [[correr_tests]].
5. Si fallan los tests, sigue [[Reintentos y escalado]].
6. Opus recibe reportes cortos, marca el plan y cierra con [[ver_costos]].

## Qué ves al final
- Archivos creados o modificados en tu proyecto.
- `PLAN.md` con las tareas marcadas.
- Un resumen: tareas OK o bloqueadas, tests, costo y ahorro.
