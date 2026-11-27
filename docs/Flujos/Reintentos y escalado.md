---
tags: [flujo]
---
# Reintentos y escalado

Lo maneja el [[Ejecutor de tareas (Sonnet)]]. El servidor hace cumplir la regla del modelo pro.

```mermaid
flowchart TD
    A[delegar_codigo<br/>flash] --> B{correr_tests}
    B -->|pasan| OK[Reporte OK]
    B -->|fallan| C[Reintento flash<br/>con el error exacto]
    C --> D{correr_tests}
    D -->|pasan| OK
    D -->|fallan| P[1 intento con pro<br/>dificultad=alta]
    P --> F{correr_tests}
    F -->|pasan| OK
    F -->|fallan| G{¿Arreglo chico y obvio?}
    G -->|sí| H[Sonnet lo corrige] --> OK
    G -->|no| X[Reporte BLOQUEADA]
    X --> O[Opus re-planifica]
```

## Reglas
- **El pro no se puede usar de entrada:** si se pide `alta` antes de 2 intentos con flash sobre los mismos archivos, el servidor usa flash y avisa.
- `PERMITIR_PRO=false` deja el pro apagado siempre.
- **Respuesta CORTADA:** no es un fallo de código. La tarea se parte en llamadas con menos archivos.
- Una BLOQUEADA vuelve al [[Orquestador (Opus)]], que decide.
