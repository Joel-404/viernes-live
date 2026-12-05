"""Gestion de turnos: cuando empieza a hablar MJ y cuando termino.

- Inicio de turno: solo tras la palabra de activacion ("Viernes").
- Fin de turno: Smart Turn v3, que decide por la entonacion y no por un silencio fijo.
"""

from loguru import logger
from pipecat.audio.turn.smart_turn.base_smart_turn import SmartTurnParams
from pipecat.audio.turn.smart_turn.local_smart_turn_v3 import LocalSmartTurnAnalyzerV3
from pipecat.audio.vad.silero import SileroVADAnalyzer
from pipecat.audio.vad.vad_analyzer import VADParams
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.turns.user_start import WakePhraseUserTurnStartStrategy
from pipecat.turns.user_stop import TurnAnalyzerUserTurnStopStrategy
from pipecat.turns.user_turn_strategies import UserTurnStrategies

from viernes.config import Settings


def create_wake_strategy(settings: Settings) -> WakePhraseUserTurnStartStrategy:
    wake = WakePhraseUserTurnStartStrategy(
        phrases=list(settings.wake_words), timeout=settings.awake_seconds
    )

    @wake.event_handler("on_wake_phrase_detected")
    async def on_wake(strategy, phrase):
        logger.info(f"Activada por: {phrase}")

    @wake.event_handler("on_wake_phrase_timeout")
    async def on_sleep(strategy):
        logger.info("Vuelve a modo espera (di 'Viernes' para activarla)")

    return wake


def create_context_aggregators(settings: Settings) -> LLMContextAggregatorPair:
    """Contexto de la conversacion con la personalidad como prompt de sistema."""
    context = LLMContext(messages=[{"role": "system", "content": settings.system_prompt}])
    return LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            # Sensibilidad normal para no perder el "Viernes" inicial; el ruido lo
            # filtra Whisper (no_speech_prob) y el eco lo cancela el navegador.
            # stop_secs 0.5: no corta la frase en pedazos en cada pausa corta.
            vad_analyzer=SileroVADAnalyzer(
                params=VADParams(confidence=0.7, start_secs=0.2, stop_secs=0.5, min_volume=0.6)
            ),
            # Por defecto, si Smart Turn duda, espera 3 s de silencio; aqui 1 s.
            user_turn_strategies=UserTurnStrategies(
                start=[create_wake_strategy(settings)],
                stop=[
                    TurnAnalyzerUserTurnStopStrategy(
                        turn_analyzer=LocalSmartTurnAnalyzerV3(
                            params=SmartTurnParams(stop_secs=1.0)
                        )
                    )
                ],
            ),
            # Por defecto un turno abierto sin actividad se cierra a los 5 s; aqui 1.2 s
            user_turn_stop_timeout=1.2,
        ),
    )
