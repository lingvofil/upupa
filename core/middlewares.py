from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import threading
from typing import Callable, Dict, Any, Awaitable

from aiogram import BaseMiddleware
from aiogram.enums import ContentType
from aiogram.types import Message

from core.bot_appeal import bot_addresses_us
from core.settings import (
    BLOCKED_USERS,
    BLOCKED_USERNAMES,
    BLOCKED_USERS_PATH,
    MAX_UPDATE_AGE_SECONDS,
)
from core.telegram_message_text import telegram_message_text
from infrastructure.ai.execution import ai_request_context


_LOG_MESSAGE_CONTENT = os.getenv("LOG_MESSAGE_CONTENT", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
_LOG_MESSAGE_CONTENT_LIMIT = 200


_blocked_users_path = Path(BLOCKED_USERS_PATH)
_blocked_users_lock = threading.RLock()


def _load_persisted_blocked_user_ids() -> set[int]:
    try:
        raw = json.loads(_blocked_users_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError, TypeError) as exc:
        logging.warning("Failed to load persisted blocked users: %s", exc)
        return set()

    if not isinstance(raw, list):
        logging.warning("Ignoring invalid persisted blocked users payload")
        return set()

    result = set()
    for value in raw:
        try:
            result.add(int(value))
        except (TypeError, ValueError):
            continue
    return result


_persisted_blocked_user_ids = _load_persisted_blocked_user_ids()


def _persist_blocked_user_id(user_id: int) -> None:
    user_id = int(user_id)
    with _blocked_users_lock:
        if user_id in _persisted_blocked_user_ids:
            return
        _persisted_blocked_user_ids.add(user_id)
        try:
            _blocked_users_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = _blocked_users_path.with_suffix(_blocked_users_path.suffix + ".tmp")
            temp_path.write_text(
                json.dumps(sorted(_persisted_blocked_user_ids), ensure_ascii=False),
                encoding="utf-8",
            )
            temp_path.replace(_blocked_users_path)
        except OSError as exc:
            _persisted_blocked_user_ids.discard(user_id)
            logging.error("Failed to persist blocked Telegram user_id=%s: %s", user_id, exc)


def _message_preview(message_text: str | None) -> str | None:
    if not _LOG_MESSAGE_CONTENT or not message_text:
        return None
    return message_text.replace("\n", "\\n")[:_LOG_MESSAGE_CONTENT_LIMIT]


def _extract_event_user(event: Any):
    """Return the Telegram user responsible for an update-like event, if any."""
    user = getattr(event, "from_user", None) or getattr(event, "user", None)
    if user is not None:
        return user

    for attribute in (
        "callback_query",
        "message",
        "edited_message",
        "inline_query",
        "chosen_inline_result",
        "shipping_query",
        "pre_checkout_query",
        "poll_answer",
        "message_reaction",
        "chat_member",
        "my_chat_member",
        "chat_join_request",
    ):
        nested = getattr(event, attribute, None)
        if nested is None:
            continue
        user = getattr(nested, "from_user", None) or getattr(nested, "user", None)
        if user is not None:
            return user

    return None


def _is_blocked_user(user: Any) -> bool:
    if user is None:
        return False

    user_id = getattr(user, "id", None)
    if user_id in BLOCKED_USERS or user_id in _persisted_blocked_user_ids:
        return True

    username = str(getattr(user, "username", "") or "").strip().lstrip("@").casefold()
    if username and username in BLOCKED_USERNAMES:
        if user_id is not None:
            _persist_blocked_user_id(int(user_id))
        return True
    return False


class BlockedUserMiddleware(BaseMiddleware):
    """Drop all updates initiated by explicitly blocked Telegram users."""

    async def __call__(
        self,
        handler: Callable[..., Awaitable[Any]],
        event: Any,
        data: Dict[str, Any],
    ) -> Any:
        user = _extract_event_user(event)
        if _is_blocked_user(user):
            logging.info(
                "Blocked Telegram update: user_id=%s username=%s",
                getattr(user, "id", None),
                getattr(user, "username", None),
            )
            return None

        return await handler(event, data)


# Только сообщения и реакции: на них бот отвечает, и поздний ответ хуже, чем никакого.
# Изменения членства (my_chat_member, chat_member) синхронизируют состояние и
# обрабатываются в любом возрасте; у callback_query даты нет.
_AGE_CHECKED_UPDATE_FIELDS = (
    "message",
    "edited_message",
    "channel_post",
    "edited_channel_post",
    "business_message",
    "edited_business_message",
    "message_reaction",
    "message_reaction_count",
)


def _update_timestamp(update: Any) -> datetime | None:
    for field in _AGE_CHECKED_UPDATE_FIELDS:
        event = getattr(update, field, None)
        if event is None:
            continue
        value = getattr(event, "edit_date", None) or getattr(event, "date", None)
        if not isinstance(value, datetime):
            return None
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    return None


class StaleUpdateMiddleware(BaseMiddleware):
    """Skip messages that waited in Telegram's queue longer than max_age_seconds.

    Pending updates are kept across restarts, so messages sent during a deploy
    are answered; after a long outage the bot does not reply hours late.
    """

    def __init__(self, max_age_seconds: int = MAX_UPDATE_AGE_SECONDS, *, now=None) -> None:
        self.max_age_seconds = max_age_seconds
        self._now = now or (lambda: datetime.now(timezone.utc))
        self.skipped = 0

    async def __call__(
        self,
        handler: Callable[..., Awaitable[Any]],
        event: Any,
        data: Dict[str, Any],
    ) -> Any:
        timestamp = _update_timestamp(event)
        if timestamp is not None and self.max_age_seconds > 0:
            age = (self._now() - timestamp).total_seconds()
            if age > self.max_age_seconds:
                self.skipped += 1
                if self.skipped == 1 or self.skipped % 100 == 0:
                    logging.info(
                        "Skipped stale update id=%s age_s=%d (total skipped=%d)",
                        getattr(event, "update_id", None),
                        age,
                        self.skipped,
                    )
                return None

        return await handler(event, data)


class IncomingMessageLogMiddleware(BaseMiddleware):
    """Log safe incoming-message metadata before handler processing.

    Message bodies are intentionally excluded from INFO logs by default. A
    short preview can be enabled explicitly with ``LOG_MESSAGE_CONTENT=true``
    for temporary diagnostics.
    """

    async def __call__(
        self,
        handler: Callable[[Message, Dict[str, Any]], Awaitable[Any]],
        event: Message,
        data: Dict[str, Any],
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            message_text = event.text or event.caption or telegram_message_text(event)
            preview = _message_preview(message_text)
            logging.info(
                "Входящее сообщение: чат=%s, пользователь_id=%s, тип=%s, "
                "длина_текста=%s%s",
                event.chat.id,
                event.from_user.id,
                event.content_type,
                len(message_text) if message_text else 0,
                f", текст='{preview}'" if preview is not None else "",
            )
            if event.from_user.is_bot:
                reply = event.reply_to_message
                logging.info(
                    "Incoming bot message: chat=%s user_id=%s message_id=%s "
                    "reply_to=%s reply_to_user_id=%s",
                    event.chat.id,
                    event.from_user.id,
                    event.message_id,
                    getattr(reply, "message_id", None),
                    getattr(getattr(reply, "from_user", None), "id", None),
                )
            if event.content_type == ContentType.UNKNOWN:
                logging.info(
                    "UNKNOWN message metadata: chat=%s user_id=%s message_id=%s "
                    "sender_is_bot=%s reply_to=%s extra_fields=%s",
                    event.chat.id,
                    event.from_user.id,
                    event.message_id,
                    event.from_user.is_bot,
                    getattr(event.reply_to_message, "message_id", None),
                    sorted(event.model_extra or {}),
                )

        return await handler(event, data)


class BotAppealMiddleware(BaseMiddleware):
    """Keep unsolicited bot traffic out of command and game handlers too."""

    async def __call__(self, handler, event, data):
        sender = event.from_user
        if sender and sender.is_bot and not event.sender_chat:
            if not bot_addresses_us(event, data["bot"].id):
                logging.info("Skipped unaddressed bot message: chat=%s message_id=%s",
                             event.chat.id, event.message_id)
                return None
        return await handler(event, data)


class AIUsageContextMiddleware(BaseMiddleware):
    """Attach Telegram chat/user metadata to every nested AI provider call."""

    async def __call__(
        self,
        handler: Callable[..., Awaitable[Any]],
        event: Any,
        data: Dict[str, Any],
    ) -> Any:
        message = event if isinstance(event, Message) else None
        user = getattr(event, "from_user", None)

        if message is None:
            message = (
                getattr(event, "message", None)
                or getattr(event, "edited_message", None)
                or getattr(event, "channel_post", None)
                or getattr(event, "edited_channel_post", None)
            )

        callback = getattr(event, "callback_query", None)
        if callback is not None:
            user = getattr(callback, "from_user", None) or user
            message = getattr(callback, "message", None) or message

        if user is None and message is not None:
            user = getattr(message, "from_user", None)

        chat = getattr(message, "chat", None) if message is not None else None
        chat_id = getattr(chat, "id", None)
        user_id = getattr(user, "id", None)

        with ai_request_context(
            chat_id=int(chat_id) if chat_id is not None else None,
            user_id=int(user_id) if user_id is not None else None,
            chat_title=getattr(chat, "title", None) if chat is not None else None,
            user_name=getattr(user, "full_name", None) if user is not None else None,
            user_username=getattr(user, "username", None) if user is not None else None,
        ):
            return await handler(event, data)
