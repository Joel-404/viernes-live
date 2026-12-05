"""Procesadores de vision dentro del pipeline de Pipecat.

VisionCache guarda el ultimo fotograma de cada fuente (1 por segundo).
VisionInjector, justo antes del LLM, adjunta la imagen al ultimo mensaje
de MJ cuando la pregunta trata de lo que hay en pantalla o en la camara.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

from loguru import logger
from pipecat.frames.frames import Frame, InputImageRawFrame, LLMContextFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor

from viernes.vision.imaging import encode_frame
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

FRESH_SECONDS = 15  # un fotograma mas viejo se considera desactualizado


class VisionCache(FrameProcessor):
    """Guarda el ultimo fotograma por fuente y no deja pasar el video al resto del pipeline."""

    def __init__(self, clock: Callable[[], float] = time.time):
        super().__init__()
        self._clock = clock
        self._latest: dict[str, tuple[InputImageRawFrame, float]] = {}

    async def process_frame(self, frame: Frame, direction: FrameDirection):
        await super().process_frame(frame, direction)
        if isinstance(frame, InputImageRawFrame):
            source = frame.transport_source or CAMERA
            if source not in self._latest:
                logger.info(f"Vision: recibiendo video de '{source}'")
            self._latest[source] = (frame, self._clock())
            return
        await self.push_frame(frame, direction)

    def get(self, source: str) -> InputImageRawFrame | None:
        """Ultimo fotograma de la fuente, o None si no hay o esta desactualizado."""
        item = self._latest.get(source)
        if item and self._clock() - item[1] < FRESH_SECONDS:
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
            except Exception as e:  # la vision nunca debe tumbar la conversacion
                logger.warning(f"Vision: no se pudo adjuntar la imagen: {e}")
        await self.push_frame(frame, direction)

    def _resolve(self, source: Source) -> tuple[Source, InputImageRawFrame | None]:
        """Si pidio algo visual sin decir cual y no hay pantalla, usa la camara."""
        frame = self._cache.get(source)
        if frame is None and source == SCREEN:
            frame = self._cache.get(CAMERA)
            source = CAMERA if frame else SCREEN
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
                        encode_frame, frame.image, frame.size, frame.format
                    )
                    w, h = frame.size
                    logger.info(f"Vision: adjunte {describe(source, True)} ({w}x{h})")
                else:
                    logger.info(f"Vision: pidio {describe(source)} pero no esta activa")
                messages[last_user] = {
                    **messages[last_user],
                    "content": build_user_content(text, source, url),
                }
        context.set_messages(messages)
