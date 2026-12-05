"""Pruebas de los procesadores de vision. Requieren Pipecat instalado."""

import pytest

pytest.importorskip("pipecat")

from PIL import Image  # noqa: E402
from pipecat.frames.frames import InputImageRawFrame  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402

from viernes.vision.processors import FRESH_SECONDS, VisionCache, VisionInjector  # noqa: E402


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def frame(source):
    f = InputImageRawFrame(image=Image.new("RGB", (64, 48)).tobytes(), size=(64, 48), format="RGB")
    f.transport_source = source
    return f


def remember(cache, source):
    cache._latest[source] = (frame(source), cache._clock())


def test_cache_expires_old_frames():
    clock = FakeClock()
    cache = VisionCache(clock=clock)
    remember(cache, "camera")
    assert cache.get("camera") is not None
    clock.now += FRESH_SECONDS + 1
    assert cache.get("camera") is None


async def test_injector_attaches_screen_and_strips_old_images():
    cache = VisionCache(clock=FakeClock())
    remember(cache, "screenVideo")
    ctx = LLMContext(
        messages=[
            {"role": "system", "content": "sys"},
            {"role": "user", "content": [{"type": "text", "text": "antes"}, {"type": "image_url"}]},
            {"role": "user", "content": "Viernes, lee el error"},
        ]
    )
    await VisionInjector(cache)._inject(ctx)
    msgs = ctx.get_messages()
    assert msgs[1]["content"] == "antes"
    assert msgs[2]["content"][1]["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_injector_falls_back_to_camera_when_no_screen():
    cache = VisionCache(clock=FakeClock())
    remember(cache, "camera")
    ctx = LLMContext(messages=[{"role": "user", "content": "¿Qué ves?"}])
    await VisionInjector(cache)._inject(ctx)
    assert "su camara" in ctx.get_messages()[0]["content"][0]["text"]


async def test_injector_leaves_non_visual_questions_alone():
    cache = VisionCache(clock=FakeClock())
    ctx = LLMContext(messages=[{"role": "user", "content": "¿Qué hora es?"}])
    await VisionInjector(cache)._inject(ctx)
    assert ctx.get_messages()[0]["content"] == "¿Qué hora es?"
