"""Vision de Viernes: pantalla compartida y camara del navegador.

VisionCache guarda el ultimo fotograma de cada fuente (1 por segundo).
VisionInjector, justo antes del LLM, adjunta la imagen al ultimo mensaje
de MJ cuando la pregunta trata de lo que hay en pantalla o en la camara.
Solo el mensaje actual lleva imagen: las anteriores se quitan del
historial para que cada respuesta no cargue fotos viejas.
"""

import asyncio
import base64
import io
import time
import unicodedata

from loguru import logger
from PIL import Image

from pipecat.frames.frames import Frame, InputImageRawFrame, LLMContextFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

SCREEN = "screenVideo"
CAMERA = "camera"
MAX_SIDE = 1024  # px; mas grande = mas lento y mas tokens
FRESH_SECONDS = 15  # un fotograma mas viejo se considera desactualizado

CAMERA_WORDS = (
    "camara", "me ves", "como me veo", "mi cara", "en la mano", "tengo puesto",
    "detras de mi", "mi cuarto", "a mi alrededor", "quien soy", "como estoy vestido",
)
SCREEN_WORDS = (
    "pantalla", "que ves", "ves esto", "mira", "miras", "viendo", "que hay", "lee",
    "codigo", "error", "esta ventana", "esto", "aqui",
)


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _text_of(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    return ""


def _encode(frame: InputImageRawFrame) -> str:
    img = Image.frombytes(frame.format or "RGB", frame.size, frame.image).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class VisionCache(FrameProcessor):
    """Guarda el ultimo fotograma por fuente y no deja pasar el video al resto."""

    def __init__(self):
        super().__init__()
        self.latest: dict[str, tuple[InputImageRawFrame, float]] = {}

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputImageRawFrame):
            source = frame.transport_source or CAMERA
            if source not in self.latest:
                logger.info(f"Vision: recibiendo video de '{source}'")
            self.latest[source] = (frame, time.time())
            return
        await self.push_frame(frame, direction)

    def get(self, source: str) -> InputImageRawFrame | None:
        item = self.latest.get(source)
        if item and time.time() - item[1] < FRESH_SECONDS:
            return item[0]
        return None


class VisionInjector(FrameProcessor):
    """Adjunta la pantalla o la camara a la pregunta de MJ cuando hace falta."""

    def __init__(self, cache: VisionCache):
        super().__init__()
        self._cache = cache

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, LLMContextFrame):
            try:
                await self._inject(frame.context)
            except Exception as e:
                logger.warning(f"Vision: no se pudo adjuntar la imagen: {e}")
        await self.push_frame(frame, direction)

    def _pick_source(self, text: str) -> str | None:
        t = _normalize(text)
        if any(w in t for w in CAMERA_WORDS):
            return CAMERA
        if any(w in t for w in SCREEN_WORDS):
            return SCREEN
        return None

    async def _inject(self, context):
        messages = context.get_messages()
        last_user = None
        for i, m in enumerate(messages):
            if isinstance(m.get("content"), list):
                # quita imagenes viejas del historial, conserva el texto
                messages[i] = {**m, "content": _text_of(m["content"])}
            if m.get("role") == "user":
                last_user = i
        if last_user is None:
            context.set_messages(messages)
            return

        text = _text_of(messages[last_user]["content"])
        source = self._pick_source(text)
        if source is None:
            context.set_messages(messages)
            return

        frame = self._cache.get(source)
        if frame is None and source == SCREEN:
            # pidio algo visual sin decir cual: usa la camara si no hay pantalla
            frame = self._cache.get(CAMERA)
            source = CAMERA if frame else SCREEN

        if frame is None:
            name = "la pantalla" if source == SCREEN else "la camara"
            messages[last_user] = {
                **messages[last_user],
                "content": f"{text}\n[Sistema: no recibes imagen de {name}. Dile a MJ que la active "
                f"con el boton de {'compartir pantalla' if source == SCREEN else 'camara'} en la pagina.]",
            }
            logger.info(f"Vision: pidio {name} pero no esta activa")
        else:
            url = await asyncio.to_thread(_encode, frame)
            name = "su pantalla" if source == SCREEN else "su camara"
            messages[last_user] = {
                **messages[last_user],
                "content": [
                    {"type": "text", "text": f"{text}\n[Sistema: imagen actual de {name}.]"},
                    {"type": "image_url", "image_url": {"url": url}},
                ],
            }
            logger.info(f"Vision: adjunte {name} ({frame.size[0]}x{frame.size[1]})")
        context.set_messages(messages)
