"""Хэндлеры: Генерация и редактирование картинок.

Вырезано из main.py (этап 3). Порядок регистрации сохранён —
см. handlers/__init__.py: порядок ROUTERS = порядок в старом main.py.
"""
from aiogram import Router

from aiogram import types
from core.inflight import single_flight
from core.settings import BLOCKED_USERS
from infrastructure.ai.execution import ai_feature
from AI.adddescribe import (
    handle_add_text_command
)
import AI.picgeneration as picgeneration
from AI.gigachat_image import install_into_picgeneration
from AI.media_execution import install_into_picgeneration as install_media_execution
from AI.pun_generation import install_into_picgeneration as install_pun_generation
from AI.redraw_childlike import install_into_picgeneration as install_redraw_childlike

# Заменяем недоступную Kandinsky/FusionBrain-ступень на GigaChat-2 text2image.
# Сохраняем остальной waterfall и публичные имена функций для совместимости.
install_into_picgeneration(picgeneration)
# Все дорогие image provider calls теперь проходят через общий AI governor.
install_media_execution(picgeneration)
# Заменяем старый single-shot `скаламбурь` на генерацию пачки кандидатов
# с проверкой пересечения слов и долговременной защитой от повторов.
install_pun_generation(picgeneration)
# Для `перерисуй` ставим строгий режим корявого детского рисунка и не даём
# Pollinations отрезать стилевую часть длинного prompt.
install_redraw_childlike(picgeneration)

from AI.picgeneration import (
    handle_pun_image_command,
    handle_image_generation_command,
    handle_redraw_command,
    handle_mugshot_command,
    handle_edit_command,
    handle_kandinsky_generation_command,
    handle_nvidia_command
)

router = Router(name="ai_generation")

IMAGE_BUSY_TEXT = "Твою прошлую картинку ещё рисую, дождись её."


@router.message(
    lambda message: (
        (
            (message.photo and message.caption and "отредактируй" in message.caption.lower()) or
            (message.document and message.caption and "отредактируй" in message.caption.lower()) or
            (message.text and "отредактируй" in message.text.lower() and message.reply_to_message and 
            (message.reply_to_message.photo or message.reply_to_message.document))
        ) and message.from_user.id not in BLOCKED_USERS
    )
)
@ai_feature("редактировать картинку")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def edit_image(message: types.Message):
    await handle_edit_command(message)

@router.message(
    lambda message: (
        message.from_user.id not in BLOCKED_USERS and
        message.text and (
            message.text.lower().startswith("нарисуй") or
            (message.text.lower().strip() == "нарисуй" and message.reply_to_message)
        )
    )
)
@ai_feature("нарисуй")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def generate_image(message: types.Message):
    await handle_image_generation_command(message)
    
@router.message(
    lambda message: (
        message.from_user.id not in BLOCKED_USERS and
        message.text and (
            message.text.lower().startswith("сгенерируй") or
            (message.text.lower().strip() == "сгенерируй" and message.reply_to_message)
        )
    )
)
@ai_feature("нарисуй: GigaChat")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def generate_image_gigachat(message: types.Message):
    await handle_kandinsky_generation_command(message)

@router.message(
    lambda message: (
        (
            (message.photo and message.caption and "перерисуй" in message.caption.lower()) or
            (message.document and message.caption and "перерисуй" in message.caption.lower()) or
            (message.text and "перерисуй" in message.text.lower() and message.reply_to_message and 
            (message.reply_to_message.photo or message.reply_to_message.document))
        ) and message.from_user.id not in BLOCKED_USERS
    )
)
@ai_feature("перерисуй")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def redraw_image(message: types.Message):
    await handle_redraw_command(message)

@router.message(
    lambda message: (
        (
            (message.photo and message.caption and "магшот" in message.caption.lower()) or
            (message.document and message.caption and "магшот" in message.caption.lower()) or
            (message.sticker and message.caption and "магшот" in message.caption.lower()) or
            (
                message.text and "магшот" in message.text.lower() and message.reply_to_message and
                (
                    message.reply_to_message.photo or
                    (message.reply_to_message.document and message.reply_to_message.document.mime_type and message.reply_to_message.document.mime_type.startswith("image/")) or
                    (
                        message.reply_to_message.sticker and
                        not message.reply_to_message.sticker.is_animated and
                        not message.reply_to_message.sticker.is_video
                    )
                )
            )
        ) and message.from_user.id not in BLOCKED_USERS
    )
)
@ai_feature("магшот")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def mugshot_image(message: types.Message):
    await handle_mugshot_command(message)

@router.message(
    lambda message: (
        (
            (message.photo and message.caption and "нвидиа" in message.caption.lower()) or
            (message.document and message.caption and "нвидиа" in message.caption.lower()) or
            (message.text and "нвидиа" in message.text.lower() and message.reply_to_message and 
            (
                message.reply_to_message.photo or 
                message.reply_to_message.document or
                (message.reply_to_message.sticker and 
                 not message.reply_to_message.sticker.is_animated and 
                 not message.reply_to_message.sticker.is_video)
            ))
        ) and message.from_user.id not in BLOCKED_USERS
    )
)
@ai_feature("нарисуй: NVIDIA")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def nvidia_image(message: types.Message):
    await handle_nvidia_command(message)

@router.message(
    lambda message: message.text and 
    message.text.lower().strip() == "скаламбурь" and 
    message.from_user.id not in BLOCKED_USERS
)
@ai_feature("скаламбурь")
@single_flight("image", per="user", busy_text=IMAGE_BUSY_TEXT)
async def generate_pun_with_image(message: types.Message):
    await handle_pun_image_command(message)
    
@router.message(
    lambda message: (
        ((message.photo or (message.document and (message.document.mime_type or "").startswith("image/")))
         and message.caption and "добавь" in message.caption.lower()) or
        (message.text and "добавь" in message.text.lower() and message.reply_to_message and (message.reply_to_message.photo or message.reply_to_message.document))
    ) and message.from_user.id not in BLOCKED_USERS
)
@ai_feature("текст на картинку")
async def add_text_to_image(message: types.Message):
    await handle_add_text_command(message)


# 3D is independent of the image waterfall and shares its media governor.
from features.model3d import model_prompt, send_model


@router.message(lambda message: message.from_user is not None
                and not getattr(message, "sender_chat", None)
                and message.from_user.id not in BLOCKED_USERS
                and model_prompt(message.text) is not None)
async def generate_model_command(message: types.Message):
    await send_model(message, model_prompt(message.text) or "")
