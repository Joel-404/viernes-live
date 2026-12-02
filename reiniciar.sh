#!/usr/bin/env bash
# Reinicia Viernes Live en segundo plano y guarda el log en viernes.log
cd "$(dirname "$0")"
pkill -INT -f "python bot.py"
sleep 3
pkill -9 -f "python bot.py"
setsid nohup .venv/bin/python bot.py > viernes.log 2>&1 < /dev/null &
sleep 15
grep -E "Bot ready|Error|Traceback" viernes.log | head
