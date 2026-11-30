"""Shared Telegram entry point for native and agent 3D generation."""
from __future__ import annotations

import asyncio
import logging
import re

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from core.inflight import single_flight
from infrastructure.ai.execution import ai_feature
from infrastructure.ai.gigachat_3d import Model3DError, generate_model

logger = logging.getLogger(__name__)
_COMMAND = re.compile(r"^\s*(?:упупа[\s,!:]+)?модель(?:\s+([\s\S]*))?\s*$", re.I)


def model_prompt(text: str | None) -> str | None:
    match = _COMMAND.fullmatch(text or "")
    return (match.group(1) or "").strip() if match else None


@ai_feature("модель: 3D")
@single_flight("model3d", per="chat", busy_text="В этом чате уже строится 3D-модель.")
async def send_model(message, prompt: str) -> None:
    prompt = prompt.strip()
    if not prompt or len(prompt) > 500:
        await message.reply("Формат: модель <описание до 500 символов>")
        return
    status = await message.reply("🧊 Создаю 3D-модель…")
    stage = "generation"
    try:
        model = await generate_model(prompt)
        stage = "viewer_publication"
        from games.model3d_webapp import STORE, viewer_link

        token = await asyncio.to_thread(STORE.save, model.data, message.chat.id, message.from_user.id)
        markup = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="🧊 Открыть 3D-модель", url=viewer_link(token))
        ]])
    except Exception as exc:
        detail = str(exc) if isinstance(exc, Model3DError) else type(exc).__name__
        logger.warning("[model3d] stage=%s error=%s", stage, detail)
        if isinstance(exc, Model3DError) and "TLS certificate" in detail:
            notice = "Не удалось подключиться к GigaChat: ошибка сертификата TLS. Сообщи администратору."
        elif stage == "viewer_publication":
            notice = "3D-модель создана, но миниапп не смог её сохранить. Попробуй позже."
        else:
            notice = "Не удалось создать 3D-модель. Подробности записаны в журнал."
        await status.edit_text(notice)
        return
    await status.edit_text("3D-модель готова. Ссылка действует 7 дней.", reply_markup=markup)
