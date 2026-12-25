"""Хэндлеры: СМС и ММС.

Вырезано из main.py (этап 3). Порядок регистрации сохранён —
см. handlers/__init__.py: порядок ROUTERS = порядок в старом main.py.
"""
import asyncio
import logging
import sqlite3

from aiogram import Router

from aiogram import types
from core.loader import bot
from core.state import chat_list, sms_disabled_chats
from features.sms_routes import SmsRoute, find_route
from features.sms_settings import (
    _get_numbered_chats,
    has_sms_media,
    process_disable_sms, process_enable_sms,
    process_send_sms, process_send_mms, process_sms_reply,
)

router = Router(name="sms")


async def _reject_channel_target(message: types.Message) -> bool:
    """Не даёт использовать межчатовые СМС/ММС для публикации в каналы."""
    command_text = message.text or message.caption or ""
    parts = command_text.split(maxsplit=2)
    if len(parts) < 2:
        return False

    try:
        chat_index = int(parts[1]) - 1
    except ValueError:
        return False

    filtered_chats = _get_numbered_chats(chat_list)
    if chat_index < 0 or chat_index >= len(filtered_chats):
        return False

    target_chat_id = filtered_chats[chat_index]["id"]
    return await _reject_channel(message, target_chat_id)


async def _reject_channel(message: types.Message, target_chat_id: int | str) -> bool:
    try:
        target_chat = await bot.get_chat(target_chat_id)
    except Exception as e:
        logging.warning("Не удалось проверить тип чата %s перед СМС/ММС: %s", target_chat_id, e)
        await message.reply("Не могу проверить тип адресата, поэтому СМС/ММС не отправляю.")
        return True

    if getattr(target_chat, "type", None) != "channel":
        return False

    await message.reply("В каналы СМС и ММС не отправляю.")
    return True


async def _match_sms_reply(message: types.Message) -> dict[str, SmsRoute] | bool:
    original = message.reply_to_message
    if not original or not original.from_user or not original.from_user.is_bot:
        return False
    if original.from_user.id != bot.id:
        return False
    if not (message.text or has_sms_media(message)):
        return False

    try:
        route = await asyncio.to_thread(find_route, message.chat.id, original.message_id)
    except sqlite3.Error:
        logging.exception("Не удалось прочитать адрес для ответа на СМС/ММС")
        return False
    return {"route": route} if route else False


@router.message(lambda message: message.text and message.text.lower() == "отключи смс")
async def disable_sms(message: types.Message):
    chat_id = str(message.chat.id)
    user_id = message.from_user.id
    response = await process_disable_sms(chat_id, user_id, bot)
    await message.reply(response)

@router.message(lambda message: message.text and message.text.lower() == "включи смс")
async def enable_sms(message: types.Message):
    chat_id = str(message.chat.id)
    user_id = message.from_user.id
    response = await process_enable_sms(chat_id, user_id, bot)
    await message.reply(response)

@router.message(lambda message: message.text and message.text.lower().startswith("смс "))
async def handle_send_sms(message: types.Message):
    chat_id = str(message.chat.id)
    if chat_id in sms_disabled_chats:
        await message.reply("СМС и ММС отключены в этом чате.")
        return
    if await _reject_channel_target(message):
        return
    await process_send_sms(message, chat_list, bot)

@router.message(lambda message: (message.text and message.text.lower().startswith("ммс ")) or 
                                 (message.caption and message.caption.lower().startswith("ммс ")))
async def handle_send_mms(message: types.Message):
    chat_id = str(message.chat.id)
    if chat_id in sms_disabled_chats:
        await message.reply("СМС и ММС отключены в этом чате.")
        return
    if await _reject_channel_target(message):
        return
    await process_send_mms(message, chat_list, bot)


@router.message(_match_sms_reply)
async def handle_sms_reply(message: types.Message, route: SmsRoute):
    if str(message.chat.id) in sms_disabled_chats:
        await message.reply("СМС и ММС отключены в этом чате.")
        return
    if str(route.chat_id) in sms_disabled_chats:
        await message.reply("В чате отправителя СМС и ММС отключены.")
        return
    if await _reject_channel(message, route.chat_id):
        return
    await process_sms_reply(message, route, chat_list, bot)

#@router.message(lambda message: message.text and message.text.lower().split(maxsplit=1)[0] == "чоговорят")
#async def handle_what_they_say(message: types.Message):
    #await process_what_they_say(message, chat_list, bot)

# ================== БЛОК 5.5: СТАТИСТИКА И ЛЕКСИКОН ==================
