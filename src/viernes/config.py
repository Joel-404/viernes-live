"""Configuracion de Viernes Live, leida de variables de entorno (.env).

Toda la configuracion vive en un unico objeto inmutable (`Settings`) que se
construye una vez al arrancar y se pasa explicitamente a cada componente.
Asi ningun modulo lee `os.environ` por su cuenta y los tests pueden crear
configuraciones a medida sin tocar el entorno.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path


class ConfigError(ValueError):
    """Una variable de entorno tiene un valor invalido."""


def _float(env: Mapping[str, str], key: str, default: float) -> float:
    raw = env.get(key)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError as e:
        raise ConfigError(f"{key} debe ser un numero, se recibio {raw!r}") from e


def _list(env: Mapping[str, str], key: str, default: str) -> tuple[str, ...]:
    raw = env.get(key) or default
    items = tuple(w.strip() for w in raw.split(",") if w.strip())
    if not items:
        raise ConfigError(f"{key} no puede estar vacio")
    return items


def _default_personality() -> str:
    return (
        resources.files("viernes.prompts").joinpath("personalidad.md").read_text(encoding="utf-8")
    )


@dataclass(frozen=True)
class Settings:
    """Parametros de ejecucion. Los valores por defecto son los medidos en desarrollo."""

    # LLM (Ollama, API compatible con OpenAI)
    ollama_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen3.5:2b"
    llm_temperature: float = 0.8
    llm_max_tokens: int = 150
    keep_alive_interval_secs: float = 240.0

    # Voz a texto (faster-whisper). En CPU para dejar la GPU de 4 GB al LLM.
    whisper_model: str = "base"
    whisper_device: str = "cpu"

    # Texto a voz (Piper)
    piper_voice: str = "es_MX-claude-high"
    voice_speed: float = 0.9  # length_scale de Piper: menor = habla mas rapido

    # Activacion
    wake_words: tuple[str, ...] = ("viernes",)
    awake_seconds: float = 20.0

    # Prompt de sistema (personalidad)
    system_prompt: str = field(default_factory=_default_personality, repr=False)

    @property
    def ollama_native_url(self) -> str:
        """URL de la API nativa de Ollama (sin el sufijo /v1 de la API OpenAI)."""
        return self.ollama_url.removesuffix("/").removesuffix("/v1")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        """Construye la configuracion desde un mapa de variables (por defecto `os.environ`)."""
        env = os.environ if env is None else env
        d = cls.__dataclass_fields__

        personality_file = env.get("PERSONALITY_FILE")
        prompt = (
            Path(personality_file).read_text(encoding="utf-8")
            if personality_file
            else _default_personality()
        )

        speed = _float(env, "VOICE_SPEED", d["voice_speed"].default)
        awake = _float(env, "AWAKE_SECONDS", d["awake_seconds"].default)
        if speed <= 0:
            raise ConfigError("VOICE_SPEED debe ser mayor que 0")
        if awake <= 0:
            raise ConfigError("AWAKE_SECONDS debe ser mayor que 0")

        return cls(
            ollama_url=env.get("OLLAMA_URL") or d["ollama_url"].default,
            ollama_model=env.get("OLLAMA_MODEL") or d["ollama_model"].default,
            whisper_model=env.get("WHISPER_MODEL") or d["whisper_model"].default,
            whisper_device=env.get("WHISPER_DEVICE") or d["whisper_device"].default,
            piper_voice=env.get("PIPER_VOICE") or d["piper_voice"].default,
            voice_speed=speed,
            wake_words=_list(env, "WAKE_WORDS", "viernes"),
            awake_seconds=awake,
            system_prompt=prompt,
        )


def load_settings() -> Settings:
    """Carga `.env` del directorio actual (si existe) y devuelve la configuracion."""
    from dotenv import load_dotenv

    load_dotenv(override=True)
    return Settings.from_env()
