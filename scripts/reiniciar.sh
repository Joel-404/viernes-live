#!/usr/bin/env bash
# Reinicia Viernes Live en segundo plano y guarda el log en logs/viernes.log
cd "$(dirname "$0")/.."
mkdir -p logs
pkill -INT -f "python -m viernes"
sleep 3
pkill -9 -f "python -m viernes"
setsid nohup .venv/bin/python -m viernes > logs/viernes.log 2>&1 < /dev/null &
sleep 15
grep -E "Bot ready|Error|Traceback" logs/viernes.log | head
