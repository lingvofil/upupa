"""Персистентная история канала, расписание и внутреннее настроение."""

from __future__ import annotations

import json
import os
from pathlib import Path
from datetime import datetime, timezone
from threading import RLock
from typing import Any

from core.paths import DATA_DIR

POSTS_FILE = DATA_DIR / "channel_posts.json"
SCHEDULE_FILE = DATA_DIR / "channel_schedule.json"
MOOD_FILE = DATA_DIR / "channel_mood.json"
LIFE_FILE = DATA_DIR / "channel_life.json"
_posts_lock = RLock()


def _read_json(path: Path, default: Any) -> Any:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp_path = path.with_name(path.name + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def load_posts(limit: int | None = None) -> list[dict]:
    data = _read_json(POSTS_FILE, [])
    if not isinstance(data, list):
        return []
    posts = [item for item in data if isinstance(item, dict)]
    if limit is not None:
        return posts[-limit:]
    return posts


def append_post(post: dict) -> None:
    with _posts_lock:
        posts = load_posts()
        posts.append(post)
        _atomic_write_json(POSTS_FILE, posts)


def load_schedule() -> dict:
    data = _read_json(SCHEDULE_FILE, {})
    return data if isinstance(data, dict) else {}


def save_schedule(state: dict) -> None:
    _atomic_write_json(SCHEDULE_FILE, state)


def load_mood() -> dict:
    data = _read_json(MOOD_FILE, {})
    return data if isinstance(data, dict) else {}


def save_mood(state: dict) -> None:
    _atomic_write_json(MOOD_FILE, state)


def record_edit(message_id: int, text: str) -> None:
    with _posts_lock:
        posts = load_posts()
        for post in reversed(posts):
            if post.get("message_id") == message_id:
                post.update(previous_text=post.get("text"), text=text, life_action="edit",
                            edited_at=datetime.now(timezone.utc).isoformat())
                _atomic_write_json(POSTS_FILE, posts)
                return


def load_life() -> dict:
    data = _read_json(LIFE_FILE, {})
    if not isinstance(data, dict):
        return {}
    if not isinstance(data.get("diary"), dict):
        data["diary"] = {}
    return data


def save_life(state: dict) -> None:
    _atomic_write_json(LIFE_FILE, state)
