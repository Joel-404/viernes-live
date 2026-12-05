"""Pruebas de los procesadores de vision. Requieren Pipecat instalado."""

import pytest

pytest.importorskip("pipecat")

from PIL import Image  # noqa: E402
from pipecat.frames.frames import InputImageRawFrame  # noqa: E402
from pipecat.processors.aggregators.llm_context import LLMContext  # noqa: E402

from viernes.vision.processors import VisionCache, VisionInjector  # noqa: E402


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def frame(source):
    f = InputImageRawFrame(image=Image.new("RGB", (64, 48)).tobytes(), size=(64, 48), format="RGB")
    f.transport_source = source
    return f


def test_static_screen_frame_stays_valid():
    # Chrome no manda fotogramas si la pantalla no cambia: el ultimo sigue valiendo
    clock = FakeClock()
    cache = VisionCache(clock=clock)
    cache.remember(frame("screenVideo"))
    clock.now += 600
    assert cache.get("screenVideo") is not None
    assert cache.age("screenVideo") == 600


async def test_stop_sharing_forgets_the_screen():
    cache = VisionCache(clock=FakeClock())
    await cache.on_track_status(None, 2, True)
    cache.remember(frame("screenVideo"))
    await cache.on_track_status(None, 2, False)
    assert cache.get("screenVideo") is None
    assert cache.is_active("screenVideo") is False


async def test_track_status_maps_receiver_index_to_source():
    cache = VisionCache(clock=FakeClock())
    await cache.on_track_status(None, 1, True)
    await cache.on_track_status(None, 0, False)  # microfono: se ignora
    assert cache.is_active("camera") is True
    assert cache.is_active("screenVideo") is None


async def test_injector_attaches_screen_and_strips_old_images():
    cache = VisionCache(clock=FakeClock())
    cache.remember(frame("screenVideo"))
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
    cache.remember(frame("camera"))
    ctx = LLMContext(messages=[{"role": "user", "content": "¿Qué ves?"}])
    await VisionInjector(cache)._inject(ctx)
    assert "su camara" in ctx.get_messages()[0]["content"][0]["text"]


async def test_injector_explains_shared_screen_without_frames():
    cache = VisionCache(clock=FakeClock())
    await cache.on_track_status(None, 2, True)
    ctx = LLMContext(messages=[{"role": "user", "content": "¿Qué hay en mi pantalla?"}])
    await VisionInjector(cache)._inject(ctx)
    assert "esta compartida pero aun no llega" in ctx.get_messages()[0]["content"]


async def test_injector_leaves_non_visual_questions_alone():
    cache = VisionCache(clock=FakeClock())
    ctx = LLMContext(messages=[{"role": "user", "content": "¿Qué hora es?"}])
    await VisionInjector(cache)._inject(ctx)
    assert ctx.get_messages()[0]["content"] == "¿Qué hora es?"
