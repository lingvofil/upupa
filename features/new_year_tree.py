"""Persistent chat ornaments and GigaChat rendering."""

import asyncio
import json
import logging
from contextlib import suppress
from weakref import WeakValueDictionary

from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import BufferedInputFile, Message

from AI.gigachat_image import generate_gigachat_image
from core.json_repository import JsonFileRepository
from core.paths import NEW_YEAR_TREES_PATH


_trees = JsonFileRepository(NEW_YEAR_TREES_PATH)
_render_locks: WeakValueDictionary[int, asyncio.Lock] = WeakValueDictionary()
logger = logging.getLogger(__name__)


def _read_tree(chat_id: int) -> tuple[dict, dict]:
    try:
        trees = _trees.load()
    except FileNotFoundError:
        trees = {}

    chat_key = str(chat_id)
    tree = trees.get(chat_key, {})
    if "ornaments" not in tree:
        # Older records consist only of the message-ID-to-ornament mapping.
        tree = {"ornaments": tree}
        trees[chat_key] = tree
    return trees, tree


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
        trees, tree = _read_tree(chat_id)
        ornaments = tree["ornaments"]
        message_key = str(message.message_id)
        if ornament is not None and message_key not in ornaments:
            ornaments[message_key] = ornament
            _trees.save(trees)
    except (OSError, ValueError):
        logger.exception("Could not read or save the New Year tree for chat %s", chat_id)
        await message.reply("Не удалось открыть список украшений. Попробуй позже.")
        return

    # Deliver drawings for this chat in the same order as their saved updates.
    async with _render_locks.setdefault(chat_id, asyncio.Lock()):
        if ornament is None:
            try:
                # Another command may have published a photo while we waited.
                _, current_tree = _read_tree(chat_id)
                photo_file_id = current_tree.get("photo_file_id")
                if photo_file_id:
                    await message.reply_photo(photo_file_id)
                    return
            except TelegramBadRequest:
                logger.warning("Could not reuse the New Year tree photo for chat %s", chat_id)
            except (OSError, ValueError):
                logger.exception("Could not read the New Year tree photo for chat %s", chat_id)

        status = await message.reply("🎄 Рисую ёлку…")
        image = await generate_gigachat_image(_tree_prompt(list(ornaments.values())))
        if not image:
            if ornament is None:
                await status.edit_text("GigaChat не смог нарисовать ёлку. Напиши «ёлка», чтобы попробовать ещё раз.")
            else:
                await status.edit_text("GigaChat не смог перерисовать ёлку. Украшение сохранено для следующей перерисовки.")
            return

        try:
            sent = await message.reply_photo(BufferedInputFile(image, filename="new-year-tree.png"))
        except TelegramAPIError:
            logger.exception("Could not send the New Year tree photo for chat %s", chat_id)
            await status.edit_text("Не удалось отправить картинку ёлки.")
            return

        if sent.photo:
            try:
                # Keep ornaments saved by commands that arrived during rendering.
                trees, tree = _read_tree(chat_id)
                tree["photo_file_id"] = sent.photo[-1].file_id
                _trees.save(trees)
            except (OSError, ValueError):
                logger.exception("Could not save the New Year tree photo for chat %s", chat_id)

        with suppress(TelegramAPIError):
            await status.delete()
