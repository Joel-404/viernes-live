"""Punto de entrada que usa el runner de Pipecat: crea el transporte WebRTC y la sesion."""

from pipecat.runner.types import RunnerArguments
from pipecat.runner.utils import create_transport
from pipecat.transports.base_transport import TransportParams, VideoInSourceParams

from viernes.config import load_settings
from viernes.pipeline import run_session


def transport_params() -> dict:
    return {
        "webrtc": lambda: TransportParams(
            audio_in_enabled=True,
            audio_out_enabled=True,
            # 1 fotograma por segundo de la pantalla compartida y de la camara
            video_in_enabled=True,
            video_in_sources={
                "screenVideo": VideoInSourceParams(framerate=1),
                "camera": VideoInSourceParams(framerate=1),
            },
        ),
    }


async def bot(runner_args: RunnerArguments) -> None:
    """Llamado por el runner de Pipecat por cada cliente que se conecta."""
    settings = load_settings()
    transport = await create_transport(runner_args, transport_params())
    await run_session(transport, settings)
