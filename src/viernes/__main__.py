"""Ejecutar con `python -m viernes` o con el comando `viernes`.

Abre http://localhost:7860 en Chrome y pulsa Connect.
"""

import sys

from viernes.app import bot


def run() -> None:
    from pipecat.runner.run import main

    # El runner de Pipecat busca una funcion `bot` en el modulo __main__.
    # Con `python -m viernes` ya esta aqui; con el comando `viernes` el __main__
    # es el script generado por pip, asi que se la exponemos explicitamente.
    sys.modules["__main__"].bot = bot  # type: ignore[attr-defined]
    main()


if __name__ == "__main__":
    run()
