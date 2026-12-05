import pytest

from viernes.config import ConfigError, Settings


def test_defaults_without_env():
    s = Settings.from_env({})
    assert s.ollama_model == "qwen3.5:2b"
    assert s.wake_words == ("viernes",)
    assert s.awake_seconds == 20.0
    assert "Viernes" in s.system_prompt  # personalidad empaquetada


def test_reads_values_from_env():
    s = Settings.from_env(
        {
            "OLLAMA_MODEL": "qwen3.5:4b",
            "WHISPER_MODEL": "small",
            "VOICE_SPEED": "0.8",
            "WAKE_WORDS": "viernes, vienes ,bien es,",
            "AWAKE_SECONDS": "30",
        }
    )
    assert s.ollama_model == "qwen3.5:4b"
    assert s.whisper_model == "small"
    assert s.voice_speed == 0.8
    assert s.wake_words == ("viernes", "vienes", "bien es")
    assert s.awake_seconds == 30.0


@pytest.mark.parametrize(
    "url", ["http://localhost:11434/v1", "http://localhost:11434/v1/", "http://localhost:11434"]
)
def test_native_url_strips_openai_suffix(url):
    assert Settings(ollama_url=url, system_prompt="").ollama_native_url == "http://localhost:11434"


@pytest.mark.parametrize(
    "env",
    [
        {"VOICE_SPEED": "rapido"},
        {"VOICE_SPEED": "0"},
        {"AWAKE_SECONDS": "-1"},
        {"WAKE_WORDS": " , "},
    ],
)
def test_invalid_values_raise(env):
    with pytest.raises(ConfigError):
        Settings.from_env(env)


def test_custom_personality_file(tmp_path):
    f = tmp_path / "p.md"
    f.write_text("Eres una tostadora.", encoding="utf-8")
    assert Settings.from_env({"PERSONALITY_FILE": str(f)}).system_prompt == "Eres una tostadora."


def test_settings_are_immutable():
    s = Settings.from_env({})
    with pytest.raises(AttributeError):
        s.ollama_model = "otro"  # type: ignore[misc]
