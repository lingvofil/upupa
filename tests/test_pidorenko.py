import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram import Bot
from aiogram.methods import SendMessage
from aiogram.types import Message

from services import pidorenko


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

    poems = pidorenko._parse_poems(html)
    assert set(poems) == {12, 15}
    assert poems[12] == "ВЕЧЕР\n\nПервая строка\nВторая & последняя"


def test_command_sends_poem_text_and_original_link_to_the_current_topic(monkeypatch):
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
    assert request.reply_markup.inline_keyboard[0][0].url == "https://t.me/pidorenko/15"


def test_command_replies_when_feed_is_unavailable(monkeypatch):
    monkeypatch.setattr(pidorenko, "_recent_poems", AsyncMock(side_effect=TimeoutError()))
    message = SimpleNamespace(reply=AsyncMock())

    asyncio.run(pidorenko.send_random_poem(message))

    message.reply.assert_awaited_once_with(pidorenko._FAILURE_TEXT)
