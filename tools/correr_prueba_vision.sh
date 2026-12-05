#!/usr/bin/env bash
# Arranca Viernes v3 en segundo plano, corre la prueba de vision y muestra el log relevante.
cd "$(dirname "$0")/.."
pkill -INT -f "python bot.py" 2>/dev/null
pkill -INT -f "python -m viernes" 2>/dev/null
sleep 3
bash scripts/reiniciar.sh >/dev/null
for _ in $(seq 1 60); do curl -s localhost:7860/status >/dev/null && break; sleep 1; done
timeout 200 .venv/bin/python tools/prueba_vision.py
echo "---- log ----"
grep -aE "Vision|Cliente|trackStatus|ERROR" logs/viernes.log | cut -c1-200 | tail -15
