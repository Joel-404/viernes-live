# Herramientas de diagnostico

Scripts sueltos que sirvieron para medir el hardware y elegir cada componente. No forman parte del paquete.

| Script | Que mide |
|---|---|
| `smoke_test.py` | Crea Whisper y Piper con la configuracion actual y mide una respuesta del LLM. |
| `bench_llm.py <modelo> [num_ctx]` | Primer token y tokens/s de un modelo de Ollama, y su reparto GPU/CPU. |
| `bench_stt.py [cpu\|cuda]` | Latencia y calidad de Whisper `base`/`small`/`medium`. |
| `benchmark.py` | Comparativa inicial Kokoro vs Piper, Whisper y LLM. Requiere `pip install kokoro-onnx`. |
| `prueba_vision.py` | Prueba de punta a punta de la vision: se conecta como Chrome, comparte una pantalla quieta, espera 25 s y pregunta que ve. Requiere Viernes corriendo. |
| `correr_prueba_vision.sh` | Reinicia Viernes, corre `prueba_vision.py` y muestra las lineas `Vision` del log. |

Se ejecutan desde la raiz del proyecto con el entorno activo: `python tools/bench_llm.py qwen3.5:2b`.
