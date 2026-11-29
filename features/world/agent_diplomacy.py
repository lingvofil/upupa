"""Bounded, one-shot confirmation intents for agent diplomacy.

Only the original authorized human can claim an intent in the same chat.
There is no persistence: restarting the bot invalidates all pending buttons.
"""
from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass

TTL = 300
MAX_PENDING = 512

ACTIONS = {
    "alliance": ("Предложить союз", r"(?:предложи|заключи|создай|отправь предложение).{0,30}союз"),
    "break": ("Разорвать союз", r"(?:разорви|расторгни|прекрати|расторгнуть|разорвать).{0,25}союз"),
    "war": ("Объявить войну", r"(?:объяви|развяжи|объявить).{0,25}войн"),
    "battle": ("Начать битву", r"(?:начни|запусти|начать).{0,25}(?:битв|сражен)"),
    "peace": ("Предложить мир", r"(?:предложи|заключи|предложить).{0,25}мир\b|(?:прекрати|закончи).{0,25}войн"),
    "capitulate": ("Капитулировать", r"капитулируй|капитулировать|сдайся"),
    "invite": ("Пригласить с государственным визитом", r"(?:пригласи|позови).{0,60}(?:государств|визит|гости)"),
    "gift": ("Отправить дар", r"(?:отправь|пошли|передай|подари).{0,40}(?:дар\b|подарок|подарки)"),
    "insult": ("Отправить дипломатическую ноту", r"(?:отправь|пошли|составь).{0,40}(?:дипломатическую ноту|ноту протеста|оскорбление)|(?:оскорби|обосри).{0,20}государств"),
    "sanction": ("Ввести санкции", r"(?:введи|наложи|ввести|объяви).{0,30}санкци"),
    "unsanction": ("Снять санкции", r"(?:сними|отмени|убери|снять).{0,30}санкци"),
}


def resolve_target(states, target: str):
    """Match exact active state name or its numeric world ID; no fuzzy guess."""
    clean = target.strip().strip("«»\"'").strip()
    if re.fullmatch(r"(?:№|#)?\s*\d+", clean):
        number = int(re.sub(r"\D", "", clean))
        matches = [s for s in states if s.enabled and s.world_id == number]
    else:
        normalized = " ".join(clean.casefold().replace("ё", "е").split())
        matches = [s for s in states if s.enabled and " ".join(s.title.casefold().replace("ё", "е").split()) == normalized]
    return matches[0] if len(matches) == 1 else None


@dataclass(frozen=True)
class Intent:
    chat_id: int
    user_id: int
    action: str
    world_id: int
    source_world_id: int
    expires: float


_pending: dict[str, Intent] = {}


def issue(chat_id: int, user_id: int, action: str, world_id: int, source_world_id: int) -> str:
    if action not in ACTIONS:
        raise ValueError("Unknown diplomacy action")
    now = time.monotonic()
    for token, intent in tuple(_pending.items()):
        if intent.expires <= now:
            _pending.pop(token, None)
    if len(_pending) >= MAX_PENDING:
        _pending.pop(next(iter(_pending)))
    token = secrets.token_urlsafe(12)
    _pending[token] = Intent(chat_id, user_id, action, world_id, source_world_id, now + TTL)
    return token


def claim(token: str, chat_id: int, user_id: int) -> Intent | None:
    intent = _pending.get(token)
    if intent is None:
        return None
    if intent.expires <= time.monotonic():
        _pending.pop(token, None)
        return None
    if intent.chat_id != chat_id or intent.user_id != user_id:
        return None
    return _pending.pop(token, None)
