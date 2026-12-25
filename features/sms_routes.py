"""Адреса для ответов на доставленные межчатовые сообщения."""

import sqlite3
from contextlib import closing
from typing import NamedTuple

from aiogram.types import Message

from core.paths import DATA_DIR

SMS_ROUTES_PATH = DATA_DIR / "sms_routes.db"


class SmsRoute(NamedTuple):
    chat_id: int
    message_id: int
    thread_id: int | None


def remember_delivery(delivered: Message, source: Message) -> None:
    thread_id = source.message_thread_id if source.is_topic_message else None
    with closing(sqlite3.connect(SMS_ROUTES_PATH)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS sms_routes (
                chat_id INTEGER, message_id INTEGER,
                source_chat_id INTEGER, source_message_id INTEGER, source_thread_id INTEGER,
                PRIMARY KEY (chat_id, message_id)
            )
        """)
        db.execute(
            "INSERT OR REPLACE INTO sms_routes VALUES (?, ?, ?, ?, ?)",
            (delivered.chat.id, delivered.message_id, source.chat.id, source.message_id, thread_id),
        )


def find_route(chat_id: int, message_id: int) -> SmsRoute | None:
    if not SMS_ROUTES_PATH.exists():
        return None
    with closing(sqlite3.connect(SMS_ROUTES_PATH)) as db:
        row = db.execute(
            """SELECT source_chat_id, source_message_id, source_thread_id
               FROM sms_routes WHERE chat_id = ? AND message_id = ?""",
            (chat_id, message_id),
        ).fetchone()
    return SmsRoute(*row) if row else None
