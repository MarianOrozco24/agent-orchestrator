---
tags: [arquitectura]
---
# Arquitectura

Tres capas: **planificar** (caro y poco), **ejecutar** (medio) y **producir** (barato y mucho).

```mermaid
flowchart TD
    U[Vos] -->|/orquestar pedido| O[Orquestador<br/>Claude Opus]
    O -->|PLAN.md + una tarea| E1[Ejecutor<br/>Claude Sonnet]
    O -->|otra tarea, en paralelo| E2[Ejecutor<br/>Claude Sonnet]
    O -.->|preguntas sobre el código| GA[Worker análisis<br/>Gemini Flash]
    E1 --> DC[delegar_codigo]
    E1 --> CT[correr_tests]
    E1 --> DA[delegar_analisis]
    DC --> DS[Worker código<br/>DeepSeek Flash / Pro]
    DA --> GA
    E1 -->|reporte de 8 líneas| O
    E2 -->|reporte de 8 líneas| O
```

## Dónde corre cada cosa
- **Claude Code (CLI):** el [[Orquestador (Opus)]] y el [[Ejecutor de tareas (Sonnet)]]. Usan tu suscripción.
- **Servidor MCP `workers`:** un proceso de Python local que expone las [[delegar_codigo|herramientas]]. Lo lanza Claude Code.
- **OpenRouter:** API única hacia [[Worker de código (DeepSeek)|DeepSeek]] y [[Worker de análisis (Gemini)|Gemini]]. Se paga por token.

## Archivos instalados
| Qué | Dónde |
|---|---|
| Comandos `/orquestar`, `/costos` | `~/.claude/commands/` |
| Subagente `ejecutor-tareas` | `~/.claude/agents/` |
| Config y API key | `~/.agent-orchestator/.env` |
| Log de costos | `~/.agent-orchestator/logs/costos.jsonl` |
| Programa | entorno de `uv tool` |

Ver también: [[Flujo de orquestar]], [[Instalación]].
