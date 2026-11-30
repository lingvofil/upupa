import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import ForwardMessage

from services import pidorenko


def test_preview_selects_original_poems_with_a_title_or_separator():
    def post(post_id, html):
        return (
            f'<div class="tgme_widget_message" data-post="{post_id}">'
            f'<div class="tgme_widget_message_text">{html}</div></div>'
        )

    html = "".join((
        post("pidorenko/12", "<b>ВЕЧЕР</b><br>Первая строка<br>Вторая строка"),
        post("pidorenko/15", "***<br><i>Строка стиха</i><br>Ещё строка"),
        post("pidorenko/15", "***<br>Первая строка<br>Вторая строка"),
        post("pidorenko/16", "Объявление<br>Один абзац<br>Другой абзац"),
        post("pidorenko/17", "ФОТО<br>Подпись"),
        post("pidorenko/18", '<i class="tgme_widget_message_photo_wrap"></i>'
             "ЗАГОЛОВОК<br>Заметка<br>Подпись"),
        post("other/19", "***<br>Первая строка<br>Вторая строка"),
    ))

    assert pidorenko._poem_ids(html) == [12, 15]


def test_command_forwards_an_original_to_the_current_topic(monkeypatch):
    monkeypatch.setattr(pidorenko, "_recent_poem_ids", AsyncMock(return_value=[15]))
    message = SimpleNamespace(
        chat=SimpleNamespace(id=-1001), is_topic_message=True, message_thread_id=23,
        reply=AsyncMock(),
    )
    bot = SimpleNamespace(forward_message=AsyncMock())

    asyncio.run(pidorenko.send_random_poem(message, bot))

    bot.forward_message.assert_awaited_once_with(
        chat_id=-1001, from_chat_id="@pidorenko", message_id=15, message_thread_id=23,
    )
    message.reply.assert_not_awaited()


def test_command_replies_when_post_is_unavailable(monkeypatch):
    monkeypatch.setattr(pidorenko, "_recent_poem_ids", AsyncMock(return_value=[15]))
    message = SimpleNamespace(chat=SimpleNamespace(id=1), is_topic_message=False, reply=AsyncMock())
    error = TelegramBadRequest(
        method=ForwardMessage(chat_id=1, from_chat_id="@pidorenko", message_id=15),
        message="message to forward not found",
    )
    bot = SimpleNamespace(forward_message=AsyncMock(side_effect=error))

    asyncio.run(pidorenko.send_random_poem(message, bot))

    bot.forward_message.assert_awaited_once()
    message.reply.assert_awaited_once()
