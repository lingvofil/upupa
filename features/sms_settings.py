import asyncio
import os
import logging
import re
import sqlite3
from collections import deque
from datetime import datetime, timedelta
from aiogram import Bot, types

from core.json_repository import JsonFileRepository, JsonRepository
from core.history_store import get_history_repository
from core.paths import SMS_DISABLED_CHATS_PATH, USER_MESSAGES_LOG_PATH
from core.settings import SPECIAL_CHAT_ID
from core.state import sms_disabled_chats
from features.sms_routes import SmsRoute, remember_delivery

LOG_FILE = str(USER_MESSAGES_LOG_PATH)

LOG_START_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")
TELEGRAM_MESSAGE_LIMIT = 4096
TELEGRAM_REPLY_SAFE_LIMIT = TELEGRAM_MESSAGE_LIMIT - 96

USER_LOG_LINE_RE = re.compile(
    r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[T ][^\n]*?)"
    r"\s+-\s+Chat\s+(?P<chat_id>-?\d+)\b"
    r"(?:\s+\(.*?\))?"
    r"\s+-\s+User(?:\s+\S+)?"
    r"(?:\s+\((?P<username>.*?)\))?"
    r"(?:\s+\[(?P<full_name>.*?)\])?"
    r":\s*(?P<text>.*)\Z",
    re.DOTALL,
)


def _get_numbered_chats(chat_list: list) -> list:
    """Возвращает список чатов с той же фильтрацией и сортировкой, что и команда "где сидишь"."""
    filtered_chats = [chat for chat in chat_list if chat.get("title")]
    filtered_chats.sort(key=lambda chat: 0 if chat["id"] == SPECIAL_CHAT_ID else 1)
    return filtered_chats


def _parse_user_log_line(line: str):
    """Парсит строку user_messages.log и возвращает данные сообщения или None."""
    match = USER_LOG_LINE_RE.match(line.rstrip("\n"))
    if not match:
        return None

    return match.groupdict()


def _iter_user_log_records(file):
    """Возвращает логические записи лога, склеивая многострочные сообщения."""
    current_record = None

    for line in file:
        if LOG_START_RE.match(line):
            if current_record is not None:
                yield current_record
            current_record = line
        elif current_record is not None:
            current_record += line

    if current_record is not None:
        yield current_record


def _fit_recent_messages_to_telegram_limit(messages, max_length: int = TELEGRAM_REPLY_SAFE_LIMIT) -> list[str]:
    """Обрезает вывод под лимит Telegram, сохраняя самые последние сообщения."""
    fitted_messages = deque()
    current_length = 0

    for message in reversed(messages):
        separator_length = 1 if fitted_messages else 0
        available_length = max_length - current_length - separator_length
        if available_length <= 0:
            break

        if len(message) <= available_length:
            fitted_messages.appendleft(message)
            current_length += len(message) + separator_length
            continue

        if available_length > 1:
            fitted_messages.appendleft("…" + message[-(available_length - 1):])
        break

    return list(fitted_messages)


def _format_log_time(timestamp: str) -> str:
    try:
        return (datetime.fromisoformat(timestamp) + timedelta(hours=1)).strftime("%H:%M")
    except ValueError:
        return timestamp


def _format_log_author(username: str, full_name: str) -> str:
    if full_name and full_name != "NoName":
        return full_name
    if username and username != "NoUsername":
        return username
    return "Аноним"


def _parse_chat_index(raw_index: str) -> int:
    return int(raw_index.strip().lstrip("#")) - 1


async def _notify_peeked_chat(message: types.Message, target_chat_id: str, source_chat_title: str, bot: Bot | None):
    if bot is None or str(message.chat.id) == target_chat_id:
        return

    notification = (
        f"за вами подсматривают крысы из {source_chat_title}, "
        "вы тоже можете подсмотреть с помощью команды «чоговорят #чата»"
    )

    try:
        await bot.send_message(target_chat_id, notification)
    except Exception as e:
        logging.error(f"Ошибка при отправке уведомления о подсматривании в чат {target_chat_id}: {e}")


async def process_what_they_say(message: types.Message, chat_list: list, bot: Bot | None = None):
    """Отправляет последние 10 сохранённых сообщений из чата по номеру из команды "чоговорят"."""
    command_text = message.text or ""
    parts = command_text.split(maxsplit=1)

    if str(message.chat.id) in sms_disabled_chats:
        await message.reply("СМС/ММС отключены в этом чате, чоговорят тоже нельзя.")
        return

    if len(parts) < 2:
        await message.reply("Укажи номер чата: чоговорят <номер чата>")
        return

    try:
        chat_index = _parse_chat_index(parts[1])
    except ValueError:
        await message.reply("Неверный формат, дурачок. Используй: чоговорят <номер чата>")
        return

    filtered_chats = _get_numbered_chats(chat_list)
    if chat_index < 0 or chat_index >= len(filtered_chats):
        await message.reply("Чат с таким номером не найден, иди нахуй")
        return

    target_chat = filtered_chats[chat_index]
    target_chat_id = str(target_chat["id"])

    if target_chat_id in sms_disabled_chats:
        await message.reply("В этом чате СМС/ММС отключены, подсматривать туда тоже нельзя.")
        return

    recent_messages = deque(maxlen=10)

    repository = get_history_repository(LOG_FILE)
    if repository is None and not os.path.exists(LOG_FILE):
        await message.reply("Пока нечего рассказать: лог сообщений пуст.")
        return

    try:
        if repository is not None:
            def collect():
                latest = []
                def visit(row):
                    text = row["text"].strip().replace("\n", " / ")
                    formatted = (f"{_format_log_time(row['timestamp'])} "
                                 f"{_format_log_author(row['username'], row['full_name'])}: {text}")
                    if not latest or latest[-1] != formatted:
                        latest.append(formatted)
                    return len(latest) < 10
                repository.scan(target_chat_id, visit, descending=True, nonempty=True)
                return list(reversed(latest))
            recent_messages.extend(await asyncio.to_thread(collect))
        else:
            with open(LOG_FILE, "r", encoding="utf-8") as file:
                for record in _iter_user_log_records(file):
                    parsed = _parse_user_log_line(record)
                    if not parsed:
                        logging.warning(f"Не удалось распарсить запись лога:\n{record}")
                        continue
                    if parsed["chat_id"] != target_chat_id:
                        continue

                    text = parsed["text"].strip().replace("\n", " / ")
                    if not text:
                        continue

                    formatted_message = (
                        f"{_format_log_time(parsed['timestamp'])} "
                        f"{_format_log_author(parsed['username'], parsed['full_name'])}: {text}"
                    )
                    if recent_messages and recent_messages[-1] == formatted_message:
                        continue
                    recent_messages.append(formatted_message)
    except Exception as e:
        logging.error(f"Ошибка при чтении последних сообщений чата {target_chat_id}: {e}")
        await message.reply("Не удалось прочитать сообщения. Возможно, я хуисос")
        return

    if not recent_messages:
        await message.reply(f"В чате {target_chat.get('title', target_chat_id)} пока нет сохранённых сообщений.")
        return

    await _notify_peeked_chat(message, target_chat_id, message.chat.title or "Неизвестный чат", bot)
    fitted_messages = _fit_recent_messages_to_telegram_limit(recent_messages)
    await message.reply("\n".join(fitted_messages))


def _sms_disabled_repository() -> JsonFileRepository:
    return JsonFileRepository(SMS_DISABLED_CHATS_PATH)


def load_sms_disabled_chats(repository: JsonRepository | None = None):
    """Загрузить список отключённых чатов, сохраняя identity shared set."""
    repo = repository or _sms_disabled_repository()
    try:
        data = repo.load()
    except FileNotFoundError:
        sms_disabled_chats.clear()
        return
    except Exception as e:
        logging.error(f"Ошибка при загрузке списка отключённых смс: {e}")
        sms_disabled_chats.clear()
        return

    if isinstance(data, list):
        sms_disabled_chats.clear()
        sms_disabled_chats.update(data)
        logging.info(f"Загружено {len(sms_disabled_chats)} чатов с отключёнными смс.")
    else:
        sms_disabled_chats.clear()
        logging.warning(
            f"Файл {SMS_DISABLED_CHATS_PATH} содержит не список, а {type(data)}. Настройки сброшены."
        )


def save_sms_disabled_chats(repository: JsonRepository | None = None):
    repo = repository or _sms_disabled_repository()
    try:
        repo.save(list(sms_disabled_chats))
        logging.info("Список чатов с отключёнными смс сохранён.")
    except Exception as e:
        logging.error(f"Ошибка при сохранении списка отключённых смс: {e}")


async def process_disable_sms(chat_id, user_id, bot):
    chat_member = await bot.get_chat_member(chat_id, user_id)
    is_admin = chat_member.status in ["administrator", "creator"]
    is_superuser = user_id == 126386976

    if not (is_admin or is_superuser):
        return "Ты не админ и не бог, иди нахуй."

    chat_id_str = str(chat_id)
    if chat_id_str in sms_disabled_chats:
        return "СМС и ММС уже отключены в этом чате."

    sms_disabled_chats.add(chat_id_str)
    await asyncio.to_thread(save_sms_disabled_chats)
    return "Теперь я не принимаю и не отправляю смс и ммс в этом чате."


async def process_enable_sms(chat_id, user_id, bot):
    chat_member = await bot.get_chat_member(chat_id, user_id)
    if chat_member.status not in ["administrator", "creator"]:
        return "Ты не админ, иди нахуй."

    chat_id_str = str(chat_id)
    if chat_id_str in sms_disabled_chats:
        sms_disabled_chats.remove(chat_id_str)
        await asyncio.to_thread(save_sms_disabled_chats)
        return "Теперь я снова принимаю и отправляю смс и ммс в этом чате."
    return "СМС и ММС уже разрешены в этом чате."


async def process_send_sms(message: types.Message, chat_list: list, bot: Bot):
    is_reply = message.reply_to_message is not None

    command_text = message.text or message.caption
    if not command_text:
        logging.warning("process_send_sms вызван без command_text")
        return

    parts = command_text.split(maxsplit=2)

    text_message = None
    if len(parts) > 2:
        text_message = parts[2]
    elif is_reply:
        text_message = message.reply_to_message.text or message.reply_to_message.caption or "(без текста)"

    if text_message is None:
        if len(parts) < 2:
            await message.reply("эээ далбаеб: смс <номер чата> <текст> (или ответь на сообщение)")
            return
        text_message = "(без текста)"

    try:
        if len(parts) < 2:
            await message.reply("эээ далбаеб: смс <номер чата> <текст>")
            return

        chat_index = int(parts[1]) - 1
        filtered_chats = _get_numbered_chats(chat_list)

        if chat_index < 0 or chat_index >= len(filtered_chats):
            await message.reply("Чат с таким номером не найден, иди нахуй")
            return

        target_chat_id = str(filtered_chats[chat_index]["id"])
        if target_chat_id in sms_disabled_chats:
            await message.reply("Это хуесосы-бирюки, не принимают СМС, блядь")
            return

        formatted = _format_delivery(message, filtered_chats, text_message, media=False)
        delivered = await bot.send_message(target_chat_id, formatted)
        await _remember_delivery(delivered, message)
        await message.reply(f"Песьмо отправлено в чат {filtered_chats[chat_index]['title']}!")

    except ValueError:
        await message.reply("Неверный формат, дурачок. Используй: смс <номер чата> <текст>")
    except Exception as e:
        logging.error(f"Ошибка при отправке сообщения в чат: {e}")
        await message.reply("Не удалось отправить сообщение. Возможно, я хуисос")


async def process_send_mms(message: types.Message, chat_list_param: list, bot: Bot):
    chat_list = chat_list_param

    is_reply = message.reply_to_message is not None

    command_text = message.text or message.caption
    parts = command_text.split(maxsplit=2)

    if len(parts) < 2:
        await message.reply("эээ далбаеб: ммс <номер чата> (и прикрепи медиафайл)")
        return

    try:
        chat_index = int(parts[1]) - 1

        filtered_chats = _get_numbered_chats(chat_list)

        if chat_index < 0 or chat_index >= len(filtered_chats):
            await message.reply("Чат с таким номером не найден, иди нахуй")
            return

        target_chat_id = str(filtered_chats[chat_index]["id"])

        if target_chat_id in sms_disabled_chats:
            await message.reply("Это хуесосы-бирюки, не принимают ММС, блядь")
            return

        user_text = parts[2] if len(parts) > 2 else ""
        caption = _format_delivery(message, filtered_chats, user_text, media=True)
        message_to_forward = message.reply_to_message if is_reply else message
        delivered = await _send_media(bot, target_chat_id, message_to_forward, caption)

        if delivered is not None:
            await _remember_delivery(delivered, message)
            await message.reply(f"Аткрытка отправлена в чат {filtered_chats[chat_index]['title']}!")
        else:
            await message.reply("Ошибка блядь: не удалось найти медиа для отправки.")

    except ValueError:
        await message.reply("Неверный формат, дурачок. Используй: ммс <номер чата> (и прикрепи медиафайл)")
    except Exception as e:
        logging.error(f"Ошибка при отправке аткрытки в чат: {e}")
        await message.reply("Не удалось отправить медиа. Возможно, я хуисос")


_CAPTIONED_MEDIA = ("photo", "video", "animation", "audio", "voice", "document")
_UNCAPTIONED_MEDIA = ("video_note", "sticker")


def has_sms_media(message: types.Message) -> bool:
    return any(getattr(message, kind) for kind in (*_CAPTIONED_MEDIA, *_UNCAPTIONED_MEDIA, "poll"))


def _format_delivery(message: types.Message, numbered_chats: list, text: str, *, media: bool) -> str:
    source_title = message.chat.title or "Неизвестный чат"
    source_number = next(
        (i for i, chat in enumerate(numbered_chats, 1) if str(chat["id"]) == str(message.chat.id)),
        "❓",
    )
    label = "аткрытка" if media else "песьмо"
    return f'Вам {label} из чата "{source_title}" (Чат #{source_number}):\n\n{text}'


async def _remember_delivery(delivered: types.Message, source: types.Message) -> None:
    if delivered.chat.id == source.chat.id:
        return
    try:
        await asyncio.to_thread(remember_delivery, delivered, source)
    except sqlite3.Error:
        logging.exception("Не удалось сохранить адрес для ответа на СМС/ММС")


async def _send_media(
    bot: Bot, target_chat_id: str | int, message: types.Message, caption: str, **kwargs
) -> types.Message | None:
    for kind in (*_CAPTIONED_MEDIA, *_UNCAPTIONED_MEDIA):
        media = getattr(message, kind)
        if media:
            file_id = media[-1].file_id if kind == "photo" else media.file_id
            if kind in _CAPTIONED_MEDIA:
                kwargs["caption"] = caption
            return await getattr(bot, f"send_{kind}")(target_chat_id, file_id, **kwargs)

    if poll := message.poll:
        return await bot.send_poll(
            chat_id=target_chat_id,
            question=poll.question,
            options=[option.text for option in poll.options],
            type="quiz" if poll.type == "quiz" else "regular",
            correct_option_id=poll.correct_option_id if poll.type == "quiz" else None,
            explanation=poll.explanation,
            is_anonymous=poll.is_anonymous,
            allows_multiple_answers=poll.allows_multiple_answers,
            **kwargs,
        )
    return None


async def process_sms_reply(message: types.Message, route: SmsRoute, chat_list: list, bot: Bot):
    media = has_sms_media(message)
    body = message.caption or message.text or ""
    formatted = _format_delivery(message, _get_numbered_chats(chat_list), body, media=media)
    options = {
        "reply_parameters": types.ReplyParameters(
            message_id=route.message_id, allow_sending_without_reply=True,
        ),
        "message_thread_id": route.thread_id,
    }
    try:
        if media:
            delivered = await _send_media(bot, route.chat_id, message, formatted, **options)
        else:
            delivered = await bot.send_message(route.chat_id, formatted, **options)
        await _remember_delivery(delivered, message)
    except Exception:
        logging.exception("Ошибка отправки ответа на СМС/ММС в чат %s", route.chat_id)
        await message.reply("Не удалось отправить ответ в чат отправителя.")
        return

    await message.reply("Ответ отправлен в чат отправителя.")
