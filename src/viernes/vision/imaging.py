"""Conversion de fotogramas de video a imagenes JPEG para el LLM."""

import base64
import io

from PIL import Image

# px del lado mayor. La pantalla necesita mas resolucion para leer texto;
# la camara no. Mas grande = mas lento y mas tokens.
SCREEN_MAX_SIDE = 1280
CAMERA_MAX_SIDE = 768
JPEG_QUALITY = 80


def max_side_for(source: str) -> int:
    return SCREEN_MAX_SIDE if source == "screenVideo" else CAMERA_MAX_SIDE


def encode_frame(
    image: bytes, size: tuple[int, int], fmt: str | None = None, max_side: int = SCREEN_MAX_SIDE
) -> str:
    """Bytes crudos de un fotograma -> data URL JPEG reducida a max_side."""
    img = Image.frombytes(fmt or "RGB", size, image).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
