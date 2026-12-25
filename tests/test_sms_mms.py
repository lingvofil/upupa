import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Message

from tests import test_smoke_imports  # noqa: F401  (env + mocks)


def _media_message(**overrides):
    base = {
        "photo": None,
        "video": None,
        "video_note": None,
        "animation": None,
        "audio": None,
        "voice": None,
        "document": None,
        "sticker": None,
        "poll": None,
    }
    base.update(overrides)
    return SimpleNamespace(**base)


def test_process_send_mms_forwards_video_note(monkeypatch, tmp_path):
    from features import sms_routes, sms_settings

    replies = []
    sent = []

    async def reply(text):
        replies.append(text)

    class FakeBot:
        async def send_video_note(self, chat_id, video_note):
            sent.append((chat_id, video_note))
            return _telegram_message(-1002, 20, from_bot=True)

    message = SimpleNamespace(
        text="ммс 1",
        caption=None,
        chat=SimpleNamespace(id=-1001, title="Source"),
        message_id=10,
        is_topic_message=False,
        reply_to_message=_media_message(video_note=SimpleNamespace(file_id="video-note-file-id")),
        reply=reply,
    )

    monkeypatch.setattr(sms_settings, "sms_disabled_chats", set())
    monkeypatch.setattr(sms_routes, "SMS_ROUTES_PATH", tmp_path / "sms_routes.db")

    asyncio.run(
        sms_settings.process_send_mms(
            message,
            [{"id": -1002, "title": "Target"}, {"id": -1001, "title": "Source"}],
            FakeBot(),
        )
    )

    assert sent == [("-1002", "video-note-file-id")]
    assert len(replies) == 1
    assert sms_routes.find_route(-1002, 20) == (-1001, 10, None)


def _telegram_message(chat_id, message_id, *, from_bot=False, **fields):
    return Message(
        chat={"id": chat_id, "type": "supergroup", "title": f"Чат {chat_id}"},
        message_id=message_id,
        date=1,
        from_user={"id": 99 if from_bot else 100, "is_bot": from_bot, "first_name": "Test"},
        **fields,
    )


@pytest.mark.parametrize("with_photo", [False, True])
def test_reply_to_delivered_sms_uses_original_chat_and_topic(monkeypatch, tmp_path, with_photo):
    from aiogram.dispatcher.event.bases import UNHANDLED
    from features import sms_routes
    from handlers import sms

    source = _telegram_message(-1001, 10, text="смс 2 Привет", is_topic_message=True, message_thread_id=5)
    delivered = _telegram_message(-1002, 20, from_bot=True, text="Полученное СМС")
    returned = _telegram_message(-1001, 30, from_bot=True)
    bot = SimpleNamespace(
        id=99,
        get_chat=AsyncMock(return_value=SimpleNamespace(type="supergroup")),
        send_message=AsyncMock(side_effect=[delivered, returned]),
        send_photo=AsyncMock(return_value=returned),
    )
    notice = AsyncMock()
    monkeypatch.setattr(Message, "reply", notice)
    monkeypatch.setattr(sms, "bot", bot)
    monkeypatch.setattr(sms, "chat_list", [{"id": -1001, "title": "A"}, {"id": -1002, "title": "B"}])
    monkeypatch.setattr(sms_routes, "SMS_ROUTES_PATH", tmp_path / "sms_routes.db")
    fields = (
        {"photo": [{"file_id": "photo", "file_unique_id": "unique", "width": 1, "height": 1}],
         "caption": "Ответ"}
        if with_photo else {"text": "Ответ"}
    )
    response = _telegram_message(-1002, 21, reply_to_message=delivered, **fields)

    async def exercise():
        await sms.router.message.trigger(source)
        bot.send_message.assert_awaited_once()
        sms.chat_list.clear()
        unrelated = _telegram_message(-1003, 21, text="Ответ", reply_to_message=delivered)
        assert await sms.router.message.trigger(unrelated) is UNHANDLED
        await sms.router.message.trigger(response)

    asyncio.run(exercise())

    call = (bot.send_photo if with_photo else bot.send_message).await_args
    assert call.args[0] == -1001
    assert call.kwargs["reply_parameters"].message_id == 10
    assert call.kwargs["message_thread_id"] == 5
    assert (call.kwargs["caption"] if with_photo else call.args[1]).endswith("\n\nОтвет")
    assert sms_routes.find_route(-1001, 30) == (-1002, 21, None)
    notice.assert_awaited_with("Ответ отправлен в чат отправителя.")
