"""Ensamblado del pipeline de voz y ciclo de vida de una sesion.

microfono (WebRTC) -> VAD -> Whisper -> "Viernes" -> [vision] -> Ollama -> Piper -> parlantes
"""

import asyncio

from loguru import logger
from pipecat.frames.frames import TTSSpeakFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.transports.base_transport import BaseTransport
from pipecat.workers.runner import WorkerRunner

from viernes.config import Settings
from viernes.services import create_llm, create_stt, create_tts, keep_model_warm
from viernes.turns import create_context_aggregators
from viernes.vision.processors import VisionCache, VisionInjector

GREETING = "Sistemas en línea. Di Viernes cuando me necesites, si es que me necesitas."


def build_pipeline(
    transport: BaseTransport, settings: Settings, vision_cache: VisionCache
) -> Pipeline:
    aggregators = create_context_aggregators(settings)
    return Pipeline(
        [
            transport.input(),
            vision_cache,  # guarda el ultimo fotograma de pantalla/camara
            create_stt(settings),
            aggregators.user(),
            VisionInjector(vision_cache),  # adjunta la imagen si la pregunta es visual
            create_llm(settings),
            create_tts(settings),
            transport.output(),
            aggregators.assistant(),
        ]
    )


async def run_session(transport: BaseTransport, settings: Settings) -> None:
    """Corre una conversacion completa con un cliente conectado."""
    vision_cache = VisionCache()
    worker = PipelineWorker(
        build_pipeline(transport, settings, vision_cache),
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        idle_timeout_secs=None,  # escucha indefinidamente
    )

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info("Cliente conectado")
        # El navegador avisa cuando enciende/apaga la camara o la pantalla compartida
        if hasattr(client, "add_event_handler"):
            client.add_event_handler("track-status", vision_cache.on_track_status)
        await worker.queue_frames([TTSSpeakFrame(GREETING)])

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info("Cliente desconectado")
        await worker.cancel()

    warm_task = asyncio.create_task(keep_model_warm(settings))
    try:
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        await runner.run()
    finally:
        warm_task.cancel()
