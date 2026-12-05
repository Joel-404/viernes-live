"""Conversion de fotogramas de video a imagenes JPEG para el LLM."""

import base64
import io

from PIL import Image

MAX_SIDE = 1024  # px; mas grande = mas lento y mas tokens
JPEG_QUALITY = 80


def encode_frame(image: bytes, size: tuple[int, int], fmt: str | None = None) -> str:
    """Bytes crudos de un fotograma -> data URL JPEG reducida a MAX_SIDE."""
    img = Image.frombytes(fmt or "RGB", size, image).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
