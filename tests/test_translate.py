import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests import test_smoke_imports  # noqa: F401  (env + heavy-library mocks)
from AI import translate
from handlers.ai_prompts import router


@pytest.mark.parametrize(
    ("command", "reply_text", "reply_caption", "expected_prompt"),
    [
        ("переведи Good morning!", None, None, translate.PROMPT_TO_RUSSIAN.format(text="Good morning!")),
        ("Переведи:\nGood morning!\nHow are you?", None, None,
         translate.PROMPT_TO_RUSSIAN.format(text="Good morning!\nHow are you?")),
        ("переведи На улице холодно", None, None, translate.PROMPT_TO_FENYA.format(text="На улице холодно")),
        ("переведи Bonjour", "Good morning!", None, translate.PROMPT_TO_RUSSIAN.format(text="Bonjour")),
        ("переведи на испанский: Good morning!", None, None,
         translate.PROMPT_TO_LANGUAGE.format(language="испанский", text="Good morning!")),
        ("переведи", "Good morning!", None, translate.PROMPT_TO_RUSSIAN.format(text="Good morning!")),
        ("переведи на испанский", None, "Good morning!",
         translate.PROMPT_TO_LANGUAGE.format(language="испанский", text="Good morning!")),
    ],
)
def test_translate_router_sends_source_text_to_model(monkeypatch, command, reply_text, reply_caption, expected_prompt):
    generate = AsyncMock(return_value="Перевод")
    monkeypatch.setattr(translate, "generate_simple_response", generate)
    monkeypatch.setattr(translate, "bot", SimpleNamespace(send_chat_action=AsyncMock()))
    reply = SimpleNamespace(text=reply_text, caption=reply_caption) if reply_text or reply_caption else None
    message = SimpleNamespace(text=command, reply_to_message=reply, chat=SimpleNamespace(id=42), reply=AsyncMock())

    asyncio.run(router.message.trigger(message))

    generate.assert_awaited_once_with(expected_prompt, "42")
    message.reply.assert_awaited_once_with("Перевод")


def test_translate_without_source_explains_how_to_provide_text(monkeypatch):
    generate = AsyncMock()
    monkeypatch.setattr(translate, "generate_simple_response", generate)
    message = SimpleNamespace(text="переведи", reply_to_message=None, reply=AsyncMock())

    asyncio.run(router.message.trigger(message))

    generate.assert_not_called()
    assert "Напиши текст после «переведи»" in message.reply.await_args.args[0]


@pytest.mark.parametrize("text", [None, "переведите текст", "пожалуйста, переведи текст"])
def test_translate_filter_requires_command_at_start(text):
    assert not translate.is_translate_command(text)
