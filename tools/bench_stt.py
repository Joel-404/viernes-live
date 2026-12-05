"""Compara configuraciones de Whisper en CPU con una frase de ~3 s."""
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel
from piper import PiperVoice

pv = PiperVoice.load(Path.home() / ".cache/pipecat/piper/es_ES-sharvard-medium.onnx")
ch = list(pv.synthesize("Viernes, recomiéndame una película de ciencia ficción para esta noche."))
a = np.concatenate([c.audio_float_array for c in ch])
sr = ch[0].sample_rate
a16 = np.interp(np.linspace(0, len(a), int(len(a) * 16000 / sr)), np.arange(len(a)), a).astype(np.float32)
print(f"audio {len(a16) / 16000:.1f}s")

import sys
dev = sys.argv[1] if len(sys.argv) > 1 else "cpu"
ct = "int8_float16" if dev == "cuda" else "int8"
for model, threads, beam in [("small", 0, 1), ("medium", 0, 1)] if dev == "cuda" else [("base", 0, 5), ("small", 0, 5)]:
    wm = WhisperModel(model, device=dev, compute_type=ct, cpu_threads=threads)
    list(wm.transcribe(a16[:16000], language="es", beam_size=beam)[0])
    ts = []
    for _ in range(2):
        s = time.perf_counter()
        txt = " ".join(x.text for x in wm.transcribe(a16, language="es", beam_size=beam,
                                                     condition_on_previous_text=False)[0])
        ts.append(time.perf_counter() - s)
    print(f"{model.split('/')[-1]} hilos={threads} beam={beam}: {min(ts):.2f}s -> {txt.strip()}")
