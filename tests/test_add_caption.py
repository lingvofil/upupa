import asyncio
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from tests import test_smoke_imports  # noqa: F401
from AI import adddescribe
from services import image_caption


def _photo(size=(600, 400)):
    buf = BytesIO()
    Image.new("RGB", size, "black").save(buf, "PNG")
    return buf.getvalue()


@pytest.mark.parametrize("size", [(640, 480), (32, 32), (120, 80), (900, 180)])
def test_caption_with_missing_system_font(tmp_path, monkeypatch, size):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(image_caption, "SYSTEM_FONT", str(tmp_path / "absent.ttf"))
    assert image_caption._font(25).getmask("Ж").getbbox()
    result = adddescribe.overlay_text_on_image(_photo(size), "Здесь есть ёж!")
    with Image.open(BytesIO(result)) as photo:
        assert photo.format == "JPEG"
        assert photo.convert("L").getextrema()[1] > 200
        # Ignore JPEG ringing around letters on the black test image.
        assert (
            photo.convert("L").point(lambda x: 255 if x > 100 else 0).getbbox()[3]
            < photo.height
        )
    assert not list(tmp_path.iterdir())


def test_wide_glyphs_and_long_words_fit():
    font = image_caption._font(28)
    lines = list(image_caption._wrap("Ш" * 40 + " привет", font, 220))
    assert len(lines) > 1
    assert "".join(lines) == "Ш" * 40 + "привет"
    for line in lines:
        left, _, right, _ = font.getbbox(line)
        assert right - left <= 220


@pytest.mark.parametrize("source", ["photo", "reply", "document"])
@pytest.mark.parametrize("custom", [False, True])
def test_add_command_handles_photo_and_document(monkeypatch, source, custom):
    command = "Добавь" + (" Надпись" if custom else "")
    photo = SimpleNamespace(file_id="file", mime_type="image/png")
    message = SimpleNamespace(
        chat=SimpleNamespace(id=123),
        document=photo if source == "document" else None,
        photo=[photo] if source == "photo" else None,
        caption=command if source != "reply" else None,
        text=command if source == "reply" else None,
        reply_to_message=SimpleNamespace(photo=[photo], document=None)
        if source == "reply"
        else None,
        reply_photo=AsyncMock(),
        reply=AsyncMock(),
    )
    monkeypatch.setattr(adddescribe, "bot", AsyncMock())
    monkeypatch.setattr(
        adddescribe, "download_telegram_bytes", AsyncMock(return_value=_photo())
    )
    process = AsyncMock(return_value="Привет")
    monkeypatch.setattr(adddescribe, "process_image", process)
    asyncio.run(adddescribe.handle_add_text_command(message))
    assert process.await_count == int(not custom)
    message.reply.assert_not_called()
    message.reply_photo.assert_awaited_once()
    result = message.reply_photo.await_args.args[0]
    assert Image.open(BytesIO(result.data)).format == "JPEG"


def test_caption_budget_and_cloud_fallback(tmp_path, monkeypatch):
    from infrastructure.ai import clients, media_routes, routing
    from unittest.mock import Mock

    monkeypatch.setenv("UPUPA_AI_DB", str(tmp_path / "vision.sqlite"))
    monkeypatch.setenv("UPUPA_AI_ROUTING", "1")
    groq = Mock()
    groq.analyze_image.side_effect = RuntimeError("429")
    monkeypatch.setattr(clients, "groq_ai", groq)
    monkeypatch.setattr(media_routes, "_gemma", Mock(side_effect=RuntimeError("429")))
    cloud = Mock(return_value={"choices": [{"message": {"content": "Привет"}}]})
    monkeypatch.setattr(routing, "cloud", cloud)
    answer = asyncio.run(adddescribe.process_image(_photo((1600, 900)), 123))
    assert answer == "Привет"
    assert groq.analyze_image.call_args.kwargs["max_tokens"] == 160
    assert Image.open(BytesIO(groq.analyze_image.call_args.args[0])).size == (640, 360)
    model, payload = cloud.call_args.args
    assert model == routing.QWEN
    assert payload["max_tokens"] == 160
    assert payload["messages"][0]["content"][1]["type"] == "image_url"


def test_groq_caption_request_uses_small_output_budget():
    from unittest.mock import Mock
    from infrastructure.ai.groq import GroqWrapper

    client = GroqWrapper("")
    client.client = Mock()
    api = client.client.chat.completions.create
    api.return_value.choices = [SimpleNamespace(message=SimpleNamespace(content="Кот"))]
    assert client.analyze_image(_photo(), "Подпись", max_tokens=160) == "Кот"
    assert api.call_args.kwargs["max_tokens"] == 160
    assert api.call_args.kwargs["reasoning_effort"] == "none"
