import base64
import io

from PIL import Image

from viernes.vision.imaging import MAX_SIDE, encode_frame


def test_encode_frame_downscales_to_jpeg():
    size = (2000, 1000)
    raw = Image.new("RGB", size, (10, 20, 30)).tobytes()
    url = encode_frame(raw, size)
    assert url.startswith("data:image/jpeg;base64,")
    img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert img.format == "JPEG"
    assert max(img.size) == MAX_SIDE
    assert img.size == (1024, 512)  # conserva la proporcion
