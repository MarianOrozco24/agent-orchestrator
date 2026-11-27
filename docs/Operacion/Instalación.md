---
tags: [operacion]
---
# Instalación

**Requisitos:** Claude Code instalado y logueado, y una API key de OpenRouter. Python no hace falta, porque lo instala `uv`.

## Windows
```powershell
cd <carpeta del repo>
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

## macOS / Linux / WSL
```bash
bash install.sh
```

## Qué hace
1. Instala `uv` si falta.
2. Instala el programa `agent-orchestator`.
3. Corre `agent-orchestator setup`, que:
   - pide la key,
   - copia `/orquestar` y `/costos`,
   - copia el subagente,
   - registra el MCP `workers`,
   - prueba la conexión.

## Después
```powershell
agent-orchestator status
agent-orchestator demo
cd orq-demo ; claude
```
Dentro de Claude Code: `/orquestar implementa textutils.py para que pasen los tests`.

**Para actualizar:** volver a correr el instalador y reiniciar `claude`.
**Para desinstalar:** `agent-orchestator uninstall --borrar-config` y después `uv tool uninstall agent-orchestator`.

Ver [[Configuración]] y [[Problemas comunes]].
