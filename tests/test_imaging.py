import base64
import io

from PIL import Image

from viernes.vision.imaging import CAMERA_MAX_SIDE, SCREEN_MAX_SIDE, encode_frame, max_side_for


def decode(url):
    return Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))


def test_encode_frame_downscales_to_jpeg():
    size = (2560, 1280)
    raw = Image.new("RGB", size, (10, 20, 30)).tobytes()
    url = encode_frame(raw, size)
    assert url.startswith("data:image/jpeg;base64,")
    img = decode(url)
    assert img.format == "JPEG"
    assert img.size == (SCREEN_MAX_SIDE, SCREEN_MAX_SIDE // 2)  # conserva la proporcion


def test_camera_uses_smaller_images_than_screen():
    assert max_side_for("screenVideo") == SCREEN_MAX_SIDE
    assert max_side_for("camera") == CAMERA_MAX_SIDE < SCREEN_MAX_SIDE
    size = (1920, 1080)
    raw = Image.new("RGB", size).tobytes()
    assert max(decode(encode_frame(raw, size, max_side=CAMERA_MAX_SIDE)).size) == CAMERA_MAX_SIDE
