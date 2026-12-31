#adddescribe.py

import logging
import random
import asyncio
from PIL import UnidentifiedImageError
from services.image_caption import CaptionTooLong, overlay_text_on_image
from aiogram import types
from aiogram.types import BufferedInputFile

from core.loader import bot
from core.state import chat_settings
from infrastructure.ai.clients import model, gigachat_model, groq_ai
from infrastructure.media_io import download_telegram_bytes
from prompts import PROMPT_DESCRIBE, SPECIAL_PROMPT, actions

def get_active_model(chat_id: str) -> str:
    """Возвращает активную модель для чата"""
    settings = chat_settings.get(str(chat_id), {})
    active_model = settings.get("active_model", "gemini")
    
    # Режим истории не подходит для анализа изображений
    if active_model == "history":
        active_model = "gemini"
    
    return active_model

# =============================================================================
# НОВАЯ ФУНКЦИЯ-ОБРАБОТЧИК
# =============================================================================
async def handle_add_text_command(message: types.Message):
    """
    Полностью обрабатывает команду "добавь": находит фото, генерирует текст
    или использует пользовательский текст, накладывает его на изображение,
    отправляет результат и обрабатывает ошибки.
    """
    try:
        await bot.send_chat_action(chat_id=message.chat.id, action=random.choice(actions))

        photo = await get_photo_from_message(message)
        if not photo:
            await message.reply("Изображение для обработки не найдено.")
            return

        # Извлекаем пользовательский текст
        user_text = extract_user_text(message)
        
        image_bytes = await download_telegram_image(bot, photo)
        
        # Если есть пользовательский текст, используем его, иначе генерируем
        if user_text:
            logging.info("[add_text] custom caption")
            generated_text = user_text
        else:
            logging.info("Генерируем текст через AI")
            try:
                generated_text = await process_image(image_bytes, message.chat.id)
            except UnidentifiedImageError:
                raise
            except Exception as exc:
                logging.warning("[add_text] vision failed: %s", type(exc).__name__)
                await message.reply("Не смог придумать подпись. Напиши «добавь» и свой текст в ответ на фото.")
                return

        modified_image = await asyncio.to_thread(
            overlay_text_on_image,
            image_bytes,
            generated_text,
        )
        photo_file = BufferedInputFile(modified_image, filename="modified_image.jpg")
        await message.reply_photo(photo_file)
        logging.info("[add_text] sent mode=%s", "custom" if user_text else "vision")

    except CaptionTooLong:
        await message.reply("Подпись не помещается на картинку. Сократи текст и попробуй снова.")
    except UnidentifiedImageError:
        await message.reply("Не удалось открыть изображение. Пришли фото или файл JPEG, PNG или WebP.")
    except Exception as e:
        logging.error("Ошибка в handle_add_text_command: %s", type(e).__name__, exc_info=True)
        await message.reply("Произошла непредвиденная ошибка при обработке изображения.")

def extract_user_text(message: types.Message) -> str | None:
    """
    Извлекает текст после команды "добавь".
    Возвращает None, если текст не найден.
    """
    try:
        # Случай 1: текст в caption (фото с подписью)
        if message.caption:
            text = message.caption.lower()
            if "добавь" in text:
                idx = text.find("добавь")
                user_text = message.caption[idx + 6:].strip()
                return user_text if user_text else None
        
        # Случай 2: текст в message.text (ответ на фото)
        elif message.text:
            text = message.text.lower()
            if "добавь" in text:
                idx = text.find("добавь")
                user_text = message.text[idx + 6:].strip()
                return user_text if user_text else None
        
        return None
        
    except Exception as e:
        logging.error(f"Ошибка в extract_user_text: {e}", exc_info=True)
        return None

# =============================================================================
# ФУНКЦИИ ДЛЯ КОМАНДЫ "ОПИШИ"
# =============================================================================
async def process_image_description(bot, message: types.Message) -> tuple[bool, str]:
    """
    Основная функция для обработки команды "опиши"
    """
    try:
        await bot.send_chat_action(chat_id=message.chat.id, action=random.choice(actions))
        
        photo = await get_photo_from_message(message)
        if not photo:
            return False, "Изображение для описания не найдено."
        
        image_data = await download_image(bot, photo.file_id)
        if not image_data:
            return False, "Не удалось загрузить изображение."
        
        success, description = await generate_image_description(image_data, message.chat.id)
        
        if success:
            return True, description
        else:
            return False, description
            
    except Exception as e:
        logging.error(f"Ошибка в process_image_description: {e}", exc_info=True)
        return False, "Произошла ошибка при обработке изображения."

async def download_image(bot, file_id: str) -> bytes | None:
    """
    Загружает изображение по file_id через Bot API без ручной сборки URL.
    """
    try:
        return await download_telegram_bytes(bot, file_id)
    except Exception as e:
        logging.error(f"Ошибка в download_image: {e}", exc_info=True)
        return None

async def generate_image_description(image_data: bytes, chat_id: int) -> tuple[bool, str]:
    """
    Генерирует описание изображения с помощью AI модели с поддержкой разных моделей
    """
    try:
        active_model = get_active_model(str(chat_id))
        logging.info(f"generate_image_description: используется модель {active_model}")
        
        from infrastructure.ai import routing
        if routing.enabled():
            from infrastructure.ai.media_routes import analyze
            return True, await asyncio.to_thread(analyze, image_data, "image/jpeg", PROMPT_DESCRIBE)
        if active_model == "groq":
            logging.info("Используем Groq Qwen для описания изображения")
            description = await asyncio.to_thread(
                lambda: groq_ai.analyze_image(image_data, PROMPT_DESCRIBE)
            )
        elif active_model == "gigachat":
            logging.info("Используем GigaChat для описания изображения")
            response = await asyncio.to_thread(gigachat_model.analyze_image, image_data, PROMPT_DESCRIBE, 384)
            description = response.text
        else:  # gemini
            logging.info("Используем Gemini для описания изображения")
            response = await asyncio.to_thread(lambda: model.generate_content([
                PROMPT_DESCRIBE,
                {"mime_type": "image/jpeg", "data": image_data}
            ], chat_id=chat_id))
            description = response.text
        
        logging.info(f"Сгенерированное описание: {description}")
        return True, description
        
    except Exception as e:
        logging.error(f"Ошибка генерации описания: {e}", exc_info=True)
        return False, f"Ошибка генерации описания: {str(e)}"

async def extract_image_info(message: types.Message) -> str | None:
    """
    Извлекает информацию об изображении из сообщения
    """
    try:
        if message.photo:
            photo = message.photo[-1]
            return photo.file_id
        elif message.reply_to_message:
            if message.reply_to_message.photo:
                photo = message.reply_to_message.photo[-1]
                return photo.file_id
            elif message.reply_to_message.document:
                doc = message.reply_to_message.document
                if doc.mime_type and doc.mime_type.startswith('image/'):
                    return doc.file_id
        return None
        
    except Exception as e:
        logging.error(f"Ошибка в extract_image_info: {e}", exc_info=True)
        return None

# =============================================================================
# ОБЩИЕ ФУНКЦИИ (используются и для "добавь" и для "опиши")
# =============================================================================
async def get_photo_from_message(message: types.Message):
    if message.document and (message.document.mime_type or "").startswith("image/"):
        return message.document
    if message.photo:
        return message.photo[-1]
    elif message.reply_to_message and (message.reply_to_message.photo or message.reply_to_message.document):
        if message.reply_to_message.photo:
            return message.reply_to_message.photo[-1]
        return message.reply_to_message.document
    return None

async def download_telegram_image(bot, photo):
    return await download_telegram_bytes(bot, photo.file_id)

async def process_image(image_bytes: bytes, chat_id: int) -> str:
    """
    Обрабатывает изображение и генерирует текст для команды "добавь" с поддержкой разных моделей
    """
    try:
        active_model = get_active_model(str(chat_id))
        logging.info(f"process_image: используется модель {active_model}")
        
        from infrastructure.ai import routing
        if routing.enabled():
            from infrastructure.ai.media_routes import analyze
            return await asyncio.to_thread(analyze, image_bytes, "image/jpeg", SPECIAL_PROMPT, caption=True)
        if active_model == "groq":
            logging.info("Используем Groq Qwen для генерации текста")
            generated_text = await asyncio.to_thread(
                lambda: groq_ai.analyze_image(image_bytes, SPECIAL_PROMPT)
            )
        elif active_model == "gigachat":
            logging.info("Используем GigaChat для генерации текста")
            from infrastructure.ai.media_routes import GIGACHAT_CAPTION
            response = await asyncio.to_thread(gigachat_model.analyze_image, image_bytes, GIGACHAT_CAPTION, 160)
            generated_text = response.text
        else:  # gemini
            logging.info("Используем Gemini для генерации текста")
            response = await asyncio.to_thread(lambda: model.generate_content([
                SPECIAL_PROMPT,
                {"mime_type": "image/jpeg", "data": image_bytes}
            ], chat_id=chat_id))
            generated_text = response.text
        
        logging.info(f"Сгенерированный текст: {generated_text}")
        return generated_text
        
    except Exception as e:
        logging.error("Ошибка обработки изображения: %s", type(e).__name__)
        raise
