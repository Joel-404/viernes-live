# Viernes Live: cómo funciona

Documento técnico del proyecto. Explica la estructura, los comandos, por qué se tomó cada decisión, qué alternativas se descartaron, los bugs que aparecieron y cómo se resolvieron. Al final hay preguntas tipo entrevista con sus respuestas.

---

## 1. Qué es

Viernes Live es un asistente de voz en tiempo real que corre completo en un portátil (i5-12500H, RTX 3050 de 4 GB, 24 GB de RAM):

- Escucha por el micrófono del navegador y solo responde cuando oye "Viernes".
- Piensa con un LLM local (Ollama, `qwen3.5`) y responde con voz sintetizada local (Piper).
- Se le puede interrumpir mientras habla.
- Si se comparte la pantalla o la cámara, puede responder preguntas sobre lo que ve.

Nada sale del equipo: no hay APIs de pago ni servicios en la nube.

El proyecto empezó sobre **OpenJarvis**, un asistente local que funciona por turnos (hablas, esperas, responde). Era lento y no se podía interrumpir, así que Viernes Live se rehízo como proyecto aparte sobre **Pipecat**, un framework de pipelines de voz en streaming.

---

## 2. Estructura del proyecto

```
viernes-live/
├── src/viernes/
│   ├── __main__.py          # Entrada: python -m viernes / comando `viernes`
│   ├── app.py               # Crea el transporte WebRTC por cada cliente que se conecta
│   ├── pipeline.py          # Arma el pipeline y maneja la sesión (saludo, desconexión)
│   ├── config.py            # Settings inmutable leído de .env, con validación
│   ├── turns.py             # VAD, palabra de activación y detección de fin de turno
│   ├── services/
│   │   ├── speech.py        # Fábricas de Whisper (STT) y Piper (TTS)
│   │   └── llm.py           # Fábrica de Ollama + tarea que mantiene el modelo cargado
│   ├── vision/
│   │   ├── intent.py        # Lógica pura: ¿la frase pide pantalla, cámara o nada?
│   │   ├── imaging.py       # Fotograma crudo -> JPEG base64 reducido a 1024 px
│   │   └── processors.py    # VisionCache y VisionInjector (procesadores de Pipecat)
│   └── prompts/
│       └── personalidad.md  # Prompt de sistema: tono sarcástico tipo JARVIS
├── tests/                   # pytest (30 tests)
├── tools/                   # Benchmarks usados para elegir cada componente
├── scripts/                 # instalar.sh, viernes-live.sh, reiniciar.sh
├── docs/                    # Este documento
├── .github/workflows/ci.yml # Lint + tests en cada push
├── pyproject.toml           # Dependencias, entry point, config de pytest y ruff
└── .env.example             # Plantilla de configuración
```

### Responsabilidad de cada capa

| Capa | Módulos | Depende de |
|---|---|---|
| Entrada / arranque | `__main__`, `app` | Pipecat runner, `pipeline`, `config` |
| Orquestación | `pipeline` | `services`, `turns`, `vision.processors` |
| Adaptadores externos | `services/*`, `turns` | Pipecat, Ollama, Whisper, Piper |
| Dominio puro | `vision/intent`, `config` | Solo la librería estándar |

La regla es que las dependencias apuntan hacia adentro. La lógica pura no sabe nada de Pipecat, así que se prueba sin cargar modelos.

---

## 3. Recorrido de una frase

Ejemplo: MJ dice *"Viernes, ¿qué ves en mi pantalla?"*.

1. **Chrome captura el audio** y le aplica cancelación de eco, para que no se cuele lo que sale por los parlantes. Lo envía por **WebRTC** al servidor que corre en WSL2 (puerto 7860).
2. **`VisionCache`** recibe también hasta 1 fotograma por segundo de la pantalla compartida y de la cámara. Guarda el último de cada fuente y no deja pasar el video al resto del pipeline. Ese fotograma vale mientras la fuente siga activa, aunque sea de hace minutos: Chrome solo manda fotogramas nuevos cuando la pantalla cambia. Se borra cuando el navegador avisa (mensaje `trackStatus`) que se dejó de compartir.
3. **Silero VAD** detecta que hay voz humana. Para eso exige confianza de 0,7 y 0,2 s de voz seguida.
4. **Whisper** (en CPU, int8) transcribe el audio. Las opciones `hotwords="Viernes"` y `no_speech_prob=0.6` reducen errores.
5. **`WakePhraseUserTurnStartStrategy`** revisa si el texto contiene una palabra de activación (`viernes`, `vienes`, `bien es`). Si no la contiene, lo ignora. Si la contiene, Viernes queda "despierta" 20 s, y ese contador se reinicia con cada intercambio.
6. **Smart Turn v3** analiza la entonación para decidir si MJ terminó la frase o solo hizo una pausa. Si duda, espera como máximo 1 s.
7. **El agregador de usuario** añade el mensaje al contexto de la conversación.
8. **`VisionInjector`** ve que la frase dice "pantalla". Quita las imágenes viejas del historial, toma el último fotograma de la pantalla, lo convierte a JPEG (máximo 1280 px para la pantalla, para que el texto sea legible; 768 px para la cámara) y lo adjunta al mensaje.
9. **Ollama (`qwen3.5`, en GPU)** genera la respuesta en streaming, con el *thinking* apagado y un máximo de 150 tokens.
10. **Piper** convierte cada frase a audio apenas llega, sin esperar a que el LLM termine.
11. **WebRTC** devuelve el audio a Chrome y suena por los parlantes.
12. **El agregador del asistente** guarda la respuesta en el contexto para el siguiente turno.

Si MJ habla mientras Viernes responde, el pipeline emite una interrupción: se corta el audio en curso y se procesa lo nuevo.

**Tiempos medidos** desde que MJ deja de hablar:

| Etapa | Tiempo aprox. |
|---|---|
| Whisper `base` / `small` | 0,85 s / 2,3 s |
| Primer token del LLM (`qwen3.5:2b`) | 0,13 s |
| Primer audio de Piper | 0,4 s |
| **Total hasta que empieza a hablar** | **~2 s** (antes de optimizar: ~8 s) |

---

## 4. Comandos

### Instalación y uso (Ubuntu en WSL2)

```bash
ollama pull qwen3.5:2b                # modelo del LLM
./scripts/instalar.sh                 # crea .venv con uv e instala el paquete
./scripts/instalar.sh --dev           # además instala pytest y ruff
./scripts/viernes-live.sh             # arranca Ollama si hace falta y luego a Viernes
./scripts/reiniciar.sh                # reinicia en segundo plano, log en logs/viernes.log
python -m viernes --port 7860         # arranque manual (acepta las opciones del runner de Pipecat)
```

Luego hay que abrir `http://localhost:7860` en Chrome y pulsar Connect.

### Desarrollo

```bash
pytest -q                             # tests
ruff check . && ruff format --check . # lint y formato
ruff format .                         # formatear
```

### Diagnóstico

```bash
nvidia-smi                            # cuánta VRAM está libre
ollama ps                             # qué modelo está cargado y qué parte va en GPU/CPU
curl http://localhost:11434/api/tags  # ¿Ollama responde?
python tools/smoke_test.py "Viernes, ¿cómo estás?"   # crea los servicios y mide el LLM
python tools/bench_llm.py qwen3.5:2b  # primer token y tokens/s
python tools/bench_stt.py cpu         # latencia y calidad de Whisper
grep -E "Activada|Vision|Error" logs/viernes.log     # qué pasó en la última sesión
```

---

## 5. Por qué se hizo así, y qué otras opciones había

### 5.1 Pipecat en vez de seguir con OpenJarvis

- **Elegido:** Pipecat, un pipeline de *frames* en streaming.
- **Alternativas:** extender OpenJarvis; escribir el bucle a mano con `sounddevice` + Whisper + Ollama; usar LiveKit Agents.
- **Por qué:** OpenJarvis funciona por turnos (grabar, transcribir, pensar, hablar). Para interrumpir y responder al instante, cada etapa tiene que procesar mientras la anterior sigue produciendo. Pipecat ya resuelve el streaming, las interrupciones, el VAD y WebRTC. Hacerlo a mano sería reimplementar todo eso. LiveKit habría servido, pero exige levantar su servidor aparte.

### 5.2 Audio por el navegador (WebRTC) y no por la terminal

- **Elegido:** Chrome como cliente, conectado por WebRTC a WSL2.
- **Alternativa:** capturar el micrófono directo en Python.
- **Por qué:** dentro de WSL, PortAudio se colgaba, y sin cancelación de eco Viernes se oía a sí misma y se interrumpía sola. Chrome trae cancelación de eco integrada. Además, el mismo canal sirve para la cámara y la pantalla.

### 5.3 Palabra de activación + ventana despierta

- **Elegido:** solo responde tras "Viernes" y luego queda 20 s en conversación libre.
- **Alternativas:** micrófono siempre abierto; botón *push-to-talk*; detector de *wake word* dedicado (openWakeWord, Porcupine).
- **Por qué:** con el micrófono siempre abierto respondería cuando MJ habla con otra persona. El botón le quita naturalidad. Un detector dedicado sería más eficiente, pero habría que entrenar un modelo para "Viernes". Reutilizar la transcripción de Whisper no cuesta nada extra, y las variantes mal transcritas se agregan en `WAKE_WORDS`.

### 5.4 Smart Turn v3 para el fin de turno

- **Elegido:** un modelo que decide por la entonación si la frase terminó.
- **Alternativa:** silencio fijo, por ejemplo 0,8 s.
- **Por qué:** con un silencio corto la corta a mitad de frase cuando MJ hace una pausa para pensar. Con uno largo, cada respuesta se siente lenta. Smart Turn responde rápido cuando la frase suena terminada y espera cuando suena incompleta.

### 5.5 `qwen3.5:2b` en GPU, *thinking* apagado

- **Elegido:** el modelo de 2B, con `reasoning_effort: "none"` y 150 tokens como máximo.
- **Alternativas:** `qwen3.5:4b`; una API en la nube (se evaluó Gemini, que tiene capa gratuita).
- **Por qué:** de los 4 GB de VRAM, Windows y las apps abiertas ya usaban casi la mitad. El 4B no cabía entero, parte corría en CPU y daba ~8 tok/s; el 2B da ~22 tok/s. El *thinking* añadía segundos antes de la primera palabra. La nube habría sido más rápida, pero rompía el objetivo de que todo fuera local. El 4B sigue disponible cambiando `OLLAMA_MODEL` en `.env`.

### 5.6 Whisper y Piper en CPU

- **Elegido:** STT y TTS en CPU, con la GPU solo para el LLM.
- **Alternativa:** Whisper en CUDA.
- **Por qué:** cada MB de VRAM que no usa el LLM obliga a pasar capas del modelo a la CPU, que es mucho más lento. Whisper int8 en CPU es suficientemente rápido para frases cortas.

### 5.7 Whisper `small` en vez de `base`

- **Elegido:** `small` (~2,3 s).
- **Alternativas:** `base` (~0,85 s); `medium` (más preciso y mucho más lento).
- **Por qué:** en el benchmark con audio sintético, `base` acertaba. Con el micrófono real del portátil entendía mal. Se aceptó 1,5 s más de latencia a cambio de que entienda bien.

### 5.8 Piper en vez de Kokoro

- **Elegido:** Piper `es_MX-claude-high`.
- **Alternativas:** Kokoro (`ef_dora`), que fue la primera; voces de pago como ElevenLabs.
- **Por qué:** medido en el equipo, Kokoro tardaba 3,6 s en empezar a hablar y Piper 0,4 s (RTF ~0,55 frente a ~0,05). Kokoro suena algo más natural, pero en una conversación la latencia pesa más. Las voces de pago se descartaron por costo y porque exigen nube.

### 5.9 Visión bajo demanda a 1 fps

- **Elegido:** guardar el último fotograma y adjuntarlo solo cuando la frase lo pide.
- **Alternativas:** describir el video en continuo; adjuntar una imagen en cada turno.
- **Por qué:** un modelo pequeño no puede analizar video continuo en 4 GB, y cada imagen multiplica los tokens del prompt. Las imágenes viejas se quitan del historial para que el contexto no crezca con fotos que ya no importan.
- **Limitación:** la intención se detecta con palabras clave, así que "esto" o "aquí" pueden dar falsos positivos. Una mejora sería un clasificador o dejar que el LLM pida la imagen con *tool calling*.

### 5.10 Arquitectura del código

- **`Settings` inmutable e inyectado**, en vez de constantes globales leídas al importar. Así se prueba con cualquier configuración, y un error en `.env` se detecta al arrancar con un mensaje claro.
- **Fábricas por servicio**, en vez de instanciar todo en un solo archivo. Cambiar Piper por otro TTS toca un solo archivo.
- **Lógica de visión separada de Pipecat**, en vez de dejarla dentro del procesador. Así tiene tests unitarios rápidos y no depende de la versión del framework.
- **Versión fija `pipecat-ai==1.17.0`**, en vez de `>=`. Pipecat cambia su API seguido, y el código usa clases concretas como `WakePhraseUserTurnStartStrategy`.

---

## 6. Errores y bugs encontrados

### 6.1 OpenJarvis caía a la nube de NVIDIA (404)

- **Síntoma:** respuestas fallidas con un 404 de `integrate.api.nvidia.com`.
- **Causa:** Ollama no estaba corriendo. OpenJarvis pasaba solo a su motor `nim` (en la nube) y le mandaba un nombre de modelo en formato Ollama (`qwen3.5:4b`) que NVIDIA no reconoce.
- **Solución:** levantar Ollama antes de arrancar. Viernes Live lo hace en `viernes-live.sh`, que comprueba `/api/tags` y lanza `ollama serve` si no responde.
- **Lección:** un *fallback* silencioso esconde el error real. Hay que leer la primera línea del log.

### 6.2 Chrome se quedaba en "connecting"

- **Síntoma:** la página no terminaba de conectar.
- **Causa:** en la primera conexión, Pipecat descargaba el modelo de Kokoro (~330 MB) y no respondía hasta terminar. En algunos casos la descarga se cortaba y quedaba un archivo incompleto.
- **Solución:** descargar los modelos durante la instalación y no en la primera conexión. Si la descarga se corrompe, se borra el caché y se baja a mano. Como respaldo para problemas de red reales, se documentó el modo `networkingMode=mirrored` de WSL.
- **Lección:** las descargas grandes no deben quedar en el camino crítico de la primera petición.

### 6.3 Viernes se interrumpía sola y nunca respondía

- **Síntoma:** en los eventos se repetía `userStartedSpeaking → botInterrupted → userStoppedSpeaking`. En la transcripción aparecía "No, no, no, no".
- **Causa:** el VAD tomaba como voz el ruido de fondo y el eco de los parlantes. Whisper, cuando recibe ruido, inventa texto como "no, no, no".
- **Solución:** `no_speech_prob=0.6` en Whisper para descartar segmentos sin voz, y ajustar el VAD. Se confirmó que el LLM funcionaba escribiendo el mensaje en la caja de texto de la página: con texto respondía en 2,3 s.
- **Lección:** aislar cada etapa. Probar el LLM sin voz demostró que el problema estaba en la entrada de audio.

### 6.4 El VAD demasiado estricto se comía el "Viernes"

- **Síntoma:** tras endurecer el VAD (confianza 0,8, 0,4 s de voz, volumen 0,75), a veces no reaccionaba al nombre.
- **Causa:** "Viernes" dicho rápido dura menos de 0,4 s de voz fuerte, así que el inicio de la frase se perdía.
- **Solución:** volver a una sensibilidad media (0,7 / 0,2 s / 0,6) y dejar el filtrado de ruido a Whisper (`no_speech_prob`) y al navegador (cancelación de eco).
- **Lección:** cada filtro tiene un costo. Conviene repartir el filtrado entre varias etapas en vez de cargarlo todo en una.

### 6.5 Respuestas de ~8 s

- **Síntoma:** demasiada espera entre la pregunta y la respuesta.
- **Causa:** se midió cada pieza con `tools/benchmark.py`. Kokoro tardaba 3,6 s, el 4B iba a 8 tok/s porque no cabía en la VRAM, y el *thinking* sumaba tiempo.
- **Solución:** pasar a Piper, a `qwen3.5:2b` y apagar el *thinking*. El total bajó a ~2 s.
- **Lección:** medir antes de optimizar. La intuición apuntaba al LLM, pero la voz era la pieza más lenta.

### 6.6 La primera respuesta tras un rato tardaba 15-20 s

- **Síntoma:** después de unos minutos sin usarla, la siguiente respuesta era muy lenta.
- **Causa:** Ollama descarga el modelo de la memoria tras 5 minutos sin uso, y recargarlo en la GPU tarda.
- **Solución:** `keep_model_warm()`, una tarea asíncrona que cada 4 minutos pide `keep_alive: 10m` mientras hay un cliente conectado.

### 6.7 El entorno virtual dejó de funcionar al mover la carpeta

- **Síntoma:** después de mover el proyecto de `/mnt/c/.../Downloads` a `~/viernes-live`, faltaban librerías.
- **Causa:** un `venv` guarda rutas absolutas. Al moverlo queda roto y el script termina usando el Python del sistema.
- **Solución:** borrar `.venv` y reinstalar. Además, el proyecto se dejó en el disco de Linux, porque `/mnt/c` es mucho más lento desde WSL.
- **Lección:** un `venv` no se mueve; se recrea. Por eso `.venv` está en `.gitignore`.

### 6.8 Whisper no reconocía "Viernes"

- **Síntoma:** decía "Viernes" y no se activaba.
- **Causa:** Whisper lo transcribía como "vienes" o "bien es".
- **Solución:** `hotwords="Viernes"` para sesgar la transcripción, y las variantes agregadas en `WAKE_WORDS`.

### 6.9 La documentación decía Kokoro y el código usaba Piper

- **Síntoma:** el README describía variables (`KOKORO_VOICE`) que el código ya no leía.
- **Causa:** se cambió el TTS y no se actualizó la documentación.
- **Solución:** en la reestructuración, el README y `.env.example` se reescribieron a partir del código.
- **Lección:** la documentación que no se prueba se desactualiza. Por eso `config.py` es la única fuente de verdad de la configuración y tiene tests.

### 6.10 Pipecat no encontraba la función `bot` al empaquetar

- **Síntoma potencial:** al pasar de `python bot.py` a un paquete con el comando `viernes`, el runner falla con *"Could not find 'bot' function"*.
- **Causa:** según el código del runner (`pipecat/runner/run.py`, `_get_bot_module`), busca `bot` en el módulo `__main__`. Con un *console script*, ese `__main__` es el script que genera pip.
- **Solución:** `run()` expone `bot` en `sys.modules["__main__"]` antes de llamar a `main()`. Se verificó que el runner resuelve `viernes.app.bot` tanto con `python -m viernes` como con el comando.
- **Lección:** al empaquetar código que usa un framework con descubrimiento automático, hay que leer cómo descubre las cosas.

### 6.11 Viernes decía que no veía la pantalla compartida (corregido en v3)

- **Síntoma:** MJ compartía la pantalla, preguntaba "¿qué ves?" y Viernes respondía que pulsara el botón de compartir pantalla.
- **Causa:** `VisionCache` daba por vencido cualquier fotograma de más de 15 s. Pero Chrome solo envía fotogramas de la pantalla compartida cuando algo cambia en ella: con un editor o un documento quieto pueden pasar minutos sin uno nuevo. Al preguntar, el único fotograma disponible "estaba vencido" y Viernes actuaba como si no hubiera pantalla. El transporte de Pipecat funcionaba bien; el error era de esta lógica.
- **Cómo se confirmó:** `tools/prueba_vision.py` se conecta como Chrome, comparte una pantalla que manda 3 fotogramas y luego se queda quieta, espera 25 s y pregunta por texto. Contra la v2, Viernes pide compartir la pantalla. Contra la v3, describe el contenido real (el total de ventas de una hoja de Excel de prueba, que no aparece en ningún ejemplo del prompt).
- **Solución:** el fotograma vale mientras la fuente esté activa, sin límite de tiempo. `VisionCache` escucha el evento `track-status` de la conexión WebRTC (receptor 1 = cámara, 2 = pantalla) y borra la imagen cuando se deja de compartir. Si la pantalla está compartida pero todavía no llegó ningún fotograma, Viernes pide mover el mouse en vez de pedir que se comparta.
- **Extra:** la detección de intención ahora busca palabras completas (antes "ves" se activaba con "jueves" y "esto" con "presupuesto"), y la pantalla se envía a 1280 px para leer texto pequeño.
- **Lección:** una regla de "vencimiento" supone que la fuente produce datos a ritmo constante. Antes de ponerla, hay que comprobar cómo emite datos la fuente real.

### Problema abierto

- En el log aparece a veces `TTS context ... completed with no audio` en PiperTTSService. No es fatal: la frase siguiente se sintetiza bien. Todavía no se ha investigado la causa.

---

## 7. Limitaciones y siguientes pasos

- **Detección visual por palabras clave:** se podría reemplazar por *tool calling*, con un `ver_pantalla()` que el LLM llame cuando lo necesite.
- **Sin memoria entre sesiones:** el contexto se pierde al desconectar. Una mejora es guardar un resumen por sesión.
- **Sin herramientas:** no puede abrir programas ni buscar en la web, cosa que OpenJarvis sí hacía.
- **Dependiente de Chrome:** es el que da la cancelación de eco. Un cliente de escritorio necesitaría AEC propio.
- **Tests de integración:** los tests cubren configuración y visión, y `tools/prueba_vision.py` prueba la visión de punta a punta por WebRTC. Falta una prueba del pipeline completo con audio grabado.

---

## 8. Preguntas tipo entrevista

**1. Explica la arquitectura en 30 segundos.**
Es un pipeline en streaming: Chrome manda audio y video por WebRTC; un VAD detecta voz; Whisper transcribe; una estrategia de turnos exige la palabra "Viernes"; Smart Turn decide cuándo terminé; un inyector añade la imagen si pregunto algo visual; Ollama genera la respuesta y Piper la convierte en voz mientras se genera. Todo es local y cabe en 4 GB de VRAM.

**2. ¿Por qué streaming y no petición-respuesta?**
Porque la latencia percibida es la suma de las etapas si van en serie. En streaming, Piper empieza a hablar con la primera frase del LLM mientras el resto se sigue generando, y una interrupción puede cortar cualquier etapa en curso.

**3. ¿Cómo decidiste qué optimizar?**
Midiendo cada pieza por separado con scripts de benchmark en el mismo equipo. Creía que el cuello de botella era el LLM, pero la voz (Kokoro) tardaba 3,6 s en empezar. Cambiarla dio la mayor mejora.

**4. ¿Qué es un VAD y qué problema te dio?**
Un detector de actividad de voz: clasifica cada fragmento de audio como voz o no voz. Con valores laxos tomaba el ruido como voz y la interrumpía sola. Con valores estrictos se comía la palabra de activación. Lo resolví con sensibilidad media y filtrando también en Whisper y en el navegador.

**5. ¿Cómo manejas las limitaciones de hardware?**
Repartí los recursos: la GPU solo para el LLM, y STT y TTS en CPU con int8. Elegí el modelo que cabe entero en la VRAM libre y lo mantengo cargado para evitar la recarga. Todo es configurable en `.env` para otro hardware.

**6. ¿Por qué no usaste una API como OpenAI o Gemini?**
El requisito era que nada saliera del equipo: privacidad, costo cero y funcionar sin internet. Lo evalué; la nube habría sido más rápida y más inteligente. Gracias a que el LLM está detrás de una fábrica, cambiarlo es tocar un solo archivo.

**7. ¿Qué principios de diseño aplicaste en la reestructuración?**
Separación por capas, inyección de configuración (un `Settings` inmutable en vez de variables globales), fábricas para los servicios externos y lógica de dominio pura separada del framework. Eso permitió escribir tests unitarios sin cargar modelos.

**8. ¿Qué testeaste y qué no?**
Testeé la configuración (valores por defecto, validación, inmutabilidad), la lógica de visión (detección de intención, limpieza del historial, armado del mensaje), la conversión de imágenes y los procesadores de visión con un reloj falso. No hay test de extremo a extremo con audio; sería el siguiente paso.

**9. ¿Por qué inyectas un reloj en `VisionCache`?**
Porque registra cuándo llegó cada fotograma. Con un reloj falso adelanto el tiempo a mano, por ejemplo 10 minutos, y compruebo en un test instantáneo que una pantalla quieta sigue siendo válida. Ese test es justamente el que habría atrapado el bug de la v2 (sección 6.11).

**10. ¿Cómo evitas que el contexto del LLM crezca sin control con imágenes?**
Antes de cada llamada, `strip_old_images` convierte los mensajes multimodales anteriores a solo texto. Únicamente el mensaje actual lleva imagen.

**11. ¿Qué harías distinto si empezaras de nuevo?**
Fijaría desde el principio el presupuesto de latencia por etapa y armaría el benchmark antes de elegir componentes. Habría evitado empezar con Kokoro y Whisper `small` sin medir. También separaría la configuración desde el día uno.

**12. ¿Qué es WebRTC y por qué lo necesitas aquí?**
Es un protocolo para transmitir audio y video en tiempo real con baja latencia, sobre UDP. El navegador lo trae integrado, con cancelación de eco, control de ganancia y captura de pantalla, así que me ahorró escribir un cliente.

**13. ¿Cómo depuraste un problema que no podías reproducir fácilmente?**
Primero aislé las etapas: escribir texto en la página saltaba el audio y demostraba si el LLM respondía. Después revisé los eventos del pipeline en el log, donde se veía el patrón de interrupciones, y las transcripciones, donde aparecía el "no, no, no" típico de Whisper con ruido.

**14. ¿Cuál es el mayor riesgo técnico del proyecto?**
Depender de una versión concreta de Pipecat, que cambia su API seguido. Lo mitigo fijando la versión, aislando su uso en pocos módulos y con CI para detectar roturas al actualizar.
