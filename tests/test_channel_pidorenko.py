import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from tests import test_smoke_imports  # noqa: F401  (env + heavy-library mocks)


def test_scheduled_pidorenko_reply_uses_an_unanswered_poem(monkeypatch):
    from AI import summarize
    from features.channel import cringedep_service, mood_service, verses

    original = "***\nВышел ёж встречать рассвет\nНа спине принёс билет"
    copied = "Вышел ёж встречать рассвет!\nА билет укатил в буфет"
    reply = "Попросил ежа билет\nТот оформил мне буфет"
    url = "https://t.me/pidorenko/15"
    history = [{"external_source_url": "https://t.me/pidorenko/16"}]
    archive = AsyncMock(return_value={15: original, 16: "Уже обсуждённый стих"})
    model = AsyncMock(side_effect=[copied, reply])
    store = AsyncMock()
    consume = AsyncMock()
    bot = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=501)))

    monkeypatch.setattr(cringedep_service, "_try_publish_external_mention", AsyncMock(return_value=None))
    monkeypatch.setattr(cringedep_service, "_try_publish_continuity", AsyncMock(return_value=None))
    monkeypatch.setattr(cringedep_service, "CRINGEDEP_PUN_PROBABILITY", 0)
    monkeypatch.setattr(mood_service.base, "load_posts", lambda: history)
    monkeypatch.setattr(mood_service.base, "_store_published_post", store)
    monkeypatch.setattr(mood_service.chat_context, "should_force_chat_post", lambda _: False)
    monkeypatch.setattr(mood_service.polls, "prepare_poll", AsyncMock(return_value=None))
    monkeypatch.setattr(mood_service, "_consume_after_publish", consume)
    monkeypatch.setattr(verses, "VERSE_PROBABILITY", 0)
    monkeypatch.setattr(verses, "PIDORENKO_REPLY_PROBABILITY", 1)
    monkeypatch.setattr(verses.pidorenko, "recent_poems", archive)
    monkeypatch.setattr(summarize, "_generate_with_active_model", model)

    sent, text = asyncio.run(cringedep_service.publish_channel_post(bot, source="scheduled"))

    assert text == f"{reply}\n\n{url}"
    bot.send_message.assert_awaited_once_with(mood_service.CHANNEL_TARGET, text, parse_mode=None)
    assert model.await_count == 2
    assert original in model.await_args_list[0].args[0]
    assert "строка повторяет исходник" in model.await_args_list[1].args[0]
    assert store.await_args.kwargs["metadata"]["external_source_url"] == url
    assert store.await_args.kwargs["metadata"]["post_kind"] == verses.PIDORENKO_REPLY_KIND
    assert consume.await_args.args[1] == sent.message_id

    published = {"text": text, **store.await_args.kwargs["metadata"]}
    assert asyncio.run(verses.prepare_pidorenko_reply([*history, published], {})) is None
    archive.assert_awaited_once()


def test_pidorenko_reply_skips_empty_and_exhausted_feeds(monkeypatch):
    from features.channel import verses

    monkeypatch.setattr(verses, "PIDORENKO_REPLY_PROBABILITY", 1)
    monkeypatch.setattr(
        verses.pidorenko,
        "recent_poems",
        AsyncMock(side_effect=[{}, {17: "***\nРаз\nДва"}]),
    )

    assert asyncio.run(verses.prepare_pidorenko_reply([], {})) is None
    history = [{"external_source_url": "https://t.me/pidorenko/17"}]
    assert asyncio.run(verses.prepare_pidorenko_reply(history, {})) is None
