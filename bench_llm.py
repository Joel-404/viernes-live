"""Mide el LLM ya cargado (3 intentos) y muestra el reparto GPU/CPU."""
import json
import subprocess
import sys
import time
import urllib.request

model = sys.argv[1]
ctx = int(sys.argv[2]) if len(sys.argv) > 2 else None


def run():
    body = {"model": model, "stream": True, "think": False,
            "messages": [{"role": "user", "content": "Explicame en dos frases que es una API."}],
            "options": {"num_predict": 80, **({"num_ctx": ctx} if ctx else {})}, "keep_alive": "30m"}
    req = urllib.request.Request("http://localhost:11434/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    s = time.perf_counter(); first = None; last = None
    with urllib.request.urlopen(req, timeout=300) as r:
        for line in r:
            d = json.loads(line)
            if d.get("message", {}).get("content"):
                first = first or time.perf_counter() - s
            if d.get("done"):
                last = d
    rate = last["eval_count"] / (last["eval_duration"] / 1e9)
    print(f"{model} ctx={ctx}: primer token {first:.2f}s, {rate:.0f} tok/s, carga {last.get('load_duration', 0) / 1e9:.1f}s")


for _ in range(3):
    run()
print(subprocess.run(["ollama", "ps"], capture_output=True, text=True).stdout)
