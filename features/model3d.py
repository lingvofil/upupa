"""Shared Telegram entry point for native and agent 3D generation."""
from __future__ import annotations

import logging
import re

from aiogram.types import BufferedInputFile

from core.inflight import single_flight
from infrastructure.ai.execution import ai_feature
from infrastructure.ai.gigachat_3d import generate_model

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
    try:
        model = await generate_model(prompt)
        await message.reply_document(
            BufferedInputFile(model.data, filename="upupa-model.fbx"),
            caption="3D-модель · FBX. Открывается, например, в Blender.",
            parse_mode=None,
        )
    except Exception as exc:
        logger.warning("[model3d] generation/delivery failed type=%s", type(exc).__name__)
        await status.edit_text("Не удалось создать или отправить 3D-модель. Попробуй позже.")
        return
    try:
        await status.delete()
    except Exception:
        pass
