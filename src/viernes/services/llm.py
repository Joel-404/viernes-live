"""LLM local con Ollama y la tarea que lo mantiene cargado en memoria."""

import asyncio

import aiohttp
from loguru import logger
from pipecat.services.ollama.llm import OLLamaLLMService

from viernes.config import Settings


def create_llm(settings: Settings) -> OLLamaLLMService:
    return OLLamaLLMService(
        base_url=settings.ollama_url,
        settings=OLLamaLLMService.Settings(
            model=settings.ollama_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            # Sin "thinking": es la mayor fuente de latencia en voz
            extra={"reasoning_effort": "none"},
        ),
    )


async def keep_model_warm(settings: Settings) -> None:
    """Carga el modelo al conectar y lo mantiene en memoria indefinidamente.

    Ollama descarga el modelo tras 5 min sin uso, y recargarlo tarda 15-20 s.
    Se pide `keep_alive` de 10 min y se renueva cada `keep_alive_interval_secs`.
    """
    url = f"{settings.ollama_native_url}/api/generate"
    payload = {"model": settings.ollama_model, "keep_alive": "10m"}
    async with aiohttp.ClientSession() as session:
        while True:
            try:
                await session.post(url, json=payload, timeout=aiohttp.ClientTimeout(total=120))
            except Exception as e:  # red caida u Ollama apagado: se reintenta en el siguiente ciclo
                logger.warning(f"No se pudo precargar el modelo: {e}")
            await asyncio.sleep(settings.keep_alive_interval_secs)
