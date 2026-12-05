"""Logica pura de vision: decidir que fuente mirar y como armar el mensaje.

No depende de Pipecat ni de PIL, asi que se prueba con tests unitarios simples.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal

Source = Literal["screenVideo", "camera"]
SCREEN: Source = "screenVideo"
CAMERA: Source = "camera"

CAMERA_WORDS = (
    "camara",
    "me ves",
    "como me veo",
    "mi cara",
    "en la mano",
    "tengo puesto",
    "detras de mi",
    "mi cuarto",
    "a mi alrededor",
    "quien soy",
    "como estoy vestido",
)
SCREEN_WORDS = (
    "pantalla",
    "que ves",
    "ves esto",
    "mira",
    "miras",
    "viendo",
    "que hay",
    "lee",
    "codigo",
    "error",
    "esta ventana",
    "esto",
    "aqui",
    "ves",
    "puedes ver",
    "observa",
    "revisa",
    "analiza",
    "tengo abierto",
    "estoy haciendo",
)

Message = dict[str, Any]


def normalize(text: str) -> str:
    """Minusculas y sin tildes: 'Cámara' -> 'camara'."""
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def text_of(content: Any) -> str:
    """Texto de un mensaje, sea texto plano o lista multimodal (texto + imagen)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(
            p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
        )
    return ""


def pick_source(text: str) -> Source | None:
    """Fuente visual que pide la frase, o None si la pregunta no es visual.

    La camara tiene prioridad porque sus frases son mas especificas
    ("como me veo") que las de pantalla ("esto", "aqui").
    """
    t = normalize(text)
    if _has_any(t, CAMERA_WORDS):
        return CAMERA
    if _has_any(t, SCREEN_WORDS):
        return SCREEN
    return None


def _has_any(text: str, words: tuple[str, ...]) -> bool:
    """Busca palabras completas: 'ves' no cuenta en 'jueves', ni 'esto' en 'presupuesto'."""
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


def strip_old_images(messages: list[Message]) -> tuple[list[Message], int | None]:
    """Quita las imagenes del historial (conserva el texto) y ubica el ultimo mensaje del usuario.

    Asi cada respuesta solo carga la imagen actual y no fotos viejas.
    """
    cleaned: list[Message] = []
    last_user: int | None = None
    for i, m in enumerate(messages):
        if isinstance(m.get("content"), list):
            m = {**m, "content": text_of(m["content"])}
        cleaned.append(m)
        if m.get("role") == "user":
            last_user = i
    return cleaned, last_user


def describe(source: Source, possessive: bool = False) -> str:
    if source == SCREEN:
        return "su pantalla" if possessive else "la pantalla"
    return "su camara" if possessive else "la camara"


def build_user_content(
    text: str, source: Source, image_url: str | None, active: bool | None = None
) -> str | list[Message]:
    """Contenido del mensaje del usuario con la imagen adjunta, o con un aviso si no hay imagen.

    active: lo que dijo el navegador de la fuente (True encendida, False apagada, None no se sabe).
    """
    if image_url is None:
        if active:
            # compartida pero sin fotograma: Chrome no manda nada hasta que algo cambia
            return (
                f"{text}\n[Sistema: {describe(source)} esta compartida pero aun no llega "
                f"ninguna imagen. Pidele a MJ que mueva el mouse o cambie de ventana y repita.]"
            )
        button = "compartir pantalla" if source == SCREEN else "camara"
        return (
            f"{text}\n[Sistema: no recibes imagen de {describe(source)}. "
            f"Dile a MJ que la active con el boton de {button} en la pagina.]"
        )
    return [
        {"type": "text", "text": f"{text}\n[Sistema: imagen actual de {describe(source, True)}.]"},
        {"type": "image_url", "image_url": {"url": image_url}},
    ]
