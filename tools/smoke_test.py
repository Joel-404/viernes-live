"""Prueba rapida de humo: crea los servicios reales y mide una respuesta del LLM.

Uso:  python tools/smoke_test.py "Viernes, como estas?"
"""

import asyncio
import json
import sys
import time
import urllib.request

from viernes.config import load_settings
from viernes.services import create_stt, create_tts, keep_model_warm

settings = load_settings()
print("Config:", settings.ollama_model, "| whisper", settings.whisper_model, "| voz", settings.piper_voice)
create_tts(settings)
print("Piper: voz cargada")
create_stt(settings)
print("Whisper: ok")


async def warm_once():
    task = asyncio.create_task(keep_model_warm(settings))
    await asyncio.sleep(25)
    task.cancel()


asyncio.run(warm_once())

body = {
    "model": settings.ollama_model,
    "reasoning_effort": "none",
    "max_tokens": 60,
    "messages": [
        {"role": "system", "content": settings.system_prompt},
        {"role": "user", "content": " ".join(sys.argv[1:]) or "Viernes, como estas?"},
    ],
}
req = urllib.request.Request(
    settings.ollama_url + "/chat/completions",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
s = time.time()
r = json.load(urllib.request.urlopen(req, timeout=120))
print(f"LLM ({time.time() - s:.1f}s): {r['choices'][0]['message']['content']}")
