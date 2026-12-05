"""Fabricas de los servicios de voz: Whisper (voz a texto) y Piper (texto a voz)."""

from pipecat.services.piper.tts import PiperTTSService
from pipecat.services.whisper.stt import WhisperSTTService
from pipecat.transcriptions.language import Language

from viernes.config import Settings


def create_stt(settings: Settings) -> WhisperSTTService:
    """Whisper en CPU con int8: la GPU queda libre para el LLM."""
    return WhisperSTTService(
        device=settings.whisper_device,
        compute_type="int8",
        settings=WhisperSTTService.Settings(
            model=settings.whisper_model,
            language=Language.ES,
            hotwords="Viernes",  # sesga la transcripcion hacia la palabra de activacion
            no_speech_prob=0.6,  # descarta ruido que Whisper convierte en "no, no, no"
        ),
    )


def create_tts(settings: Settings) -> PiperTTSService:
    """Piper: ~0.05 s por segundo de audio en CPU (Kokoro tardaba ~0.55 s)."""
    return PiperTTSService(
        settings=PiperTTSService.Settings(
            voice=settings.piper_voice,
            length_scale=settings.voice_speed,
        ),
    )
