#!/usr/bin/env bash
# Instalador de agent-orchestator para macOS / Linux / WSL.
#   Desde la carpeta del repo:  bash install.sh
#   Remoto (repo en GitHub):    curl -fsSL https://raw.githubusercontent.com/OWNER/agent-orchestator/main/install.sh | bash
set -euo pipefail
REPO_ZIP="https://github.com/OWNER/agent-orchestator/archive/refs/heads/main.zip"

echo "== agent-orchestator: instalador"

if ! command -v uv >/dev/null 2>&1; then
  echo "Instalando uv..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
if [ -n "${AGENT_ORCH_SOURCE:-}" ]; then SOURCE="$AGENT_ORCH_SOURCE"
elif [ -n "$DIR" ] && [ -f "$DIR/pyproject.toml" ]; then SOURCE="$DIR"
else SOURCE="$REPO_ZIP"; fi

echo "Instalando desde: $SOURCE"
uv tool install --force --reinstall --python 3.12 "$SOURCE"
uv tool update-shell >/dev/null 2>&1 || true

BIN="$(uv tool dir --bin)/agent-orchestator"
if [ -f "${DIR:-}/pyproject.toml" ]; then cd "$DIR"; fi
# </dev/tty: permite pedir la key aunque el script venga por "curl | bash"
if [ -r /dev/tty ] && [ ! -t 0 ]; then "$BIN" setup </dev/tty; else "$BIN" setup; fi

echo "Si 'agent-orchestator' no se reconoce, abri una terminal nueva."
