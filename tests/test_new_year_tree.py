import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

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
        reply_photo=AsyncMock(),
    )


def test_tree_commands_keep_all_ornaments_after_failed_render(monkeypatch, tmp_path):
    state_path = tmp_path / "trees.json"
    monkeypatch.setattr(feature, "_trees", JsonFileRepository(state_path))
    generate = AsyncMock(side_effect=[b"tree", b"table", None, b"both", b"other"])
    monkeypatch.setattr(feature, "generate_gigachat_image", generate)

    bare = _message(1, " Елка ")
    missing = _message(2, "повесить на ёлку")
    table = _message(3, "Повесить на елку стол")
    chair = _message(4, "повесить  на ЁЛКУ складной стул", user_id=2)
    retry = _message(5, "ЁЛКА")
    other_chat = _message(1, "ёлка", chat_id=-200)
    unrelated = _message(6, "ёлка красивая")

    async def run():
        for event in (bare, missing, table, chair):
            await router.propagate_event("message", event)
        monkeypatch.setattr(feature, "_trees", JsonFileRepository(state_path))
        for event in (retry, other_chat, unrelated):
            await router.propagate_event("message", event)

    asyncio.run(run())
    bare_prompt, table_prompt, chair_prompt, retry_prompt, other_prompt = [
        call.args[0] for call in generate.await_args_list
    ]
    assert "без украшений" in bare_prompt == other_prompt
    assert '["стол"]' in table_prompt
    assert '["стол", "складной стул"]' in chair_prompt == retry_prompt
    assert "Что повесить" in missing.reply.await_args.args[0]
    chair.reply_photo.assert_not_awaited()
    chair.reply.return_value.edit_text.assert_awaited_once()
    assert retry.reply_photo.await_args.args[0].data == b"both"
    unrelated.reply.assert_not_awaited()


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

        async def record_second(_):
            delivered.append(2)

        monkeypatch.setattr(feature, "generate_gigachat_image", generate)
        first.reply_photo.side_effect = record_first
        second.reply_photo.side_effect = record_second
        first_task = asyncio.create_task(feature.draw_tree(first, "стол"))
        await first_started.wait()
        second_task = asyncio.create_task(feature.draw_tree(second, "шкаф"))
        await asyncio.sleep(0)
        assert repository.load() == {"-100": {"1": "стол", "2": "шкаф"}}
        assert len(prompts) == 1
        release_first.set()
        await asyncio.gather(first_task, second_task)

    asyncio.run(run())
    assert '["стол"]' in prompts[0]
    assert '["стол", "шкаф"]' in prompts[1]
    assert delivered == [1, 2]
