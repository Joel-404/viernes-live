"""Procesadores de vision dentro del pipeline de Pipecat.

VisionCache guarda el ultimo fotograma de cada fuente (pantalla y camara).
VisionInjector, justo antes del LLM, adjunta la imagen al ultimo mensaje
de MJ cuando la pregunta trata de lo que hay en pantalla o en la camara.

Por que no se descartan fotogramas "viejos" (cambio de la v3):
Chrome solo envia un fotograma de la pantalla compartida cuando algo cambia.
Con una pantalla quieta (un editor, un documento) pueden pasar minutos sin
fotogramas nuevos, y el ultimo sigue siendo exactamente lo que se ve. La v2
los daba por vencidos a los 15 s y por eso Viernes decia que no veia nada.
Ahora el fotograma vale mientras la fuente siga activa; se borra cuando MJ
deja de compartir (mensaje trackStatus del navegador).
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from loguru import logger
from pipecat.frames.frames import Frame, InputImageRawFrame, LLMContextFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from viernes.vision.imaging import encode_frame, max_side_for
from viernes.vision.intent import (
    CAMERA,
    SCREEN,
    Source,
    build_user_content,
    describe,
    pick_source,
    strip_old_images,
    text_of,
)

# Indice del transceiver WebRTC de cada fuente en el cliente de Pipecat:
# 0 microfono, 1 camara, 2 pantalla compartida.
RECEIVER_SOURCES: dict[int, Source] = {1: CAMERA, 2: SCREEN}


class VisionCache(FrameProcessor):
    """Guarda el ultimo fotograma por fuente y no deja pasar el video al resto del pipeline."""

    def __init__(self, clock: Callable[[], float] = time.time):
        super().__init__()
        self._clock = clock
        self._latest: dict[str, tuple[InputImageRawFrame, float]] = {}
        # True/False segun el navegador; ausente = aun no sabemos
        self._active: dict[str, bool] = {}

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputImageRawFrame):
            self.remember(frame)
            return
        await self.push_frame(frame, direction)

    def remember(self, frame: InputImageRawFrame) -> None:
        source = frame.transport_source or CAMERA
        if source not in self._latest:
            w, h = frame.size
            logger.info(f"Vision: primer fotograma de {describe(source)} ({w}x{h})")
        self._latest[source] = (frame, self._clock())

    def set_active(self, source: str, enabled: bool) -> None:
        """El navegador avisa que la fuente se encendio o se apago."""
        if self._active.get(source) == enabled:
            return
        self._active[source] = enabled
        if not enabled:
            self._latest.pop(source, None)  # lo que se veia ya no esta en pantalla
        estado = "activa" if enabled else "apagada"
        logger.info(f"Vision: {describe(source)} {estado}")

    async def on_track_status(self, _connection, receiver_index: int, enabled: bool) -> None:
        """Handler del evento 'track-status' de SmallWebRTCConnection."""
        source = RECEIVER_SOURCES.get(receiver_index)
        if source:
            self.set_active(source, enabled)

    def is_active(self, source: str) -> bool | None:
        return self._active.get(source)

    def get(self, source: str) -> InputImageRawFrame | None:
        """Ultimo fotograma de la fuente, o None si no hay o la fuente se apago."""
        if self._active.get(source) is False:
            return None
        item = self._latest.get(source)
        return item[0] if item else None

    def age(self, source: str) -> float | None:
        item = self._latest.get(source)
        return self._clock() - item[1] if item else None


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
            except Exception as e:  # la vision nunca debe tumbar la conversacion
                logger.warning(f"Vision: no se pudo adjuntar la imagen: {e}")
        await self.push_frame(frame, direction)

    def _resolve(self, source: Source) -> tuple[Source, InputImageRawFrame | None]:
        """Si pidio algo visual sin decir cual y no hay pantalla, usa la camara."""
        frame = self._cache.get(source)
        if frame is None and source == SCREEN:
            camera = self._cache.get(CAMERA)
            if camera is not None:
                return CAMERA, camera
        return source, frame

    async def _inject(self, context) -> None:
        messages, last_user = strip_old_images(context.get_messages())
        if last_user is not None:
            text = text_of(messages[last_user]["content"])
            requested = pick_source(text)
            if requested is not None:
                source, frame = self._resolve(requested)
                url = None
                if frame is not None:
                    url = await asyncio.to_thread(
                        encode_frame, frame.image, frame.size, frame.format, max_side_for(source)
                    )
                    w, h = frame.size
                    age = self._cache.age(source) or 0
                    logger.info(
                        f"Vision: adjunte {describe(source, True)} ({w}x{h}, hace {age:.0f} s)"
                    )
                else:
                    logger.info(
                        f"Vision: pidio {describe(source)} sin imagen "
                        f"(activa={self._cache.is_active(source)})"
                    )
                messages[last_user] = {
                    **messages[last_user],
                    "content": build_user_content(
                        text, source, url, active=self._cache.is_active(source)
                    ),
                }
        context.set_messages(messages)
