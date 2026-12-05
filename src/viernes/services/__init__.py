"""Adaptadores de los servicios externos: STT, LLM y TTS."""

from viernes.services.llm import create_llm, keep_model_warm
from viernes.services.speech import create_stt, create_tts

__all__ = ["create_llm", "create_stt", "create_tts", "keep_model_warm"]
