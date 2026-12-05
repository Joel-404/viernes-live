import pytest

from viernes.vision.intent import (
    CAMERA,
    SCREEN,
    build_user_content,
    normalize,
    pick_source,
    strip_old_images,
    text_of,
)


def test_normalize_removes_accents_and_case():
    assert normalize("¿Qué ves en la CÁMARA?") == "¿que ves en la camara?"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Viernes, ¿cómo me veo hoy?", CAMERA),
        ("¿Qué tengo en la mano?", CAMERA),
        ("Viernes, lee el error de la pantalla", SCREEN),
        ("¿Qué ves?", SCREEN),
        ("Viernes, ¿qué hora es?", None),
        ("Recomiéndame una película", None),
        ("Viernes, ¿qué tengo abierto?", SCREEN),
        ("Nos vemos el jueves", None),  # 'ves' dentro de 'jueves' no cuenta
        ("Revisa el presupuesto", SCREEN),  # por 'revisa', no por 'esto' en 'presupuesto'
        ("Hablame del presupuesto", None),
    ],
)
def test_pick_source(text, expected):
    assert pick_source(text) == expected


def test_camera_wins_over_screen_words():
    # "que ves" es de pantalla, "camara" es de camara: gana camara
    assert pick_source("¿Qué ves en la cámara?") == CAMERA


def test_text_of_handles_all_shapes():
    assert text_of("hola") == "hola"
    multimodal = [
        {"type": "text", "text": "mira"},
        {"type": "image_url", "image_url": {"url": "x"}},
    ]
    assert text_of(multimodal) == "mira"
    assert text_of(None) == ""


def test_strip_old_images_keeps_text_and_finds_last_user():
    messages = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": [{"type": "text", "text": "a"}, {"type": "image_url"}]},
        {"role": "assistant", "content": "b"},
        {"role": "user", "content": "c"},
    ]
    cleaned, last_user = strip_old_images(messages)
    assert cleaned[1]["content"] == "a"
    assert last_user == 3
    assert messages[1]["content"][0]["text"] == "a"  # no muta la entrada


def test_strip_old_images_without_user():
    _, last_user = strip_old_images([{"role": "system", "content": "sys"}])
    assert last_user is None


def test_build_content_with_image():
    content = build_user_content("que ves", SCREEN, "data:image/jpeg;base64,AAA")
    assert content[0]["text"].endswith("[Sistema: imagen actual de su pantalla.]")
    assert content[1] == {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,AAA"}}


@pytest.mark.parametrize(("source", "button"), [(SCREEN, "compartir pantalla"), (CAMERA, "camara")])
def test_build_content_without_image_tells_how_to_enable(source, button):
    content = build_user_content("que ves", source, None)
    assert isinstance(content, str)
    assert f"boton de {button}" in content
