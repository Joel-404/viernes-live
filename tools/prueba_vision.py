"""Prueba de punta a punta de la vision, sin navegador ni microfono.

Se conecta a Viernes como lo haria Chrome (WebRTC con 3 transceivers),
comparte una "pantalla" ESTATICA (como un editor quieto: Chrome solo manda
fotogramas cuando algo cambia), espera mas de 15 s y pregunta por texto
que hay en la pantalla. Imprime lo que responde Viernes.

Uso, con Viernes corriendo:  .venv/bin/python tools/prueba_vision.py
"""

import asyncio
import json
import uuid

import aiohttp
import numpy as np
from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack
from aiortc.mediastreams import AudioStreamTrack
from av import VideoFrame
from PIL import Image, ImageDraw, ImageFont

URL = "http://localhost:7860/api/offer"
PREGUNTA = "Viernes, ¿qué ves en mi pantalla?"
ESPERA_ESTATICA = 25  # s sin fotogramas nuevos antes de preguntar


def pantalla_falsa() -> np.ndarray:
    # Contenido distinto a los ejemplos de personalidad.md, para que no pueda adivinarlo
    img = Image.new("RGB", (1280, 720), "white")
    d = ImageDraw.Draw(img)
    big = ImageFont.load_default(size=40)
    d.rectangle([0, 0, 1280, 60], fill="#217346")
    d.text((20, 10), "Excel - Presupuesto tienda diciembre", fill="white", font=big)
    d.text((60, 160), "Zapatos deportivos      45 unidades", fill="black", font=big)
    d.text((60, 230), "Perfume Oud             12 unidades", fill="black", font=big)
    d.text((60, 330), "TOTAL VENTAS: 3.480.000 COP", fill="#c00000", font=big)
    return np.array(img)


class PantallaEstatica(VideoStreamTrack):
    """Manda 3 fotogramas y luego se queda quieta, como una pantalla sin cambios."""

    def __init__(self):
        super().__init__()
        self.img = pantalla_falsa()
        self.n = 0

    async def recv(self):
        self.n += 1
        if self.n > 3:
            await asyncio.sleep(3600)
        pts, tb = await self.next_timestamp()
        f = VideoFrame.from_ndarray(self.img, format="rgb24")
        f.pts, f.time_base = pts, tb
        return f


async def main():
    pc = RTCPeerConnection()
    pc.addTransceiver("audio", direction="sendrecv")
    pc.addTransceiver("video", direction="sendrecv")
    screen = pc.addTransceiver("video", direction="sendonly")
    pc.getTransceivers()[0].sender.replaceTrack(AudioStreamTrack())
    dc = pc.createDataChannel("chat", ordered=True)
    abierto = asyncio.Event()
    respuesta: list[str] = []
    terminado = asyncio.Event()

    def enviar(msg):
        dc.send(json.dumps(msg))

    def track_status(i, enabled):
        enviar({"type": "signalling",
                "message": {"type": "trackStatus", "receiver_index": i, "enabled": enabled}})

    @dc.on("open")
    def _():
        abierto.set()

    @dc.on("message")
    def _(raw):
        try:
            msg = json.loads(raw)
        except ValueError:
            return
        t, data = msg.get("type"), msg.get("data") or {}
        if t == "bot-llm-text":
            respuesta.append(data.get("text", ""))
        elif t == "bot-llm-stopped" and respuesta:
            terminado.set()

    await pc.setLocalDescription(await pc.createOffer())
    async with aiohttp.ClientSession() as s:
        r = await s.post(URL, json={"sdp": pc.localDescription.sdp, "type": "offer"})
        ans = await r.json()
    await pc.setRemoteDescription(RTCSessionDescription(sdp=ans["sdp"], type=ans["type"]))
    await asyncio.wait_for(abierto.wait(), 20)
    enviar({"label": "rtvi-ai", "type": "client-ready", "id": str(uuid.uuid4()),
            "data": {"version": "1.0.0"}})
    track_status(0, True)
    track_status(1, False)
    track_status(2, False)
    print("Conectado. Compartiendo pantalla estatica...", flush=True)
    await asyncio.sleep(3)
    screen.sender.replaceTrack(PantallaEstatica())
    track_status(2, True)
    print(f"Esperando {ESPERA_ESTATICA} s sin cambios en la pantalla...", flush=True)
    await asyncio.sleep(ESPERA_ESTATICA)
    print(f"Pregunta: {PREGUNTA}", flush=True)
    enviar({"label": "rtvi-ai", "type": "send-text", "id": str(uuid.uuid4()),
            "data": {"content": PREGUNTA, "options": {"run_immediately": True,
                                                      "audio_response": False}}})
    try:
        await asyncio.wait_for(terminado.wait(), 120)
    except TimeoutError:
        print("Sin respuesta en 120 s", flush=True)
    print("Viernes:", "".join(respuesta).strip(), flush=True)
    await pc.close()


if __name__ == "__main__":
    asyncio.run(main())
