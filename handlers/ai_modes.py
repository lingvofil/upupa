"""Хэндлеры: Переключение AI-моделей и истории.

Вырезано из main.py (этап 3). Порядок регистрации сохранён —
см. handlers/__init__.py: порядок ROUTERS = порядок в старом main.py.
"""
from aiogram import Router

from aiogram import F, types
from aiogram.types import Message
from core.state import chat_settings
from core.upupa_utils import normalize_upupa_command
from infrastructure.ai.clients import gigachat_model
from AI.dialog.model_commands import (
    handle_switch_to_gigachat,
    handle_switch_to_gemini,
    handle_switch_to_groq,
    handle_which_model,
    handle_switch_to_history,
    handle_switch_to_openrouter,
    handle_switch_to_siliconflow,
)

router = Router(name="ai_modes")


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа статус ии")
async def ai_status(message: types.Message):
    import asyncio
    from core.settings import ADMIN_ID
    from infrastructure.ai import budget, routing
    if message.from_user and message.from_user.id == ADMIN_ID and not message.sender_chat:
        await message.reply(await asyncio.to_thread(budget.report) if routing.enabled()
                            else "Маршрутизация AI отключена", parse_mode=None)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа гигачат")
async def switch_to_gigachat(message: types.Message):
    await handle_switch_to_gigachat(message)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа гемини")
async def switch_to_gemini(message: types.Message):
    await handle_switch_to_gemini(message)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа грок")
async def switch_to_groq(message: types.Message):
    await handle_switch_to_groq(message)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа нушо")
async def cmd_switch_history(message: Message):
    await handle_switch_to_history(message)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа опен")
async def switch_to_openrouter(message: types.Message):
    await handle_switch_to_openrouter(message)


@router.message(lambda message: message.text and normalize_upupa_command(message.text) == "упупа силикон")
async def switch_to_siliconflow(message: types.Message):
    await handle_switch_to_siliconflow(message)


@router.message(F.text.lower() == "какая модель")
async def which_model(message: types.Message):
    chat_id = str(message.chat.id)
    active_model = chat_settings.get(chat_id, {}).get("active_model", "gemini")

    if active_model == "gigachat":
        model_name = gigachat_model.get_last_used_model(message.chat.id) or "неизвестно"
        await message.reply(f"🤖 Сейчас использую GigaChat: {model_name}")
        return

    await handle_which_model(message)

# ================== БЛОК 6.2: ПРОФИЛИ И ПАРОДИЯ ==================
