"""Prueba rapida de Viernes Live: crea los servicios de bot.py y mide el LLM."""
import asyncio
import json
import sys
import time
import urllib.request

import bot
from pipecat.services.piper.tts import PiperTTSService
from pipecat.services.whisper.stt import WhisperSTTService

print("Config:", bot.OLLAMA_MODEL, "| whisper", bot.WHISPER_MODEL, "| voz", bot.PIPER_VOICE)
PiperTTSService(settings=PiperTTSService.Settings(voice=bot.PIPER_VOICE, length_scale=bot.VOICE_SPEED))
print("Piper: voz cargada")
WhisperSTTService(device="cpu", compute_type="int8", settings=WhisperSTTService.Settings(model=bot.WHISPER_MODEL))
print("Whisper: ok")


async def warm_once():
    task = asyncio.create_task(bot.keep_model_warm())
    await asyncio.sleep(25)
    task.cancel()

asyncio.run(warm_once())

body = {"model": bot.OLLAMA_MODEL, "reasoning_effort": "none", "max_tokens": 60,
        "messages": [{"role": "system", "content": bot.SYSTEM_PROMPT},
                     {"role": "user", "content": " ".join(sys.argv[1:]) or "Viernes, como estas?"}]}
req = urllib.request.Request(bot.OLLAMA_URL + "/chat/completions", data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
s = time.time()
r = json.load(urllib.request.urlopen(req, timeout=120))
print(f"LLM ({time.time() - s:.1f}s): {r['choices'][0]['message']['content']}")
