#!/usr/bin/env bash
# Arranca Ollama si no esta corriendo y luego Viernes Live.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! curl -s http://localhost:11434/api/tags >/dev/null; then
  echo "Iniciando Ollama..."
  nohup ollama serve >/tmp/ollama.log 2>&1 &
  for _ in $(seq 1 20); do
    curl -s http://localhost:11434/api/tags >/dev/null && break
    sleep 0.5
  done
fi

. .venv/bin/activate
echo "Abre en Chrome (Windows):  http://localhost:7860"
python -m viernes
