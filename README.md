# agent-orchestator

Claude Code (Opus) como **orquestador**: planifica, delega y revisa.
Modelos baratos via **OpenRouter** como **workers**: escriben el codigo.

```
Vos -> claude (Opus): entiende y PLANIFICA (PLAN.md)
         '-- subagente ejecutor-tareas (Sonnet), una por tarea, en paralelo si se puede
               |-- delegar_codigo    -> DeepSeek Flash (Pro solo tras 2 fallos)
               |-- leer_codigo       -> Gemini 3.8 Flash (barato: ubicar, resumir)
               |-- correr_tests      -> corre tests y devuelve solo el resumen
               '-- revision liviana  -> diff --stat + tests (codigo completo solo si hace falta)
         <- reporte corto por tarea; Opus cierra con ver_costos
       Opus (solo el) -- analisis_profundo -> Gemini Hydrogen, con motivo y tope diario
```

## Documentacion

Abri la carpeta `docs/` como vault de Obsidian: notas por agente, herramienta y flujo, diagramas y un mapa en `Mapa.canvas`. Empeza por `00 Inicio`.

## Instalacion (cualquier PC)

No hace falta tener Python: el instalador usa **uv**, que lo baja solo.

**Windows** (PowerShell, dentro de esta carpeta):
```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**macOS / Linux / WSL:**
```bash
bash install.sh
```

**Desde GitHub** (cuando el repo este publicado; reemplaza `OWNER`):
```powershell
irm https://raw.githubusercontent.com/OWNER/agent-orchestator/main/install.ps1 | iex
```
```bash
curl -fsSL https://raw.githubusercontent.com/OWNER/agent-orchestator/main/install.sh | bash
```

El instalador:
1. instala `uv` si falta,
2. instala el programa `agent-orchestator` (entorno aislado, fuera de OneDrive),
3. corre el asistente `agent-orchestator setup`, que:
   - te pide la API key de OpenRouter (https://openrouter.ai/keys) y la guarda en `~/.agent-orchestator/.env`,
   - copia los comandos `/orquestar` y `/costos` a `~/.claude/commands`,
   - copia el subagente `ejecutor-tareas` (Sonnet) a `~/.claude/agents`,
   - registra el MCP `workers` en Claude Code (sirve en todos tus proyectos),
   - prueba la conexion con los modelos.

Requisito: **Claude Code** instalado y logueado. Si falta, el asistente te muestra el comando.

## Uso

```powershell
agent-orchestator demo      # crea ./orq-demo con tests de ejemplo
cd orq-demo
claude
```
Dentro de Claude Code:
```
/orquestar implementa textutils.py para que pasen los tests
/costos
```
En cualquier proyecto: `claude` y despues `/orquestar <pedido>`.
Sin `/orquestar`, Claude Code trabaja normal.

## Comandos

| Comando | Que hace |
|---|---|
| `agent-orchestator setup` | configura todo (repetible; `--nueva-key` para cambiar la key) |
| `agent-orchestator status` | muestra que esta instalado y que falta |
| `agent-orchestator test` | prueba la conexion con los modelos |
| `agent-orchestator costos [N]` | gasto por modelo y ultimas N llamadas |
| `agent-orchestator demo [carpeta]` | crea un proyecto de prueba |
| `agent-orchestator uninstall` | quita MCP y comandos (`--borrar-config` borra key y costos) |

Actualizar: volver a correr el instalador. Desinstalar del todo:
`agent-orchestator uninstall --borrar-config` y `uv tool uninstall agent-orchestator`.

## Medir el ahorro

`/costos` (o `agent-orchestator costos`) muestra, ademas del gasto en workers, cuantos tokens de Opus te ahorraste:

- **Salida evitada:** codigo que escribieron los workers en vez de Opus.
- **Entrada evitada:** archivos que leyeron los workers en vez de Opus (`leer_codigo` / `analisis_profundo`).
- **Costo de delegar:** lo que Opus si gasto escribiendo la especificacion y leyendo el resultado.
- **Neto y equivalente en USD** a precio API de Opus (`PRECIO_OPUS_ENTRADA` / `PRECIO_OPUS_SALIDA`), comparado con lo que costaron los workers.

Es una estimacion (~4 caracteres por token) y no cuenta lo que Opus lee al revisar el codigo. Con suscripcion no pagas por token: el ahorro se traduce en que tus limites de uso rinden mas.

## Configuracion

Archivo `~/.agent-orchestator/.env` (ver `.env.example`):

| Variable | Default | Uso |
|---|---|---|
| `MODELO_CODIGO` | `~deepseek/deepseek-flash-latest` | worker de codigo normal |
| `MODELO_CODIGO_PRO` | `~deepseek/deepseek-pro-latest` | tareas dificiles |
| `MODELO_LECTURA` | `google/gemini-3.8-flash` | `leer_codigo`: leer y ubicar codigo (barato) |
| `MODELO_ANALISIS_PROFUNDO` | `google/gemini-4-hydrogen` | `analisis_profundo`: solo Opus, razonamiento analitico |
| `MAX_CHARS_CONTEXTO` | `400000` | tope de contexto por llamada |
| `MAX_TOKENS_SALIDA` | `32000` | tope de salida por llamada (si el modelo no lo acepta, reintenta con 16000) |
| `MAX_TOKENS_LECTURA` / `MAX_TOKENS_ANALISIS` | `4000` / `8000` | tope de salida de cada herramienta de lectura |
| `MAX_USD_ANALISIS_DIA` | `1` | tope diario en USD de `analisis_profundo` (`0` = sin tope) |
| `PERMITIR_PRO` | `true` | `false` = nunca usar el modelo pro |
| `PRECIO_OPUS_ENTRADA` / `PRECIO_OPUS_SALIDA` | `4` / `20` | USD por millon de tokens de Opus, para calcular el ahorro |

Cualquier slug de https://openrouter.ai/models sirve. Cambias el archivo y reinicias `claude`.

## Estructura

```
install.ps1 / install.sh          instaladores de un comando
pyproject.toml                    paquete Python
src/agent_orchestator/
  server.py                       servidor MCP (herramientas MCP)
  cli.py                          comando agent-orchestator
  config.py                       rutas y defaults
  commands/                       /orquestar y /costos para Claude Code
  agents/                         subagente ejecutor-tareas (model: sonnet; cambialo a haiku si queres)
  demo/                           proyecto de prueba
```

## Seguridad

- El worker solo escribe los archivos que Opus le habilita (`archivos_salida`) y siempre dentro del proyecto.
- La key vive solo en `~/.agent-orchestator/.env`, nunca en el repo.
