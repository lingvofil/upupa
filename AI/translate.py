# === AI/translate.py — команда "переведи" ===
#
# Текст после команды или из сообщения, на которое ответили:
#   "переведи"            — иностранный текст -> русский,
#                           русский текст -> блатной жаргон (феня)
#   "переведи на [язык]"  — перевод на указанный язык; выдуманные языки
#                           ("собачий", "орочий") имитируются звукоподражанием

import logging
import re

from aiogram import types

from AI.dialog.generation import generate_simple_response
from infrastructure.ai.execution import ai_feature
from core.loader import bot

# Порог: если кириллицы больше, чем латиницы — считаем текст русским
_CYRILLIC_RE = re.compile(r"[а-яё]", re.IGNORECASE)
_LATIN_RE = re.compile(r"[a-z]", re.IGNORECASE)
_COMMAND_RE = re.compile(r"^\s*переведи(?=$|[\s:])\s*:?\s*", re.IGNORECASE)
_TARGET_RE = re.compile(r"^на\s+", re.IGNORECASE)

PROMPT_TO_RUSSIAN = (
    "Переведи следующий текст на русский язык. "
    "В ответе только перевод, без пояснений и вступлений.\n\nТекст: {text}"
)

PROMPT_TO_FENYA = (
    "Переведи следующий текст на блатной жаргон (феня, тюремно-криминальный сленг). "
    "Сохрани смысл, но перескажи так, как сказал бы матёрый уголовник с богатым словарным запасом фени. "
    "В ответе только перевод, без пояснений и вступлений.\n\nТекст: {text}"
)

PROMPT_TO_LANGUAGE = (
    "Переведи следующий текст на язык: «{language}».\n"
    "Если это реальный язык — сделай точный перевод на него.\n"
    "Если такого языка не существует (выдуманный или шуточный, например «собачий», «кошачий», «орочий») — "
    "сымитируй его максимально правдоподобно: используй звукоподражания, характерные звуки и выдуманные слова, "
    "чтобы результат выглядел как настоящий текст на этом языке "
    "(например, на собачьем языке это будет гавканье: гав-гав, вуф, р-р-р).\n"
    "В ответе только перевод, без пояснений и вступлений.\n\nТекст: {text}"
)


def is_translate_command(text: str | None) -> bool:
    return bool(_COMMAND_RE.match(text or ""))


def _looks_russian(text: str) -> bool:
    return len(_CYRILLIC_RE.findall(text)) > len(_LATIN_RE.findall(text))


@ai_feature("переведи")
async def process_translate_command(message: types.Message) -> None:
    source_text = _COMMAND_RE.sub("", message.text or "", count=1).strip()
    reply = message.reply_to_message
    reply_text = (reply.text or reply.caption) if reply else None
    target_language = None

    target_prefix = _TARGET_RE.match(source_text)
    if target_prefix:
        language, separator, inline_text = source_text[target_prefix.end():].partition(":")
        if language.strip() and separator and inline_text.strip():
            target_language = language.strip()
            source_text = inline_text.strip()
        elif not separator and reply_text:
            target_language = language.strip()
            source_text = reply_text
    elif not source_text:
        source_text = reply_text

    if not source_text:
        await message.reply("Напиши текст после «переведи» или ответь этой командой на сообщение с текстом.")
        return

    await bot.send_chat_action(chat_id=message.chat.id, action="typing")

    if target_language:
        prompt = PROMPT_TO_LANGUAGE.format(language=target_language, text=source_text)
    elif _looks_russian(source_text):
        prompt = PROMPT_TO_FENYA.format(text=source_text)
    else:
        prompt = PROMPT_TO_RUSSIAN.format(text=source_text)

    try:
        response_text = await generate_simple_response(prompt, str(message.chat.id))
        await message.reply(response_text)
    except Exception as e:
        logging.error(f"process_translate_command: {e}", exc_info=True)
        await message.reply("Переводчик сломался, попробуй ещё раз.")
