---
tags: [moc, agent-orchestator]
---
# agent-orchestator: cómo se manejan los agentes

Sistema donde **Claude Opus planifica** y modelos más baratos **ejecutan**. Se usa desde Claude Code con `/orquestar <pedido>`.

## Mapa
- Visual: [[Mapa.canvas|Mapa de agentes]]
- Visión general: [[Arquitectura]]

## Agentes
| Agente | Modelo | Rol |
|---|---|---|
| [[Orquestador (Opus)]] | Claude Opus | Entiende y planifica |
| [[Ejecutor de tareas (Sonnet)]] | Claude Sonnet | Ejecuta una tarea de punta a punta |
| [[Worker de código (DeepSeek)]] | DeepSeek Flash / Pro | Escribe tests y código |
| [[Worker de análisis (Gemini)]] | Gemini Flash | Lee mucho código y responde |

## Herramientas (servidor MCP `workers`)
- [[delegar_codigo]] · [[delegar_analisis]] · [[correr_tests]] · [[ver_costos]]

## Flujos
- [[Flujo de orquestar]]
- [[Reintentos y escalado]]

## Reglas
- [[Ahorro de tokens]]
- [[Seguridad]]

## Operación
- [[Instalación]] · [[Configuración]] · [[Costos y medición]] · [[Problemas comunes]]
