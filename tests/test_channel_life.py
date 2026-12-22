import asyncio
import json
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests import test_smoke_imports  # noqa: F401


@pytest.fixture
def isolated_life(monkeypatch, tmp_path):
    from features.channel import life, polls, storage

    monkeypatch.setattr(storage, "LIFE_FILE", tmp_path / "life.json")
    monkeypatch.setattr(storage, "POSTS_FILE", tmp_path / "posts.json")
    monkeypatch.setattr(polls, "POLL_STATE_FILE", tmp_path / "polls.json")
    return life, storage


def test_private_diary_survives_silence_and_informs_next_decision(isolated_life, monkeypatch):
    from AI import summarize

    life, storage = isolated_life
    first = {"action": "silence", "diary": {
        "interest": "трамвайные звонки", "project": "сочиняю увертюру",
        "secret": "боюсь сыграть её", "contradiction": "важничаю, но жду похвалы",
    }, "motive": "не хочу пока показывать"}
    result = {"post_kind": "poll_reflection", "message_id": 25, "poll_question": "Сочинять дальше?",
              "poll_results": [{"text": "Да", "voter_count": 8}], "poll_total_voter_count": 8}
    second = {"action": "text", "text": "увертюра будет. оркестр пока не в курсе", "diary": {
        "audience": "читатели решили продолжать увертюру", "project": "ищу оркестр",
    }, "motive": "исполняю решение"}
    model = AsyncMock(side_effect=[json.dumps(first, ensure_ascii=False), json.dumps(second, ensure_ascii=False)])
    monkeypatch.setattr(summarize, "_generate_with_active_model", model)
    bot = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=26)))

    assert asyncio.run(life.publish_decision(bot, [], {})) == (None, "")
    bot.send_message.assert_not_awaited()
    assert storage.load_life()["diary"]["secret"] == "боюсь сыграть её"
    sent, text = asyncio.run(life.publish_decision(bot, [result], {}))
    assert sent.message_id == 26
    assert "оркестр" in text
    prompt = model.await_args.args[0]
    assert "трамвайные звонки" in prompt
    assert "Сочинять дальше?" in prompt and '"voter_count": 8' in prompt
    state = storage.load_life()
    assert state["diary"]["secret"] == "боюсь сыграть её"
    assert state["diary"]["audience"] == "читатели решили продолжать увертюру"
    assert state["archive"][0]["text"] == "сочиняю увертюру"
    assert "боюсь" not in storage.load_posts()[0]["text"]


def test_followup_persists_and_is_sent_only_once(isolated_life, monkeypatch):
    life, storage = isolated_life
    plan = {"action": "text", "text": "нашёл очень важную пуговицу", "diary": {},
            "followup": "чёрт она от пальто"}
    monkeypatch.setattr(life, "decide", AsyncMock(return_value=plan))
    bot = SimpleNamespace(send_message=AsyncMock(side_effect=[
        SimpleNamespace(message_id=101), SimpleNamespace(message_id=102),
    ]))
    asyncio.run(life.publish_decision(bot, [], {}))
    pending = storage.load_life()["pending"]
    assert pending["target"] == 101
    due = datetime.fromisoformat(pending["due"])
    asyncio.run(life.process_followup(bot, now=due - timedelta(seconds=1)))
    assert bot.send_message.await_count == 1
    asyncio.run(life.process_followup(bot, now=due))
    asyncio.run(life.process_followup(bot, now=due + timedelta(minutes=5)))
    assert bot.send_message.await_count == 2
    assert bot.send_message.await_args.kwargs["reply_to_message_id"] == 101
    assert [p["message_id"] for p in storage.load_posts()] == [101, 102]
    assert "pending" not in storage.load_life()


def test_reply_edit_pin_and_photo_use_real_telegram_methods(isolated_life, monkeypatch):
    from features.channel import image_generation

    life, storage = isolated_life
    post = {"message_id": 4, "post_kind": "normal", "text": "люблю декабрь"}
    storage.append_post(post)
    bot = SimpleNamespace(
        edit_message_text=AsyncMock(return_value=SimpleNamespace(message_id=4)),
        send_message=AsyncMock(side_effect=[SimpleNamespace(message_id=5), SimpleNamespace(message_id=6)]),
        pin_chat_message=AsyncMock(),
        send_photo=AsyncMock(return_value=SimpleNamespace(message_id=7)),
    )
    plans = [
        {"action": "edit", "target": 4, "text": "люблю декабрь но издалека", "diary": {}},
        {"action": "reply", "target": 4, "text": "пожалуй из другого полушария", "diary": {}},
        {"action": "pin", "text": "важно уважать свёклу", "diary": {}},
        {"action": "photo", "text": "", "image": "гигантская груша на футбольном поле",
         "followup": "вот почему отменил матч", "diary": {}},
    ]
    monkeypatch.setattr(life, "decide", AsyncMock(side_effect=plans))
    monkeypatch.setattr(image_generation, "generate_channel_image", AsyncMock(return_value=(b"photo", "test")))
    for plan in plans:
        history = storage.load_posts()
        assert life._validate(plan, storage.load_life(), history) is None
        asyncio.run(life.publish_decision(bot, history, {}))

    assert bot.edit_message_text.await_args.kwargs["message_id"] == 4
    first = storage.load_posts()[0]
    assert first["previous_text"] == post["text"] and first["text"] != post["text"]
    assert bot.send_message.await_args_list[0].kwargs["reply_to_message_id"] == 4
    assert bot.pin_chat_message.await_args.args[1] == 6
    assert bot.pin_chat_message.await_args.kwargs["disable_notification"]
    assert bot.send_photo.await_args.kwargs["caption"] is None
    assert storage.load_life()["pending"]["target"] == 7


def test_bad_plan_cannot_edit_arbitrary_message_or_publish_bot_identity(isolated_life):
    from features.channel.service import _validate_post

    life, _ = isolated_life
    assert life._parse('{"action": [], "diary": {}}') is None
    assert life._validate({"action": "edit", "target": 999, "text": "новость", "diary": {}}, {}, [])
    old_post = {"message_id": 10, "text": "старая мысль", "post_kind": "normal"}
    history = [old_post] + [{"message_id": i, "text": str(i)} for i in range(11, 45)]
    assert life._validate({"action": "reply", "target": 10, "text": "я всё ещё бегу", "diary": {}}, {}, history) is None
    assert life._validate({"action": "silence", "diary": {}}, {"last_action": "silence"}, [])
    assert _validate_post("я просто бот", [])
    assert _validate_post("я — бот", [])
    assert _validate_post("я не бот", [])
    assert _validate_post("опять на своём сервере", [])
    assert _validate_post("люблю внезапные аплодисменты", []) is None


def test_scheduled_free_slot_can_be_silent(isolated_life, monkeypatch):
    from features.channel import mood_service

    life, _ = isolated_life
    monkeypatch.setattr(mood_service.chat_context, "should_force_chat_post", lambda _: False)
    monkeypatch.setattr(mood_service, "get_current_mood", lambda: {"name": "neutral"})
    for module, name in [
        (mood_service.polls, "prepare_poll"), (mood_service.verses, "prepare_bawdy_verse"),
        (mood_service.verses, "prepare_pidorenko_reply"), (mood_service.dreams, "prepare_dream_post"),
        (mood_service.voice_posts, "prepare_voice_post"),
    ]:
        monkeypatch.setattr(module, name, AsyncMock(return_value=None))
    monkeypatch.setattr(mood_service.screams, "prepare_scream", lambda *_: None)
    monkeypatch.setattr(mood_service, "_should_try_image_post", lambda *_: False)
    monkeypatch.setattr(life, "decide", AsyncMock(return_value={"action": "silence", "diary": {}}))
    generator = AsyncMock()
    monkeypatch.setattr(mood_service, "generate_channel_post", generator)
    bot = SimpleNamespace(send_message=AsyncMock())
    assert asyncio.run(mood_service.publish_channel_post(bot, source="scheduled")) == (None, "")
    generator.assert_not_awaited()
    bot.send_message.assert_not_awaited()

def test_voice_decision_uses_speech_and_persists_transcript(isolated_life, monkeypatch):
    from services import speech

    life, storage = isolated_life
    plan = {"action": "voice", "text": "слушайте как странно звучит слово шлёп", "diary": {}}
    monkeypatch.setattr(life, "decide", AsyncMock(return_value=plan))
    synthesize = AsyncMock(return_value=SimpleNamespace(data=b"audio", provider="test", chunks=1))
    monkeypatch.setattr(speech, "synthesize_speech", synthesize)
    bot = SimpleNamespace(send_voice=AsyncMock(return_value=SimpleNamespace(message_id=55)))
    assert life._validate(plan, {}, []) is None
    sent, text = asyncio.run(life.publish_decision(bot, [], {}))
    assert sent.message_id == 55
    synthesize.assert_awaited_once()
    bot.send_voice.assert_awaited_once()
    assert storage.load_posts()[0]["text"] == text
    assert storage.load_posts()[0]["post_kind"] == "voice"


def test_failed_followup_waits_before_retry(isolated_life):
    life, storage = isolated_life
    from datetime import timezone

    now = datetime.now(timezone.utc)
    storage.save_life({"pending": {"text": "всё отменяется", "target": 3, "due": now.isoformat()}})
    bot = SimpleNamespace(send_message=AsyncMock(side_effect=[
        RuntimeError("network"), SimpleNamespace(message_id=4),
    ]))
    asyncio.run(life.process_followup(bot, now=now))
    assert storage.load_life()["pending"]["next_attempt"]
    asyncio.run(life.process_followup(bot, now=now + timedelta(minutes=1)))
    assert bot.send_message.await_count == 1
    asyncio.run(life.process_followup(bot, now=now + timedelta(minutes=30)))
    assert bot.send_message.await_count == 2
    assert "pending" not in storage.load_life()

def test_personal_project_can_start_a_binding_poll(isolated_life, monkeypatch):
    from features.channel import polls

    life, storage = isolated_life
    plan = {"action": "poll", "text": "каким будет мой гимн", "options": ["марш", "колыбельная"],
            "diary": {"project": "пишу гимн по выбору читателей"}}
    monkeypatch.setattr(life, "decide", AsyncMock(return_value=plan))
    bot = SimpleNamespace(send_poll=AsyncMock(return_value=SimpleNamespace(
        message_id=60, poll=SimpleNamespace(id="60"),
    )))
    assert life._validate(plan, {}, []) is None
    asyncio.run(life.publish_decision(bot, [], {}))
    bot.send_poll.assert_awaited_once()
    assert polls._read_state()["polls"][0]["question"] == plan["text"]
    assert storage.load_posts()[0]["life_action"] == "poll"
    assert storage.load_life()["diary"]["project"] == plan["diary"]["project"]
    # The existing active-poll and post-count cooldown are also enforced on personal polls.
    assert asyncio.run(life.publish_decision(bot, storage.load_posts(), {})) is None
    bot.send_poll.assert_awaited_once()
