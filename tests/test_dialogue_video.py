import asyncio
from array import array
from datetime import datetime, timedelta, timezone
from io import BytesIO
from math import sin, tau
import shutil
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
import wave

from aiogram import Bot, Dispatcher, F
from aiogram.methods import SendMessage
from aiogram.types import Message, Update
import pytest

from features import dialogue_video as feature
from infrastructure.ai import routing
from infrastructure.subprocess_runner import run_subprocess
from services import dialogue_video as renderer
from services import russian_speech


NOW = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)


def message(index, text, *, topic=11, chat=-10001, author=1, date=NOW, protected=False, is_bot=False):
    return Message.model_validate({
        "message_id": index,
        "date": date,
        "chat": {"id": chat, "type": "supergroup"},
        "from": {"id": author, "is_bot": is_bot, "first_name": f"Участник {author}"},
        "message_thread_id": topic,
        "is_topic_message": True,
        "text": text,
        "has_protected_content": protected,
    })


@pytest.fixture(autouse=True)
def isolated_history(monkeypatch):
    monkeypatch.setattr(feature, "_history", feature.OrderedDict())
    monkeypatch.setattr(feature, "_last_video", feature.OrderedDict())
    monkeypatch.setattr(feature, "_active_chats", set())


def test_manual_command_routes_through_middleware_and_sends_only_current_topic(monkeypatch):
    from tests import test_smoke_imports  # noqa: F401  (env + mocks)
    from handlers.dialog import dialogue_video_command, router as dialog_router
    from aiogram import Router

    calls = AsyncMock()
    monkeypatch.setattr(Bot, "__call__", calls)
    calls.return_value = None
    rendered = []
    monkeypatch.setattr(feature.random, "choice", lambda _options: "record_video")

    async def render(lines, directory, *, chat_title):
        await asyncio.sleep(0)
        rendered.extend((line.text, line.reply_to_id) for line in lines)
        output = directory / "dialogue.mp4"
        output.write_bytes(b"video")
        return output

    monkeypatch.setattr(feature, "render_dialogue_video", render)

    async def run():
        dispatcher = Dispatcher()
        router = Router()
        router.message.handlers.extend(
            handler for handler in dialog_router.message.handlers if handler.callback is dialogue_video_command
        )
        dispatcher.include_router(router)
        dispatcher.message.outer_middleware(feature.DialogueVideoHistoryMiddleware())
        async with Bot("123456:dialogue-test") as bot:
            first = message(5, "Первая реплика")
            second = message(6, "Вторая реплика", author=2).model_copy(update={"reply_to_message": first})
            updates = [
                message(1, "Давно", date=NOW - timedelta(minutes=31)),
                message(2, "Соседняя тема", topic=22),
                message(3, "Другой чат", chat=-10002),
                message(4, "Закрытое сообщение", protected=True),
                first,
                second,
                message(7, "Упупа, диалог"),
                message(8, "/dialog"),
            ]
            for event in updates:
                await dispatcher.feed_update(bot, Update(update_id=event.message_id, message=event))

    asyncio.run(run())
    assert rendered == [("Давно", None), ("Первая реплика", None), ("Вторая реплика", 5)]
    prepare, upload, video, cooldown = [call.args[0] for call in calls.await_args_list]
    assert prepare.action == "record_video" and upload.action == "upload_video"
    assert prepare.message_thread_id == upload.message_thread_id == 11
    assert video.__api_method__ == "sendVideo"
    assert video.chat_id == -10001
    assert video.message_thread_id == 11
    assert video.protect_content and video.supports_streaming
    assert "ещё готовится" in cooldown.text


def test_automatic_trigger_accepts_one_line_and_keeps_chat_cooldown(monkeypatch):
    calls = AsyncMock()
    monkeypatch.setattr(Bot, "__call__", calls)
    monkeypatch.setattr(feature.random, "random", lambda: 0)
    now = [1000]
    monkeypatch.setattr(feature, "monotonic", lambda: now[0])
    monkeypatch.setattr(feature, "render_dialogue_video", AsyncMock(return_value="dialogue.mp4"))

    async def run():
        async with Bot("123456:dialogue-test") as bot:
            event = message(1, "Единственная реплика").as_(bot)
            feature._record(event)
            assert await feature.send_dialogue_video(event, automatic=True)
            now[0] += feature.MANUAL_COOLDOWN
            assert not await feature.send_dialogue_video(event, automatic=True)
            now[0] += feature.RANDOM_COOLDOWN
            assert await feature.send_dialogue_video(event, automatic=True)
            assert sum(call.args[0].__api_method__ == "sendVideo" for call in calls.await_args_list) == 2

    asyncio.run(run())


def test_admin_can_save_dialogue_chance_and_change_only_automatic_trigger(monkeypatch, tmp_path):
    from tests import test_smoke_imports  # noqa: F401  (env + mocks)
    from core.json_repository import JsonFileRepository
    from features import chat_settings as settings_store, interactive_settings as menu

    monkeypatch.setitem(feature.chat_settings, "-10001", {})
    repository = JsonFileRepository(tmp_path / "chat_settings.json")
    monkeypatch.setattr(menu, "save_chat_settings", lambda: settings_store.save_chat_settings(repository))
    monkeypatch.setattr(menu, "has_settings_permission", AsyncMock(return_value=True))
    monkeypatch.setattr(Bot, "__call__", AsyncMock())
    monkeypatch.setattr(feature.random, "random", lambda: 0.9)
    render = AsyncMock(return_value="dialogue.mp4")
    monkeypatch.setattr(feature, "render_dialogue_video", render)

    query = SimpleNamespace(
        message=SimpleNamespace(chat=SimpleNamespace(id=-10001), edit_text=AsyncMock()),
        from_user=SimpleNamespace(id=42),
        answer=AsyncMock(),
    )

    async def press(callback):
        query.data = callback
        await menu.handle_settings_callback(query)
        markup = query.message.edit_text.call_args.kwargs["reply_markup"]
        return {button.callback_data: button.text for row in markup.inline_keyboard for button in row}

    async def run():
        prob_type = f"settings:prob_type:{feature.PROBABILITY_KEY}"
        set_prob = f"settings:set_prob:{feature.PROBABILITY_KEY}"
        assert (await press("settings:view:probs_menu"))[prob_type] == "🎬 Диалог (0.1%)"
        assert (await press(prob_type))[f"{set_prob}:0"] == "0% (Выкл)"
        assert (await press(f"{set_prob}:0"))[prob_type] == "🎬 Диалог (0%)"
        assert repository.load()["-10001"][feature.PROBABILITY_KEY] == 0

        async with Bot("123456:dialogue-test") as bot:
            event = message(1, "Единственная реплика").as_(bot)
            feature._record(event)
            assert not await feature.send_dialogue_video(event, automatic=True)
            assert await feature.send_dialogue_video(message(2, "диалог").as_(bot))

            feature._last_video.clear()
            assert (await press(f"{set_prob}:1.0"))[prob_type] == "🎬 Диалог (100%)"
            assert repository.load()["-10001"][feature.PROBABILITY_KEY] == 1
            assert await feature.send_dialogue_video(event, automatic=True)

    asyncio.run(run())
    assert render.await_count == 2


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg unavailable")
def test_voiced_video_keeps_last_bubble_on_screen_until_audio_ends(monkeypatch, tmp_path):
    wav = BytesIO()
    with wave.open(wav, "wb") as audio:
        audio.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x01\x00" * 48000)
    gemini = AsyncMock(return_value=wav.getvalue())
    elevenlabs = AsyncMock()
    fallback = AsyncMock()
    monkeypatch.setattr(renderer, "synthesize_pooled_gemini_wav", gemini)
    monkeypatch.setattr(renderer, "_elevenlabs_utterances", elevenlabs)
    monkeypatch.setattr(renderer, "_espeak_utterances", fallback)

    async def run():
        lines = [
            renderer.Line(1, 1, "Лена", "Первая", NOW),
            renderer.Line(2, 2, "Илья", "Вторая", NOW),
            renderer.Line(3, 1, "Лена", "Последняя", NOW),
        ]
        video = await renderer.render_dialogue_video(lines, tmp_path, chat_title="Чат")
        frame = await run_subprocess(
            ["ffmpeg", "-v", "error", "-ss", "7.4", "-i", str(video),
             "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
            timeout=10,
        )
        assert frame.ok and frame.stdout.startswith(b"\x89PNG")

    asyncio.run(run())
    profiles = [call.kwargs["voice_name"] for call in gemini.await_args_list]
    assert len(profiles) == 3 and profiles[0] == profiles[2] != profiles[1]
    assert gemini.await_args_list[0].args[0].endswith('"Первая"')
    elevenlabs.assert_not_awaited()
    fallback.assert_not_awaited()


def test_gemini_error_prefers_named_elevenlabs_voices_for_the_entire_clip(monkeypatch, tmp_path):
    lines = [
        renderer.Line(1, 1, "Лена", "Первая", NOW),
        renderer.Line(2, 2, "Илья", "Вторая", NOW),
        renderer.Line(3, 3, "Ника", "Третья", NOW),
        renderer.Line(4, 4, "Мила", "Четвёртая", NOW),
        renderer.Line(5, 1, "Лена", "Последняя", NOW),
    ]
    gemini = AsyncMock(side_effect=renderer.SpeechSynthesisError("quota"))
    speech = AsyncMock(return_value=b"\x01\x00" * 24000)
    client = SimpleNamespace(
        get_available_voices=AsyncMock(return_value=[
            SimpleNamespace(voice_id="extra", name="Другой голос"),
            SimpleNamespace(voice_id="shiz", name="Шиз"),
            SimpleNamespace(voice_id="watch", name="ВАХТЁРША"),
            SimpleNamespace(voice_id="old", name="Древний  дед"),
        ]),
        text_to_speech=speech,
    )
    local = AsyncMock()
    monkeypatch.setattr(renderer, "synthesize_pooled_gemini_wav", gemini)
    monkeypatch.setattr(renderer, "get_elevenlabs_client", lambda _key: client)
    monkeypatch.setattr(renderer, "_espeak_utterances", local)

    durations = asyncio.run(renderer._voice(lines, tmp_path))
    assert durations == [1.28, 1.28, 1.28, 1.28, 2.12]
    assert [call.args for call in speech.await_args_list] == [
        ("old", "Первая"), ("watch", "Вторая"), ("shiz", "Третья"),
        ("extra", "Четвёртая"), ("old", "Последняя"),
    ]
    local.assert_not_awaited()


def test_elevenlabs_error_uses_local_synthesis_last(monkeypatch, tmp_path):
    lines = [renderer.Line(1, 1, "Лена", "Первая", NOW)]
    gemini = AsyncMock(side_effect=renderer.SpeechSynthesisError("quota"))
    elevenlabs = AsyncMock(side_effect=renderer.ElevenLabsError("quota"))
    local = AsyncMock(side_effect=renderer.SpeechSynthesisError("eSpeak is unavailable"))
    monkeypatch.setattr(routing, "enabled", lambda: False)
    monkeypatch.setattr(renderer, "synthesize_pooled_gemini_wav", gemini)
    monkeypatch.setattr(renderer, "_elevenlabs_utterances", elevenlabs)
    monkeypatch.setattr(renderer, "_espeak_utterances", local)

    assert asyncio.run(renderer._voice(lines, tmp_path)) is None
    elevenlabs.assert_awaited_once_with(lines)
    local.assert_awaited_once_with(lines, tmp_path)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg unavailable")
def test_russian_voices_reach_the_mp4_without_espeak(monkeypatch, tmp_path):
    lines = [
        renderer.Line(1, 1, "Лена", "Первая", NOW),
        renderer.Line(2, 2, "Илья", "Вторая", NOW),
        renderer.Line(3, 1, "Лена", "Последняя", NOW),
    ]
    samples = array("h", (round(4000 * sin(tau * 230 * i / 22050)) for i in range(22050)))
    wav = renderer._pcm_to_wav_bytes(samples.tobytes(), sample_rate=22050)
    russian = AsyncMock(return_value=("piper", [wav] * len(lines)))
    monkeypatch.setattr(routing, "enabled", lambda: True)
    monkeypatch.setattr(renderer.shutil, "which", lambda _name: None)
    monkeypatch.setattr(renderer, "DIALOGUE_BACKGROUND_MUSIC_PATH", tmp_path / "absent")
    monkeypatch.setattr(renderer, "synthesize_pooled_gemini_wav", AsyncMock(side_effect=TimeoutError))
    monkeypatch.setattr(renderer, "_elevenlabs_utterances", AsyncMock(side_effect=renderer.ElevenLabsError("blocked")))
    monkeypatch.setattr(russian_speech, "utterances", russian)

    async def run():
        video = await renderer.render_dialogue_video(lines, tmp_path)
        decoded = await run_subprocess(
            ["ffmpeg", "-v", "error", "-ss", "2.7", "-i", str(video), "-map", "0:a:0",
             "-t", "0.5", "-f", "s16le", "-"],
            timeout=10,
        )
        assert decoded.ok
        assert max(array("h", decoded.stdout)) > 2000

    asyncio.run(run())
    russian.assert_awaited_once_with([("Первая", 0), ("Вторая", 1), ("Последняя", 0)])


def test_russian_voice_failure_still_tries_espeak(monkeypatch, tmp_path):
    lines = [renderer.Line(1, 1, "Лена", "Первая", NOW)]
    wav = renderer._pcm_to_wav_bytes(b"\x01\x00" * 24000)
    local = AsyncMock(return_value=[wav])
    monkeypatch.setattr(routing, "enabled", lambda: True)
    monkeypatch.setattr(renderer, "synthesize_pooled_gemini_wav", AsyncMock(side_effect=renderer.SpeechSynthesisError))
    monkeypatch.setattr(renderer, "_elevenlabs_utterances", AsyncMock(side_effect=TimeoutError))
    monkeypatch.setattr(russian_speech, "utterances", AsyncMock(side_effect=renderer.SpeechSynthesisError))
    monkeypatch.setattr(renderer, "_espeak_utterances", local)

    assert asyncio.run(renderer._voice(lines, tmp_path)) == [2.12]
    local.assert_awaited_once_with(lines, tmp_path)


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg unavailable")
def test_background_seeks_randomly_and_ducks_under_speech(monkeypatch, tmp_path):
    rate = 44100
    track = tmp_path / "music.wav"
    voice = tmp_path / "voice.wav"

    def write_tone(path, seconds, frequency, amplitude_at_second):
        with wave.open(str(path), "wb") as audio:
            audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
            samples = array("h", (
                round(amplitude_at_second(i / rate) * sin(tau * frequency * i / rate))
                for i in range(rate * seconds)
            ))
            audio.writeframes(samples.tobytes())

    write_tone(track, 8, 250, lambda t: 4500 if t < 3 else 11000)
    write_tone(voice, 3, 1000, lambda t: 14000 if 1 <= t < 2 else 0)
    random_start = Mock(return_value=4.0)
    monkeypatch.setattr(renderer, "uniform", random_start)
    output = asyncio.run(renderer._mix_background(track, voice, tmp_path, 3))
    assert output is not None and output != voice
    random_start.assert_called_once_with(0, 5)

    with wave.open(str(output), "rb") as audio:
        assert audio.getnchannels() == 2
        samples = array("h", audio.readframes(audio.getnframes()))[::2]

    def amplitude(start, stop, frequency):
        indexes = range(round(start * rate), round(stop * rate))
        return abs(2 * sum(samples[i] * sin(tau * frequency * i / rate) for i in indexes) / len(indexes))

    music_without_speech = amplitude(0.4, 0.8, 250)
    music_with_speech = amplitude(1.2, 1.8, 250)
    spoken = amplitude(1.2, 1.8, 1000)
    assert music_without_speech > 2000  # The louder half proves the input was actually seeked.
    assert music_without_speech > 3 * music_with_speech > 0
    assert spoken > 8 * music_with_speech


def test_history_includes_all_bots_but_only_suppresses_our_own_updates():
    from aiogram import Router

    async def run():
        received = []

        async def on_text(event: Message):
            received.append(event.message_id)

        router = Router()
        router.message.register(on_text, F.text)
        dispatcher = Dispatcher()
        dispatcher.include_router(router)
        dispatcher.message.outer_middleware(feature.DialogueVideoHistoryMiddleware())

        async with Bot("123456:dialogue-test") as bot:
            own = message(5, "Ответ Упупы", author=bot.id, is_bot=True)
            outgoing = feature.DialogueVideoSentMessagesMiddleware()
            assert await outgoing(AsyncMock(return_value=own), bot, SendMessage(chat_id=-10001, text=own.text)) is own

            await dispatcher.feed_update(bot, Update(update_id=5, message=own))
            assert received == []

            other = message(7, "Реплика другого бота", author=22, is_bot=True)
            await dispatcher.feed_update(bot, Update(update_id=7, message=other))
            assert received == [7]

            quoted = message(4, "Бот в цитате", author=33, is_bot=True)
            human = message(8, "Ответ человека").model_copy(update={"reply_to_message": quoted})
            await dispatcher.feed_update(bot, Update(update_id=8, message=human))

        history = feature._history[(-10001, 11)]
        assert [line.text for line in history] == [quoted.text, own.text, other.text, human.text]
        assert history[-1].reply_to_id == 4
        assert received == [7, 8]

    asyncio.run(run())
