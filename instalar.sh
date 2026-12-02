#!/usr/bin/env bash
# Instala Viernes Live en Ubuntu (WSL2) con un entorno propio, separado de OpenJarvis.
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv venv -p 3.12 .venv
. .venv/bin/activate
uv pip install -r requirements.txt

[ -f .env ] || cp .env.example .env

echo
echo "Listo. Para arrancar:  ./viernes-live.sh"
