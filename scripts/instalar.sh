#!/usr/bin/env bash
# Instala Viernes Live en Ubuntu (WSL2) con un entorno propio, separado de OpenJarvis.
#   ./scripts/instalar.sh          instalacion normal
#   ./scripts/instalar.sh --dev    agrega pytest y ruff
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv venv -p 3.12 .venv
. .venv/bin/activate
if [ "${1:-}" = "--dev" ]; then
  uv pip install -e ".[dev]"
else
  uv pip install -e .
fi

[ -f .env ] || cp .env.example .env

echo
echo "Listo. Para arrancar:  ./scripts/viernes-live.sh"
