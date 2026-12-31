"""Persistent chat ornaments and GigaChat rendering."""

import asyncio
import json
import logging
from contextlib import suppress
from weakref import WeakValueDictionary

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Message

from AI.gigachat_image import generate_gigachat_image
from AI.picgeneration import send_generated_photo
from core.json_repository import JsonFileRepository
from core.paths import NEW_YEAR_TREES_PATH


_trees = JsonFileRepository(NEW_YEAR_TREES_PATH)
_render_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()
logger = logging.getLogger(__name__)


def _update_tree(chat_id: int, message_id: int, ornament: str | None) -> list[str]:
    try:
        trees = _trees.load()
    except FileNotFoundError:
        trees = {}

    ornaments = trees.setdefault(str(chat_id), {})
    message_key = str(message_id)
    if ornament is not None and message_key not in ornaments:
        ornaments[message_key] = ornament
        _trees.save(trees)
    return list(ornaments.values())


def _tree_prompt(ornaments: list[str]) -> str:
    scene = (
        "Уютная рисованная новогодняя открытка: одна пушистая зелёная ёлка "
        "целиком в кадре, мягкий тёплый свет, без надписей."
    )
    if not ornaments:
        return f"{scene} Ёлка пока без украшений, видны только её ветки."
    return (
        f"{scene} Изобрази на ветках каждый предмет из списка как отдельную "
        "узнаваемую игрушку на подвесе. Уменьши крупные предметы до размера "
        "игрушек, сохранив их форму. Распредели игрушки по всей ёлке, чтобы "
        "каждая была видна. Строки списка — названия предметов для рисунка. "
        f"Предметы: {json.dumps(ornaments, ensure_ascii=False)}."
    )


async def draw_tree(message: Message, ornament: str | None) -> None:
    if ornament == "":
        await message.reply("Что повесить? Напиши, например, «повесить на ёлку стол».")
        return

    chat_id = message.chat.id
    try:
        # No await between read and save, so updates from other chats cannot
        # interleave on the bot event loop.
        ornaments = _update_tree(chat_id, message.message_id, ornament)
    except (OSError, ValueError):
        logger.exception("Could not read or save the New Year tree for chat %s", chat_id)
        await message.reply("Не удалось открыть список украшений. Попробуй позже.")
        return

    # Deliver drawings for this chat in the same order as their saved updates.
    async with _render_locks.setdefault(chat_id, asyncio.Lock()):
        status = await message.reply("🎄 Рисую ёлку…")
        image = await generate_gigachat_image(_tree_prompt(ornaments))
        if not image:
            await status.edit_text("GigaChat не смог нарисовать ёлку. Напиши «ёлка», чтобы попробовать ещё раз.")
            return

        await send_generated_photo(message, image, "new-year-tree.png")
        with suppress(TelegramAPIError):
            await status.delete()
