import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.exceptions import TelegramBadRequest
from aiogram.methods import SendPhoto

from tests import test_smoke_imports  # noqa: F401  (env + mocks)

from core.json_repository import JsonFileRepository
from features import new_year_tree as feature
from handlers.new_year_tree import router


def _message(message_id, text, *, chat_id=-100, user_id=1):
    status = SimpleNamespace(edit_text=AsyncMock(), delete=AsyncMock())
    return SimpleNamespace(
        chat=SimpleNamespace(id=chat_id),
        from_user=SimpleNamespace(id=user_id),
        message_id=message_id,
        text=text,
        reply=AsyncMock(return_value=status),
        reply_photo=AsyncMock(return_value=SimpleNamespace(
            photo=[SimpleNamespace(file_id=f"photo-{chat_id}-{message_id}")]
        )),
    )


def test_tree_commands_reuse_last_photo_and_keep_ornaments_after_failure(monkeypatch, tmp_path):
    state_path = tmp_path / "trees.json"
    monkeypatch.setattr(feature, "_trees", JsonFileRepository(state_path))
    generate = AsyncMock(side_effect=[b"tree", b"table", None, b"three", b"other"])
    monkeypatch.setattr(feature, "generate_gigachat_image", generate)

    bare = _message(1, " Елка ")
    bare_again = _message(7, "ёлка")
    missing = _message(2, "повесить на ёлку")
    table = _message(3, "Повесить на елку стол")
    chair = _message(4, "ПОВЕШАТЬ  на ЁЛКУ складной стул", user_id=2)
    show = _message(5, "ЁЛКА")
    kettle = _message(8, "повешать на елку чайник")
    show_new = _message(9, "елка")
    other_chat = _message(1, "ёлка", chat_id=-200)
    unrelated = _message(6, "ёлка красивая")

    async def run():
        for event in (bare, bare_again, missing, table, chair):
            await router.propagate_event("message", event)
        monkeypatch.setattr(feature, "_trees", JsonFileRepository(state_path))
        for event in (show, kettle, show_new, other_chat, unrelated):
            await router.propagate_event("message", event)

    asyncio.run(run())
    bare_prompt, table_prompt, chair_prompt, kettle_prompt, other_prompt = [
        call.args[0] for call in generate.await_args_list
    ]
    assert "без украшений" in bare_prompt == other_prompt
    assert '["стол"]' in table_prompt
    assert '["стол", "складной стул"]' in chair_prompt
    assert '["стол", "складной стул", "чайник"]' in kettle_prompt
    assert "Что повесить" in missing.reply.await_args.args[0]
    chair.reply_photo.assert_not_awaited()
    chair.reply.return_value.edit_text.assert_awaited_once()
    bare_again.reply_photo.assert_awaited_once_with("photo--100-1")
    show.reply_photo.assert_awaited_once_with("photo--100-3")
    assert kettle.reply_photo.await_args.args[0].data == b"three"
    show_new.reply_photo.assert_awaited_once_with("photo--100-8")
    unrelated.reply.assert_not_awaited()


def test_legacy_tree_keeps_ornaments_and_recovers_unusable_photo(monkeypatch, tmp_path):
    repository = JsonFileRepository(tmp_path / "trees.json")
    repository.save({"-100": {"1": "стол"}})
    monkeypatch.setattr(feature, "_trees", repository)
    generate = AsyncMock(return_value=b"tree")
    monkeypatch.setattr(feature, "generate_gigachat_image", generate)
    first = _message(2, "ёлка")
    second = _message(3, "ёлка")
    second.reply_photo.side_effect = [
        TelegramBadRequest(method=SendPhoto(chat_id=-100, photo="photo--100-2"), message="wrong file identifier"),
        second.reply_photo.return_value,
    ]

    async def run():
        await router.propagate_event("message", first)
        await router.propagate_event("message", second)

    asyncio.run(run())
    assert generate.await_count == 2
    assert all('["стол"]' in call.args[0] for call in generate.await_args_list)
    assert second.reply_photo.await_args_list[0].args[0] == "photo--100-2"
    assert repository.load()["-100"] == {"ornaments": {"1": "стол"}, "photo_file_id": "photo--100-3"}


def test_concurrent_commands_keep_delivery_order(monkeypatch, tmp_path):
    repository = JsonFileRepository(tmp_path / "trees.json")
    monkeypatch.setattr(feature, "_trees", repository)
    first = _message(1, "повесить на ёлку стол")
    second = _message(2, "повесить на ёлку шкаф", user_id=2)
    prompts = []
    delivered = []

    async def run():
        first_started = asyncio.Event()
        release_first = asyncio.Event()

        async def generate(prompt):
            prompts.append(prompt)
            if len(prompts) == 1:
                first_started.set()
                await release_first.wait()
            return b"tree"

        async def record_first(_):
            delivered.append(1)
            return first.reply_photo.return_value

        async def record_second(_):
            delivered.append(2)
            return second.reply_photo.return_value

        monkeypatch.setattr(feature, "generate_gigachat_image", generate)
        first.reply_photo.side_effect = record_first
        second.reply_photo.side_effect = record_second
        first_task = asyncio.create_task(feature.draw_tree(first, "стол"))
        await first_started.wait()
        second_task = asyncio.create_task(feature.draw_tree(second, "шкаф"))
        await asyncio.sleep(0)
        assert repository.load() == {"-100": {"ornaments": {"1": "стол", "2": "шкаф"}}}
        assert len(prompts) == 1
        release_first.set()
        await asyncio.gather(first_task, second_task)

    asyncio.run(run())
    assert '["стол"]' in prompts[0]
    assert '["стол", "шкаф"]' in prompts[1]
    assert delivered == [1, 2]
    assert repository.load()["-100"] == {
        "ornaments": {"1": "стол", "2": "шкаф"},
        "photo_file_id": "photo--100-2",
    }
