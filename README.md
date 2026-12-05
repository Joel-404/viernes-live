# Viernes Live

![CI](https://github.com/Joel-404/viernes-live/actions/workflows/ci.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Pipecat](https://img.shields.io/badge/pipecat-1.17-purple)

Viernes Live es un asistente de voz en tiempo real que corre **100% local**: no envía audio ni imágenes a ninguna API externa. Se activa con la palabra "Viernes" y responde en español con una personalidad sarcástica al estilo de JARVIS. Puedes interrumpirla mientras habla. Si compartes la pantalla o la cámara del navegador, también ve lo que tienes delante.

Corre en un portátil con una GPU de solo **4 GB de VRAM**, así que cada componente se eligió y se midió para que quepa y responda rápido.

> Documento técnico completo (estructura, comandos, decisiones, bugs resueltos y preguntas de entrevista): [docs/COMO-FUNCIONA.md](docs/COMO-FUNCIONA.md)

## Funcionalidades

- **Conversación por voz con barge-in:** si hablas mientras ella habla, se calla y te escucha.
- **Palabra de activación:** ignora todo hasta oír "Viernes". Luego queda despierta 20 s para seguir la charla sin repetirla.
- **Fin de turno inteligente:** Smart Turn v3 detecta por la entonación cuándo terminaste de hablar, en vez de esperar un silencio fijo.
- **Visión bajo demanda:** solo adjunta la pantalla o la cámara cuando la pregunta lo pide ("¿qué ves?", "lee el error", "¿cómo me veo?").
- **Personalidad configurable:** un archivo Markdown hace de prompt de sistema.

## Arquitectura

```mermaid
flowchart LR
    subgraph Chrome["Chrome (Windows)"]
        MIC[Micrófono + cancelación de eco]
        CAM[Pantalla / cámara]
        SPK[Parlantes]
    end
    subgraph WSL["Ubuntu WSL2 · Pipecat"]
        VC[VisionCache]
        VAD[Silero VAD]
        STT["Whisper<br/>(CPU, int8)"]
        TURN["Turnos<br/>wake word + Smart Turn"]
        VI[VisionInjector]
        LLM["Ollama qwen3.5<br/>(GPU)"]
        TTS["Piper<br/>(CPU)"]
    end
    MIC -- WebRTC --> VAD --> STT --> TURN --> VI --> LLM --> TTS -- WebRTC --> SPK
    CAM -- 1 fps --> VC -. último fotograma .-> VI
```

El sistema es un pipeline de *frames* de Pipecat. Cada etapa es un procesador independiente que recibe frames (audio, texto, imagen) y los pasa a la siguiente. El código está organizado por capas:

```
src/viernes/
├── __main__.py        # punto de entrada (python -m viernes)
├── app.py             # transporte WebRTC y arranque por cliente
├── pipeline.py        # ensamblado del pipeline y ciclo de vida de la sesión
├── config.py          # Settings inmutable leído de .env, con validación
├── turns.py           # VAD, palabra de activación y fin de turno
├── services/          # adaptadores de STT (Whisper), LLM (Ollama) y TTS (Piper)
├── vision/
│   ├── intent.py      # lógica pura: qué fuente mira y cómo arma el mensaje
│   ├── imaging.py     # fotograma -> JPEG base64
│   └── processors.py  # VisionCache y VisionInjector (procesadores de Pipecat)
└── prompts/
    └── personalidad.md
tests/                 # pytest: config, lógica de visión, imágenes y procesadores
tools/                 # benchmarks usados para elegir cada componente
scripts/               # instalación y arranque en WSL
```

Principios aplicados:

- **Configuración inyectada:** solo `config.py` lee variables de entorno. Los demás módulos reciben un `Settings` inmutable, así se prueban sin tocar el entorno.
- **Fábricas por servicio:** cambiar Whisper, Ollama o Piper por otro proveedor solo toca `services/`.
- **Lógica pura separada del framework:** las decisiones de visión (`intent.py`) no dependen de Pipecat y tienen tests unitarios directos.
- **Fallas aisladas:** si la visión falla, se registra y la conversación sigue. Si Ollama no responde, el precalentado reintenta.

## Decisiones técnicas y mediciones

Todo se midió en un i5-12500H con una RTX 3050 de 4 GB, usando los scripts de [`tools/`](tools/).

| Decisión | Por qué |
|---|---|
| **LLM `qwen3.5:2b` en GPU, thinking apagado** | ~22 tok/s y primer token en 0,13 s. El `4b` va a ~8 tok/s porque no cabe entero en 4 GB. El "thinking" era la mayor fuente de latencia. |
| **Whisper `small` en CPU (int8)** | Deja toda la VRAM al LLM. `base` tarda ~1 s pero entiende mal el micrófono real; `small` tarda ~2,5 s y es mucho más preciso. |
| **Piper en vez de Kokoro** | Piper sintetiza a ~0,05 s por segundo de audio; Kokoro tardaba ~0,55 s. |
| **Modelo precalentado** | Ollama descarga el modelo tras 5 min sin uso, y recargarlo tarda 15-20 s. Una tarea lo mantiene cargado. |
| **Audio por navegador (WebRTC)** | Chrome hace la cancelación de eco. Sin ella, Viernes se oía a sí misma y se interrumpía. |
| **Visión a 1 fps y solo cuando se pide** | Mandar imágenes en cada turno multiplica tokens y latencia. Además se borran las imágenes viejas del historial. |
| **El último fotograma vale mientras se comparta** | Chrome solo manda fotogramas de la pantalla cuando algo cambia. La v2 los vencía a los 15 s y por eso Viernes "no veía" una pantalla quieta. La v3 los borra solo cuando el navegador avisa que se dejó de compartir. |

## Instalación (Ubuntu / WSL2)

Requisitos: [Ollama](https://ollama.com) con el modelo descargado (`ollama pull qwen3.5:2b`).

```bash
git clone https://github.com/Joel-404/viernes-live.git
cd viernes-live
./scripts/instalar.sh          # crea .venv con uv e instala el paquete
./scripts/viernes-live.sh      # arranca Ollama si hace falta y luego a Viernes
```

Abre **http://localhost:7860** en Chrome, pulsa Connect y permite el micrófono. Di: *"Viernes, ¿qué ves en mi pantalla?"*

## Configuración

Se configura en `.env` (ver [`.env.example`](.env.example)):

| Variable | Por defecto | Para qué |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3.5:2b` | Modelo de Ollama |
| `WHISPER_MODEL` | `base` | `base` más rápido, `small` más preciso |
| `PIPER_VOICE` | `es_MX-claude-high` | Voz en español |
| `VOICE_SPEED` | `0.9` | Menor = habla más rápido |
| `WAKE_WORDS` | `viernes` | Palabras de activación, separadas por coma |
| `AWAKE_SECONDS` | `20` | Tiempo despierta tras la activación |
| `PERSONALITY_FILE` | (incluida) | Ruta a otra personalidad |

## Desarrollo

```bash
./scripts/instalar.sh --dev
pytest                 # tests
ruff check . && ruff format --check .
```

GitHub Actions ejecuta lint y tests en cada push.

## Problemas comunes

- **Chrome se queda en "connecting":** WebRTC no llega a WSL. Activa la red espejo con `C:\Users\<usuario>\.wslconfig`:
  ```
  [wsl2]
  networkingMode=mirrored
  ```
  Después ejecuta `wsl --shutdown`.
- **No reacciona a "Viernes":** revisa el log. Si Whisper transcribe otra cosa, agrégala a `WAKE_WORDS`.
- **Responde lento:** mira `nvidia-smi` mientras responde. Si la VRAM está llena, usa un modelo más pequeño.
- **No ve la pantalla:** busca `Vision` en `logs/viernes.log`. Debe aparecer `la pantalla activa` y `primer fotograma de la pantalla`. Para probar la visión sin navegador: `python tools/prueba_vision.py` con Viernes corriendo.

## Stack

Python 3.12 · [Pipecat](https://github.com/pipecat-ai/pipecat) · Ollama · faster-whisper · Piper · Silero VAD · Smart Turn v3 · WebRTC · pytest · Ruff · GitHub Actions

## Licencia

MIT. Ver [LICENSE](LICENSE).
