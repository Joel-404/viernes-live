# Viernes Live

Asistente de voz en tiempo real, 100% local, con palabra de activación ("Viernes"), personalidad sarcástica al estilo JARVIS y visión de la pantalla compartida y la cámara.

Corre en un portátil con una GPU de 4 GB: Pipecat + Whisper + Ollama (`qwen3.5`) + Piper, con el audio y el video entrando por WebRTC desde Chrome.

## Estado

El desarrollo está en la rama [`develop`](../../tree/develop). Cada versión tiene su etiqueta:

| Versión | Qué trae |
|---|---|
| [`v0.1.0`](../../tree/v0.1.0) | Primera versión: voz en tiempo real con interrupciones, palabra de activación, personalidad y visión básica, todo en un solo script. |
| [`v0.2.0`](../../tree/v0.2.0) | Reestructuración por módulos (configuración, servicios, turnos, visión), tests con pytest, Ruff y GitHub Actions. |
| [`v0.3.0`](../../tree/v0.3.0) | Corrige la visión de la pantalla compartida y agrega una prueba de punta a punta por WebRTC. |

`main` está protegida: solo recibe cambios por Pull Request desde `develop`, con los tests de CI en verde.

## Autor

Joel Mina Orejuela ([@Joel-404](https://github.com/Joel-404)). Licencia MIT.
