"""Mide cada pieza de Viernes en este equipo para decidir que optimizar."""
import json
import time
import urllib.request

import numpy as np

FRASE = "Claro, MJ. Aunque programar a estas horas no es precisamente brillante, aquí tienes la respuesta que pediste."


def t():
    return time.perf_counter()


# ---------- TTS: Kokoro ----------
from kokoro_onnx import Kokoro
from pipecat.services.kokoro.tts import KOKORO_CACHE_DIR

k = Kokoro(str(KOKORO_CACHE_DIR / "kokoro-v1.0.onnx"), str(KOKORO_CACHE_DIR / "voices-v1.0.bin"))
k.create("hola", voice="ef_dora", lang="es")  # calentamiento
s = t()
audio, sr = k.create(FRASE, voice="ef_dora", lang="es")
dur = len(audio) / sr
print(f"[TTS] Kokoro ef_dora: {t() - s:.2f}s para {dur:.1f}s de audio (RTF {(t() - s) / dur:.2f})")
muestra = audio, sr

# ---------- TTS: Piper ----------
from pathlib import Path
from piper import PiperVoice
from piper.download_voices import download_voice

d = Path.home() / ".cache/pipecat/piper"
d.mkdir(parents=True, exist_ok=True)
for v in ["es_MX-claude-high", "es_AR-daniela-high", "es_ES-sharvard-medium"]:
    try:
        if not (d / f"{v}.onnx").exists():
            download_voice(v, d)
        pv = PiperVoice.load(d / f"{v}.onnx")
        list(pv.synthesize("hola"))
        s = t()
        chunks = list(pv.synthesize(FRASE))
        el = t() - s
        n = sum(len(c.audio_int16_array) for c in chunks)
        dur = n / chunks[0].sample_rate
        print(f"[TTS] Piper {v}: {el:.2f}s para {dur:.1f}s de audio (RTF {el / dur:.2f})")
    except Exception as e:
        print(f"[TTS] Piper {v}: error {e}")

# ---------- STT: Whisper ----------
from faster_whisper import WhisperModel

a, sr = muestra
a16 = np.interp(np.linspace(0, len(a), int(len(a) * 16000 / sr)), np.arange(len(a)), a).astype(np.float32)
for m in ["base", "small"]:
    wm = WhisperModel(m, device="cpu", compute_type="int8")
    list(wm.transcribe(a16[:16000], language="es")[0])
    s = t()
    seg, _ = wm.transcribe(a16, language="es", beam_size=1)
    txt = " ".join(x.text for x in seg)
    print(f"[STT] Whisper {m} CPU: {t() - s:.2f}s -> {txt.strip()[:70]}")

# ---------- LLM: Ollama ----------
for model in ["qwen3.5:4b", "qwen3.5:2b"]:
    body = {
        "model": model, "stream": True, "reasoning_effort": "none", "max_tokens": 80,
        "messages": [{"role": "user", "content": "Explicame en dos frases que es una API."}],
    }
    req = urllib.request.Request("http://localhost:11434/v1/chat/completions",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        s = t(); first = None; n = 0
        with urllib.request.urlopen(req, timeout=180) as r:
            for line in r:
                line = line.decode().strip()
                if not line.startswith("data:") or "[DONE]" in line:
                    continue
                c = json.loads(line[5:])["choices"][0]["delta"].get("content")
                if c:
                    first = first or t() - s
                    n += 1
        tot = t() - s
        print(f"[LLM] {model}: primer token {first:.2f}s, ~{n / max(tot - first, 1e-3):.0f} tok/s, total {tot:.2f}s")
    except Exception as e:
        print(f"[LLM] {model}: error {e}")
