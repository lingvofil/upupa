import asyncio
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiogram import Bot
from aiogram.methods import SendMessage
from aiogram.types import Message

from services import pidorenko


@pytest.fixture(autouse=True)
def persisted_history(monkeypatch):
    stored = {}

    def save(history):
        stored.clear()
        stored.update(deepcopy(history))

    repository = Mock(load=lambda: deepcopy(stored), save=save)
    monkeypatch.setattr(pidorenko, "_history_repository", repository)
    pidorenko._chat_history.cache_clear()
    yield
    pidorenko._chat_history.cache_clear()


def test_preview_selects_original_poems_with_a_title_or_separator():
    def post(post_id, html):
        return (
            f'<div class="tgme_widget_message" data-post="{post_id}">'
            f'<div class="tgme_widget_message_text">{html}</div></div>'
        )

    html = "".join((
        post("pidorenko/12", "<b>ВЕЧЕР</b><br><br>Первая строка<br>Вторая &amp; последняя"),
        post("pidorenko/15", "***<br><i>Строка стиха</i><br>Ещё строка"),
        post("pidorenko/15", "***<br>Первая строка<br>Вторая строка"),
        post("pidorenko/16", "Объявление<br>Один абзац<br>Другой абзац"),
        post("pidorenko/17", "ФОТО<br>Подпись"),
        post("pidorenko/18", '<i class="tgme_widget_message_photo_wrap"></i>'
             "ЗАГОЛОВОК<br>Заметка<br>Подпись"),
        post("other/19", "***<br>Первая строка<br>Вторая строка"),
    ))

    poems, oldest = pidorenko._parse_poems(post("pidorenko/10", "Один абзац") + html)
    assert set(poems) == {12, 15}
    assert oldest == 10
    assert poems[12] == "ВЕЧЕР\n\nПервая строка\nВторая & последняя"


def test_command_sends_only_poem_text_to_the_current_topic(monkeypatch):
    from tests import test_smoke_imports
    from handlers.basic import router

    poem = "ВЕЧЕР\n\nПервый & второй\n<Последняя строка>"
    monkeypatch.setattr(pidorenko, "_recent_poems", AsyncMock(return_value={15: poem}))
    session = AsyncMock()
    bot = Bot(test_smoke_imports.FAKE_ENV["API_TOKEN"], session=session)
    message = Message.model_validate({
        "message_id": 42,
        "date": 1700000000,
        "chat": {"id": -1001, "type": "supergroup", "is_forum": True},
        "from": {"id": 1, "is_bot": False, "first_name": "Test"},
        "text": " ПИДОРЕНКО ",
        "is_topic_message": True,
        "message_thread_id": 23,
    }, context={"bot": bot})

    asyncio.run(router.propagate_event("message", message, bot=bot))

    session.assert_awaited_once()
    request = session.await_args.args[1]
    assert isinstance(request, SendMessage)
    assert request.chat_id == -1001
    assert request.message_thread_id == 23
    assert request.reply_parameters.message_id == 42
    assert request.text == poem
    assert request.parse_mode is None
    assert request.reply_markup is None


def test_command_replies_when_feed_is_unavailable(monkeypatch):
    monkeypatch.setattr(pidorenko, "_recent_poems", AsyncMock(return_value={}))
    message = SimpleNamespace(reply=AsyncMock())

    asyncio.run(pidorenko.send_random_poem(message))

    message.reply.assert_awaited_once_with(pidorenko._FAILURE_TEXT)


def test_chat_receives_distinct_poems_across_concurrent_requests_and_reload(monkeypatch):
    poems = {1: "Первый", 2: "Второй", 3: "Третий", 4: "Первый"}
    monkeypatch.setattr(pidorenko, "_recent_poems", AsyncMock(return_value=poems))

    async def send(*args, **kwargs):
        await asyncio.sleep(0)

    reply = AsyncMock(side_effect=send)
    message = SimpleNamespace(chat=SimpleNamespace(id=11), reply=reply)

    async def request_poems():
        await asyncio.gather(pidorenko.send_random_poem(message), pidorenko.send_random_poem(message))
        pidorenko._chat_history.cache_clear()
        await pidorenko.send_random_poem(message)
        await pidorenko.send_random_poem(message)

    asyncio.run(request_poems())

    sent = [call.args[0] for call in reply.await_args_list]
    assert set(sent[:3]) == set(poems.values())
    assert sent[3] != sent[2]
