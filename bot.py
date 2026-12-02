"""Viernes Live: asistente de voz en tiempo real, local, con palabra de activacion.

Pipeline: microfono (navegador, WebRTC) -> VAD Silero -> Whisper (CPU)
          -> palabra "Viernes" -> Ollama (qwen3.5) -> Piper (CPU) -> parlantes

Ejecutar:  python bot.py   y abrir http://localhost:7860/client en Chrome (Windows).
"""

import asyncio
import os
from pathlib import Path

import aiohttp
from dotenv import load_dotenv
from loguru import logger

from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.frames.frames import TTSSpeakFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.services.piper.tts import PiperTTSService
from pipecat.services.ollama.llm import OLLamaLLMService
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transcriptions.language import Language
from pipecat.transports.base_transport import TransportParams, VideoInSourceParams
from pipecat.turns.user_start import WakePhraseUserTurnStartStrategy
from pipecat.turns.user_stop import TurnAnalyzerUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies
from pipecat.workers.runner import WorkerRunner
from vision import VisionCache, VisionInjector

load_dotenv(override=True)

HERE = Path(__file__).parent

# Configuracion (se puede cambiar en .env)
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434/v1")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3.5:2b")
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")  # la GPU queda para el LLM
PIPER_VOICE = os.getenv("PIPER_VOICE", "es_MX-claude-high")
VOICE_SPEED = float(os.getenv("VOICE_SPEED", "0.9"))  # menor = habla mas rapido
WAKE_WORDS = [w.strip() for w in os.getenv("WAKE_WORDS", "viernes").split(",")]
AWAKE_SECONDS = float(os.getenv("AWAKE_SECONDS", "20"))  # conversacion libre tras activarla

SYSTEM_PROMPT = (HERE / "personalidad.md").read_text(encoding="utf-8")
OLLAMA_NATIVE = OLLAMA_URL.removesuffix("/").removesuffix("/v1")


async def keep_model_warm():
    """Carga el modelo al conectar y lo mantiene en memoria.

    Ollama descarga el modelo tras 5 min sin uso, y recargarlo tarda 15-20 s.
    """
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                await session.post(
                    f"{OLLAMA_NATIVE}/api/generate",
                    json={"model": OLLAMA_MODEL, "keep_alive": "10m"},
                    timeout=aiohttp.ClientTimeout(total=120),
                )
            except Exception as e:
                logger.warning(f"No se pudo precargar el modelo: {e}")
            await asyncio.sleep(240)


async def run_bot(transport):
    stt = WhisperSTTService(
        device=WHISPER_DEVICE,
        compute_type="int8",
        settings=WhisperSTTService.Settings(
            model=WHISPER_MODEL,
            language=Language.ES,
            hotwords="Viernes",  # sesga la transcripcion hacia la palabra de activacion
            no_speech_prob=0.6,  # descarta ruido que Whisper convierte en "no, no, no"
        ),
    )

    llm = OLLamaLLMService(
        base_url=OLLAMA_URL,
        settings=OLLamaLLMService.Settings(
            model=OLLAMA_MODEL,
            temperature=0.8,
            max_tokens=150,
            # Sin "thinking": es la mayor fuente de latencia en voz
            extra={"reasoning_effort": "none"},
        ),
    )

    # Piper: ~0.05 s por segundo de audio en esta CPU (Kokoro tardaba ~0.55)
    tts = PiperTTSService(
        settings=PiperTTSService.Settings(voice=PIPER_VOICE, length_scale=VOICE_SPEED),
    )

    wake = WakePhraseUserTurnStartStrategy(phrases=WAKE_WORDS, timeout=AWAKE_SECONDS)

    @wake.event_handler("on_wake_phrase_detected")
    async def on_wake(strategy, phrase):
        logger.info(f"Activada por: {phrase}")

    @wake.event_handler("on_wake_phrase_timeout")
    async def on_sleep(strategy):
        logger.info("Vuelve a modo espera (di 'Viernes' para activarla)")

    context = LLMContext(messages=[{"role": "system", "content": SYSTEM_PROMPT}])
    aggregators = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            # Sensibilidad normal para no perder el "Viernes" inicial; el ruido lo
            # filtra Whisper (no_speech_prob) y el eco lo cancela el navegador
            vad_analyzer=SileroVADAnalyzer(
                # stop_secs 0.5: no corta la frase en pedazos en cada pausa corta
                params=VADParams(confidence=0.7, start_secs=0.2, stop_secs=0.5, min_volume=0.6)
            ),
            # Inicio de turno: solo tras "Viernes". Fin de turno: Smart Turn.
            # Por defecto, si Smart Turn duda, espera 3 s de silencio; aqui 1 s.
            user_turn_strategies=UserTurnStrategies(
                start=[wake],
                stop=[
                    TurnAnalyzerUserTurnStopStrategy(
                        turn_analyzer=LocalSmartTurnAnalyzerV3(params=SmartTurnParams(stop_secs=1.0))
                    )
                ],
            ),
            # Por defecto un turno abierto sin actividad se cierra a los 5 s; aqui 1.2 s
            user_turn_stop_timeout=1.2,
        ),
    )

    vision_cache = VisionCache()
    pipeline = Pipeline(
        [
            transport.input(),
            vision_cache,  # guarda el ultimo fotograma de pantalla/camara
            stt,
            aggregators.user(),
            VisionInjector(vision_cache),  # adjunta la imagen si la pregunta es visual
            llm,
            tts,
            transport.output(),
            aggregators.assistant(),
        ]
    )

    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        idle_timeout_secs=None,  # escucha indefinidamente
    )

    @transport.event_handler("on_client_connected")
    async def on_client_connected(transport, client):
        logger.info("Cliente conectado")
        await worker.queue_frames(
            [TTSSpeakFrame("Sistemas en línea. Di Viernes cuando me necesites, si es que me necesitas.")]
        )

    @transport.event_handler("on_client_disconnected")
    async def on_client_disconnected(transport, client):
        logger.info("Cliente desconectado")
        await worker.cancel()

    warm_task = asyncio.create_task(keep_model_warm())
    try:
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        await runner.run()
    finally:
        warm_task.cancel()


async def bot(runner_args: RunnerArguments):
    transport_params = {
        "webrtc": lambda: TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            # 1 fotograma por segundo de la pantalla compartida y de la camara
            video_in_enabled=True,
            video_in_sources={
                "screenVideo": VideoInSourceParams(framerate=1),
                "camera": VideoInSourceParams(framerate=1),
            },
        ),
    }
    transport = await create_transport(runner_args, transport_params)
    await run_bot(transport)


if __name__ == "__main__":
    from pipecat.runner.run import main

    main()
