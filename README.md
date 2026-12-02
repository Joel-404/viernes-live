# Viernes Live

Asistente de voz en tiempo real, 100% local, con palabra de activación "Viernes" y personalidad sarcástica.
Proyecto aparte de OpenJarvis; solo comparte Ollama.

## Cómo funciona

```
Chrome (Windows): micrófono + cancelación de eco
        │ WebRTC
        ▼
WSL2: Silero VAD -> Whisper (CPU) -> "Viernes" -> Ollama qwen3.5 (GPU) -> Kokoro (CPU) -> voz
```

- **Palabra de activación:** solo responde después de oír "Viernes". Luego queda despierta `AWAKE_SECONDS` (20 s por defecto) para seguir la conversación sin repetirla. El contador se reinicia con cada intercambio.
- **Respuesta rápida:** Smart Turn detecta cuándo terminaste de hablar por la entonación, no por un silencio fijo. El "thinking" de qwen está desactivado.
- **Interrupciones:** si hablas mientras ella habla (y está despierta), se calla y te escucha.
- **VRAM (4 GB):** la GPU queda solo para el LLM. Whisper y Kokoro corren en CPU.

## Instalación (una vez, en Ubuntu WSL)

```bash
cd ~/viernes-live
chmod +x instalar.sh viernes-live.sh
./instalar.sh
```

La primera ejecución descarga Whisper `small` (~500 MB) y Kokoro (~350 MB).

## Uso

```bash
./viernes-live.sh
```

Abre **http://localhost:7860** en Chrome en Windows, pulsa Connect y permite el micrófono.
Di: "Viernes, ¿qué hora crees que es?"

Usa Chrome y no el terminal: el navegador hace la cancelación de eco. Sin ella, Viernes se oiría a sí misma y se interrumpiría.

## Ajustes (`.env`)

| Variable | Para qué |
|---|---|
| `OLLAMA_MODEL` | `qwen3.5:2b` si la respuesta tarda |
| `WHISPER_MODEL` | `base` más rápido, `medium` más preciso |
| `KOKORO_VOICE` | `ef_dora`, `em_alex`, `em_santa` |
| `AWAKE_SECONDS` | cuánto se queda despierta tras "Viernes" |

La personalidad está en `personalidad.md`. Edítala libremente.

## Problemas comunes

- **Chrome no conecta (se queda en "connecting"):** WebRTC no logra llegar a WSL. Activa el modo de red espejo:
  crea `C:\Users\<tu usuario>\.wslconfig` con
  ```
  [wsl2]
  networkingMode=mirrored
  ```
  y ejecuta `wsl --shutdown` en PowerShell.
- **No reacciona a "Viernes":** revisa la consola. Si Whisper transcribe otra cosa ("viene", "bien es"), agrégala en `WAKE_WORDS=viernes,bien es`.
- **Responde lento:** mira `nvidia-smi` mientras piensa. Si la VRAM está llena, usa `qwen3.5:2b`.
