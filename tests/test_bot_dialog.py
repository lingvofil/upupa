import asyncio
from types import SimpleNamespace

from aiogram.enums import ContentType

from tests import test_smoke_imports  # noqa: F401  (env + mocks)


def _message(
    text: str | None,
    *,
    sender_is_bot: bool = False,
    content_type=ContentType.TEXT,
    reply_to_message=None,
):
    return SimpleNamespace(
        text=text,
        caption=None,
        content_type=content_type,
        chat=SimpleNamespace(id=12345, type="group"),
        from_user=SimpleNamespace(id=111, is_bot=sender_is_bot, first_name="OtherBot", full_name="OtherBot"),
        reply_to_message=reply_to_message,
        entities=None,
    )


def _bot_reply(*, text=None, caption=None, poll=None):
    return SimpleNamespace(
        text=text,
        caption=caption,
        poll=poll,
        from_user=SimpleNamespace(
            id=999,
            is_bot=True,
            first_name="Упупа",
            full_name="Упупа",
            username="upupa_bot",
        ),
        sender_chat=None,
        photo=None,
        video=None,
        animation=None,
        audio=None,
        voice=None,
        document=None,
        sticker=None,
    )


def test_empty_human_trigger_keeps_short_reply():
    from AI.dialog.generation import handle_bot_conversation

    response = asyncio.run(handle_bot_conversation(_message("упупа"), "Human"))

    assert response == "Хули?"


def test_empty_bot_trigger_uses_full_dialog_generation():
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.chat_settings["12345"] = {
        "dialog_enabled": True,
        "prompt": "base prompt",
        "prompt_name": "упупа",
        "active_model": "gemini",
    }

    captured = {}

    async def fake_generate_response(prompt, chat_id, bot_name, user_input=""):
        captured["prompt"] = prompt
        captured["chat_id"] = chat_id
        captured["bot_name"] = bot_name
        captured["user_input"] = user_input
        return "generated dialog reply"

    response = asyncio.run(
        generation.handle_bot_conversation(
            _message("упупа", sender_is_bot=True),
            "OtherBot",
            generate_response_func=fake_generate_response,
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "generated dialog reply"
    assert captured["user_input"] == "упупа"
    assert "Не упоминай процент уверенности" in captured["prompt"]
    assert generation.conversation_history["12345"][-1] == {
        "role": "user",
        "name": "OtherBot",
        "content": "упупа",
    }


def test_confidence_percentage_sanitizer_removes_common_forms():
    from AI.response_sanitizer import strip_confidence_percentages

    text = (
        "Уверенность: 82%.\n"
        "Я уверен на 70%, что это роутер.\n"
        "Проверь питание и кабель. (уверенность: 65%)"
    )

    assert strip_confidence_percentages(text) == "это роутер.\nПроверь питание и кабель."


def test_rich_bot_reply_uses_text_from_aiogram_extra_fields(monkeypatch):
    from aiogram.types import Update
    from AI.dialog import generation

    generation.conversation_history.clear()
    monkeypatch.setitem(generation.chat_settings, "12345", {
        "dialog_enabled": True,
        "prompt": "base prompt",
        "prompt_name": "упупа",
        "active_model": "gemini",
    })

    message = Update.model_validate({
        "update_id": 1,
        "message": {
            "message_id": 42,
            "date": 1780000000,
            "chat": {"id": 12345, "type": "supergroup"},
            "from": {"id": 111, "is_bot": True, "first_name": "OtherBot"},
            "rich_message": {"blocks": [
                {"type": "paragraph", "text": ["Температура: ", {"type": "bold", "text": "+3 °C"}]},
                {"type": "list", "items": [
                    {"blocks": [{"type": "paragraph", "text": "Возможен снег"}]},
                ]},
            ]},
        },
    }).message
    assert message.content_type == ContentType.UNKNOWN
    assert message.text is None and message.caption is None

    captured = {}

    async def fake_generate_response(prompt, chat_id, bot_name, user_input=""):
        captured["prompt"] = prompt
        captured["user_input"] = user_input
        return "generated dialog reply"

    response = asyncio.run(
        generation.handle_bot_conversation(
            message,
            "OtherBot",
            generate_response_func=fake_generate_response,
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "generated dialog reply"
    assert captured["user_input"] == "Температура: +3 °C\nВозможен снег"
    assert captured["user_input"] in captured["prompt"]

    follow_up = _message("уточни", reply_to_message=message)
    assert captured["user_input"] in generation.format_reply_context(follow_up)

    no_content = _message(None, sender_is_bot=True, content_type=ContentType.UNKNOWN)
    assert asyncio.run(generation.handle_bot_conversation(no_content, "OtherBot")) == ""


def test_reply_to_analysis_result_is_added_as_immediate_context():
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.chat_settings["12345"] = {
        "dialog_enabled": True,
        "prompt": "base prompt",
        "prompt_name": "упупа",
        "active_model": "gemini",
    }

    captured = {}

    async def fake_generate_response(prompt, chat_id, bot_name, user_input=""):
        captured["prompt"] = prompt
        captured["user_input"] = user_input
        return "follow-up"

    replied = _bot_reply(
        text="На фото старый красный автомобиль у моря, на заднем плане видны горы."
    )
    response = asyncio.run(
        generation.handle_bot_conversation(
            _message("а что там на заднем плане?", reply_to_message=replied),
            "Human",
            generate_response_func=fake_generate_response,
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "follow-up"
    assert captured["user_input"] == "а что там на заднем плане?"
    assert "Непосредственный контекст реплая" in captured["prompt"]
    assert "старый красный автомобиль у моря" in captured["prompt"]
    assert "главным локальным контекстом" in captured["prompt"]
    assert "Избегай незапрошенной самопрезентации" in captured["prompt"]


def test_participant_semantic_query_includes_reply_context(monkeypatch):
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.chat_settings["12345"] = {
        "dialog_enabled": True,
        "prompt": "participant prompt",
        "prompt_name": "Вася",
        "prompt_type": "user_style",
        "active_model": "gemini",
        "imitated_user": {"user_id": 42, "display_name": "Вася"},
    }

    captured = {}

    async def fake_prepare(chat_id, settings, query_text, *, current_message_text=None):
        captured["chat_id"] = chat_id
        captured["query_text"] = query_text
        captured["current_message_text"] = current_message_text
        return "", False

    async def fake_generate_response(prompt, chat_id, bot_name, user_input=""):
        return "reply"

    monkeypatch.setattr(generation, "prepare_participant_turn", fake_prepare)

    replied = _bot_reply(text="А муж че не пердит?")
    response = asyncio.run(
        generation.handle_bot_conversation(
            _message("еще как", reply_to_message=replied),
            "Human",
            generate_response_func=fake_generate_response,
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "reply"
    assert captured["current_message_text"] == "еще как"
    assert "еще как" in captured["query_text"]
    assert "А муж че не пердит?" in captured["query_text"]
    assert "Контекст сообщения, на которое отвечают" in captured["query_text"]


def test_reply_to_holiday_digest_keeps_digest_context():
    from AI.dialog.generation import format_reply_context

    replied = _bot_reply(
        text="Праздники:\n🎉 День любителя странных носков\nСегодня разрешено выглядеть подозрительно."
    )
    context = format_reply_context(_message("а это настоящий праздник?", reply_to_message=replied))

    assert "Праздники:" in context
    assert "День любителя странных носков" in context
    assert "Автор сообщения: Упупа" in context


def test_reply_to_quiz_poll_includes_question_options_and_correct_answer():
    from AI.dialog.generation import format_reply_context

    poll = SimpleNamespace(
        question="Кто сказал: «я червяк»?",
        options=[
            SimpleNamespace(text="Вася"),
            SimpleNamespace(text="Петя"),
            SimpleNamespace(text="Упупа"),
        ],
        correct_option_id=2,
        explanation="",
    )
    replied = _bot_reply(poll=poll)

    context = format_reply_context(_message("почему упупа?", reply_to_message=replied))

    assert "Тип сообщения: викторина/опрос" in context
    assert "Кто сказал: «я червяк»?" in context
    assert "1. Вася; 2. Петя; 3. Упупа" in context
    assert "Правильный вариант: 3. Упупа" in context



def test_participant_repetition_detector_catches_same_short_conversational_move():
    from AI.dialog.generation import _participant_reply_is_too_repetitive

    assert _participant_reply_is_too_repetitive(
        "обезян обезян обезян",
        ["что ты пристал еблан", "обезян обезян"],
    )
    assert not _participant_reply_is_too_repetitive(
        "у тебя батон",
        ["что ты пристал еблан", "обезян обезян"],
    )


def test_participant_prompt_marks_recent_persona_replies_as_do_not_repeat(monkeypatch):
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.conversation_history["12345"] = [
        {"role": "assistant", "name": "Six7ape", "content": "обезян обезян"},
    ]
    generation.chat_settings["12345"] = {
        "dialog_enabled": True,
        "prompt": "participant prompt",
        "prompt_name": "Six7ape",
        "prompt_type": "user_style",
        "active_model": "gemini",
        "imitated_user": {"user_id": 42, "display_name": "Six7ape"},
    }

    async def fake_prepare(*_args, **_kwargs):
        return "", False

    captured = {}

    async def fake_generate_response(prompt, chat_id, bot_name, user_input=""):
        captured["prompt"] = prompt
        return "новый ответ"

    monkeypatch.setattr(generation, "prepare_participant_turn", fake_prepare)

    response = asyncio.run(
        generation.handle_bot_conversation(
            _message("ну и че", reply_to_message=None),
            "Human",
            generate_response_func=fake_generate_response,
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "новый ответ"
    assert "[ANTI-REPETITION]" in captured["prompt"]
    assert "обезян обезян" in captured["prompt"]
    assert "не повторяй ту же фирменную фразу" in captured["prompt"]


def test_participant_generation_retries_once_on_repetitive_reply(monkeypatch):
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.conversation_history["12345"] = [
        {"role": "assistant", "name": "Six7ape", "content": "обезян обезян"},
    ]
    generation.chat_settings["12345"] = {
        "prompt_type": "user_style",
        "active_model": "gemini",
    }
    monkeypatch.setattr(generation, "update_chat_settings", lambda _chat_id: None)

    prompts = []
    replies = iter(["обезян обезян обезян", "да хуй знает"])

    def fake_generate_content(prompt, **_kwargs):
        prompts.append(prompt)
        return SimpleNamespace(text=next(replies))

    monkeypatch.setattr(
        generation,
        "model",
        SimpleNamespace(generate_content=fake_generate_content),
    )

    response = asyncio.run(
        generation.generate_response(
            "BASE PROMPT",
            "12345",
            "Six7ape",
            user_input="что будет",
        )
    )

    assert response == "да хуй знает"
    assert len(prompts) == 2
    assert "[ANTI-REPETITION RETRY]" in prompts[1]
    assert generation.conversation_history["12345"][-1]["content"] == "да хуй знает"



def test_pleading_trigger_uses_dedicated_generator_and_strips_command(monkeypatch):
    from AI.dialog import generation

    generation.conversation_history.clear()
    generation.chat_settings["12345"] = {
        "dialog_enabled": True,
        "prompt": "base prompt",
        "prompt_name": "упупа",
        "active_model": "groq",
    }

    captured = {}

    async def fake_pleading(prompt, chat_id, bot_name, user_input=""):
        captured["prompt"] = prompt
        captured["chat_id"] = chat_id
        captured["bot_name"] = bot_name
        captured["user_input"] = user_input
        return "premium reply"

    monkeypatch.setattr(generation, "generate_pleading_response", fake_pleading)

    response = asyncio.run(
        generation.handle_bot_conversation(
            _message("Упупа, умоляю, объясни квантовую механику"),
            "Human",
            needs_web_search_func=lambda _: False,
        )
    )

    assert response == "premium reply"
    assert captured["user_input"] == "объясни квантовую механику"
    assert captured["chat_id"] == "12345"
    assert generation.conversation_history["12345"][-1] == {
        "role": "user",
        "name": "Human",
        "content": "объясни квантовую механику",
    }


def test_pleading_response_forces_gemini_and_uses_pleading_queue(monkeypatch):
    from AI.dialog import generation
    from core.settings import MODEL_QUEUE_PLEADING

    generation.conversation_history.clear()
    generation.chat_settings["12345"] = {
        "prompt_type": "standard",
        "active_model": "groq",
    }
    monkeypatch.setattr(generation, "update_chat_settings", lambda _chat_id: None)

    captured = {}

    def fake_generate_content(prompt, **kwargs):
        captured["prompt"] = prompt
        captured["kwargs"] = kwargs
        return SimpleNamespace(text="ответ 3.8")

    monkeypatch.setattr(
        generation,
        "model",
        SimpleNamespace(generate_content=fake_generate_content),
    )

    response = asyncio.run(
        generation.generate_pleading_response(
            "PREMIUM PROMPT",
            "12345",
            "Упупа",
            user_input="сложный вопрос",
        )
    )

    assert response == "ответ 3.8"
    assert captured["prompt"] == "PREMIUM PROMPT"
    assert captured["kwargs"]["chat_id"] == 12345
    assert captured["kwargs"]["model_queue"] == MODEL_QUEUE_PLEADING



def test_pleading_simple_response_forces_gemini_and_uses_pleading_queue(monkeypatch):
    from AI.dialog import generation
    from core.settings import MODEL_QUEUE_PLEADING

    generation.chat_settings["12345"] = {
        "active_model": "groq",
    }
    monkeypatch.setattr(generation, "update_chat_settings", lambda _chat_id: None)

    captured = {}

    def fake_generate_content(prompt, **kwargs):
        captured["prompt"] = prompt
        captured["kwargs"] = kwargs
        return SimpleNamespace(text="ответ 3.8")

    monkeypatch.setattr(
        generation,
        "model",
        SimpleNamespace(generate_content=fake_generate_content),
    )

    response = asyncio.run(
        generation.generate_pleading_simple_response(
            "SERIOUS PROMPT",
            "12345",
        )
    )

    assert response == "ответ 3.8"
    assert captured["prompt"] == "SERIOUS PROMPT"
    assert captured["kwargs"]["chat_id"] == 12345
    assert captured["kwargs"]["model_queue"] == MODEL_QUEUE_PLEADING


def test_serious_mode_command_uses_pleading_simple_response(monkeypatch):
    from AI.dialog import serious_mode

    serious_mode.serious_mode_messages.clear()
    captured = {}
    replies = []

    async def fake_chat_action(chat_id, action):
        captured["chat_action"] = (chat_id, action)

    async def fake_generate(prompt, chat_id):
        captured["prompt"] = prompt
        captured["chat_id"] = chat_id
        return "serious answer"

    async def fake_reply(text):
        replies.append(text)
        return SimpleNamespace(message_id=777)

    monkeypatch.setattr(
        serious_mode,
        "bot",
        SimpleNamespace(send_chat_action=fake_chat_action),
    )
    monkeypatch.setattr(serious_mode, "needs_web_search", lambda _text: False)
    monkeypatch.setattr(
        serious_mode,
        "generate_pleading_simple_response",
        fake_generate,
    )

    message = SimpleNamespace(
        text="упупа умоляю почему небо синее",
        chat=SimpleNamespace(id=12345),
        reply=fake_reply,
    )

    asyncio.run(serious_mode.handle_serious_mode_command(message))

    assert captured["chat_id"] == "12345"
    assert captured["chat_action"] == ("12345", "typing")
    assert "Вопрос: почему небо синее" in captured["prompt"]
    assert "Избегай незапрошенной самопрезентации" in captured["prompt"]
    assert "world-famous" not in captured["prompt"]
    assert replies == ["serious answer"]
    assert serious_mode.serious_mode_messages[777]["history"] == [
        {"role": "user", "content": "почему небо синее"},
        {"role": "assistant", "content": "serious answer"},
    ]


def test_serious_mode_reply_keeps_pleading_queue(monkeypatch):
    from AI.dialog import serious_mode

    serious_mode.serious_mode_messages.clear()
    serious_mode.serious_mode_messages[700] = {
        "chat_id": "12345",
        "timestamp": None,
        "history": [
            {"role": "user", "content": "почему небо синее"},
            {"role": "assistant", "content": "потому что рассеяние"},
        ],
    }
    captured = {}
    replies = []

    async def fake_chat_action(chat_id, action):
        captured["chat_action"] = (chat_id, action)

    async def fake_generate(prompt, chat_id):
        captured["prompt"] = prompt
        captured["chat_id"] = chat_id
        return "continued answer"

    async def fake_reply(text):
        replies.append(text)
        return SimpleNamespace(message_id=701)

    monkeypatch.setattr(
        serious_mode,
        "bot",
        SimpleNamespace(send_chat_action=fake_chat_action),
    )
    monkeypatch.setattr(serious_mode, "cleanup_old_serious_messages", lambda: None)
    monkeypatch.setattr(
        serious_mode,
        "generate_pleading_simple_response",
        fake_generate,
    )

    message = SimpleNamespace(
        text="а подробнее?",
        chat=SimpleNamespace(id=12345),
        reply_to_message=SimpleNamespace(message_id=700),
        reply=fake_reply,
    )

    handled = asyncio.run(serious_mode.handle_serious_mode_reply(message))

    assert handled is True
    assert captured["chat_id"] == "12345"
    assert "Пользователь: а подробнее?" in captured["prompt"]
    assert "Избегай незапрошенной самопрезентации" in captured["prompt"]
    assert "world-famous" not in captured["prompt"]
    assert replies == ["continued answer"]
    assert serious_mode.serious_mode_messages[701]["history"][-1] == {
        "role": "assistant",
        "content": "continued answer",
    }


def test_dispatcher_handles_bot_commands_and_only_directed_dialog(monkeypatch, tmp_path):
    import time
    from unittest.mock import AsyncMock

    from aiogram import Bot, Dispatcher
    from aiogram.methods import SendMessage
    from aiogram.types import Update

    from AI.dialog import generation
    from AI.dnd import dnd_router
    from app import bootstrap
    from core import loader
    from handlers import ROUTERS

    monkeypatch.chdir(tmp_path)
    bot = Bot("123456:dialogue-test")
    monkeypatch.setattr(loader, "_bot", bot)
    dispatcher = Dispatcher()
    # Restore the shared routers after exercising production middleware and filters.
    monkeypatch.setattr(bootstrap, "_main_router", None)
    for router in (dnd_router, *ROUTERS):
        monkeypatch.setattr(router, "_parent_router", None)
    bootstrap.UpupaApplication(bot, dispatcher).configure_dispatcher()
    monkeypatch.setattr("features.chronicle.integration.capture_chronicle_message", AsyncMock())
    monkeypatch.setattr("features.statistics.log_message", AsyncMock())
    video = AsyncMock()
    monkeypatch.setattr("handlers.dialog.send_dialogue_video", video)
    draw = AsyncMock()
    monkeypatch.setattr("AI.picgeneration.robust_image_generation", draw)
    model = AsyncMock()
    monkeypatch.setattr("handlers.ai_generation.send_model", model)

    chat_id = -1001234567890
    monkeypatch.setitem(generation.chat_settings, str(chat_id), {
        "dialog_enabled": True, "prompt": "base prompt", "prompt_name": "упупа",
        "active_model": "gemini",
    })
    generate = AsyncMock(return_value="Ответ Упупы")
    monkeypatch.setattr(generation, "generate_response", generate)
    monkeypatch.setattr(generation, "needs_web_search", lambda _: False)
    request = AsyncMock(return_value=True)
    monkeypatch.setattr(bot.session, "make_request", request)

    async def run():
        common = {"date": int(time.time()), "chat": {"id": chat_id, "type": "supergroup"}}
        for mid, sender, target in [(42, 111, bot.id), (43, bot.id, bot.id), (44, 111, 222), (45, 111, None)]:
            update = Update.model_validate({"update_id": mid, "message": {
                **common, "message_id": mid,
                "from": {"id": sender, "is_bot": True, "first_name": "Bot"},
                "rich_message": {"blocks": [{"type": "paragraph", "text": "Возможен снег"}]},
                "reply_to_message": {
                    **common, "message_id": 41, "text": "Как погода?",
                    "from": {"id": target, "is_bot": target == bot.id, "first_name": "User"},
                } if target else None,
            }})
            await dispatcher.feed_update(bot, update)
        for mid, content in [
            (46, {"text": "диалог"}),
            (47, {"text": "Снег закончился"}),
            (48, {"caption": "Упупа, а завтра?", "photo": [
                {"file_id": "f", "file_unique_id": "u", "width": 10, "height": 10},
            ]}),
            (49, {"text": "Нарисуй кота"}),
            (50, {"rich_message": {"blocks": [{"type": "paragraph", "text": "нарисуй лес"}]}}),
            (51, {"text": "нарисуй себя"}),
            (52, {"caption": "нарисуй снег", "photo": [
                {"file_id": "p", "file_unique_id": "q", "width": 10, "height": 10},
            ]}),
            (53, {"text": "модель маяка"}),
        ]:
            await dispatcher.feed_update(bot, Update.model_validate({"update_id": mid, "message": {
                **common, "message_id": mid, **content,
                "from": {"id": bot.id if mid == 51 else 111, "is_bot": True, "first_name": "Bot"},
            }}))

    asyncio.run(run())
    video.assert_awaited_once()
    assert video.await_args.args[0].message_id == 46
    model.assert_awaited_once()
    assert model.await_args.args[1] == "маяка"
    assert [(call.args[0].message_id, call.args[1]) for call in draw.await_args_list] == [
        (49, "кота"), (50, "лес"), (52, "снег"),
    ]
    assert generate.await_count == 2
    assert generate.await_args_list[0].kwargs["user_input"] == "Возможен снег"
    sent = [call.args[1] for call in request.await_args_list if isinstance(call.args[1], SendMessage)]
    assert [item.reply_parameters.message_id for item in sent] == [42, 48, 49, 50, 52]
    assert all(item.chat_id == chat_id and item.text == "Ответ Упупы" for item in sent[:2])
