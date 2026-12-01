"""Find and share poems from the public @pidorenko channel."""

from asyncio import Lock, timeout
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
import logging
from random import choice
from time import monotonic

import aiohttp
from aiogram.types import Message
from bs4 import BeautifulSoup

from core.json_repository import JsonFileRepository
from core.paths import DATA_DIR


_CHANNEL = "pidorenko"
_PREVIEW_URL = f"https://t.me/s/{_CHANNEL}"
_FAILURE_TEXT = "Не получилось загрузить стих из @pidorenko. Попробуй позже."
_ARCHIVE_PAGES = 6
_CACHE_SECONDS = 15 * 60
_cache_lock = Lock()
_cached_poems: dict[int, str] = {}
_refresh_at = 0.0
_chat_locks: dict[int, Lock] = defaultdict(Lock)
_history_repository = JsonFileRepository(DATA_DIR / "pidorenko_history.json", indent=None)
_logger = logging.getLogger(__name__)


def _parse_poems(html: str) -> tuple[dict[int, str], int | None]:
    page = BeautifulSoup(html, "html.parser")
    poems = {}
    oldest_post = None
    for post in page.select(f'.tgme_widget_message[data-post^="{_CHANNEL}/"]'):
        post_id = post["data-post"].split("/", 1)[1]
        if not (post_id.isascii() and post_id.isdecimal()):
            continue
        post_id = int(post_id)
        oldest_post = post_id if oldest_post is None else min(oldest_post, post_id)
        text = post.select_one(".tgme_widget_message_text")
        if text is None or post.select_one(
            ".tgme_widget_message_forwarded_from, .tgme_widget_message_photo_wrap, "
            ".tgme_widget_message_video_player, .tgme_widget_message_document_wrap"
        ):
            continue
        for line_break in text.find_all("br"):
            line_break.replace_with("\n")
        poem = text.get_text().strip()
        lines = [line.strip() for line in poem.splitlines() if line.strip()]
        # The channel marks poems with *** or an uppercase title above the verse.
        if len(lines) < 3 or not (lines[0] == "***" or lines[0].isupper()):
            continue
        poems[post_id] = poem
    return poems, oldest_post


async def _fetch_archive() -> dict[int, str]:
    poems = {}
    before = None
    try:
        async with timeout(8), aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
            for _ in range(_ARCHIVE_PAGES):
                params = {"before": before} if before is not None else None
                async with session.get(_PREVIEW_URL, params=params) as response:
                    response.raise_for_status()
                    page_poems, oldest = _parse_poems(await response.text())
                if oldest is None or (before is not None and oldest >= before):
                    break
                poems.update(page_poems)
                before = oldest
    except (aiohttp.ClientError, TimeoutError) as exc:
        _logger.warning("Could not load @pidorenko archive: %s", exc)
    return poems


async def recent_poems() -> dict[int, str]:
    """Return cached public poems indexed by their Telegram message IDs."""
    global _cached_poems, _refresh_at
    async with _cache_lock:
        if monotonic() >= _refresh_at:
            poems = await _fetch_archive()
            # Keep usable older entries if a refresh only reaches part of the archive.
            _cached_poems = dict(sorted((_cached_poems | poems).items(), reverse=True)[:120])
            _refresh_at = monotonic() + (_CACHE_SECONDS if poems else 30)
        return _cached_poems


@lru_cache(maxsize=1)
def _chat_history() -> dict[str, list[str]]:
    try:
        return _history_repository.load()
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        _logger.warning("Could not read @pidorenko history: %s", exc)
        return {}


async def send_random_poem(message: Message) -> None:
    poems = await recent_poems()
    if not poems:
        await message.reply(_FAILURE_TEXT)
        return

    # Identical texts can appear under different post IDs.
    candidates = {sha256(poem.encode()).hexdigest(): poem for poem in poems.values()}
    chat_id = str(message.chat.id)
    async with _chat_locks[message.chat.id]:
        history = _chat_history()
        seen = [key for key in history.get(chat_id, []) if key in candidates]
        available = candidates.keys() - set(seen)
        if not available:
            # Start a new cycle with a different poem when possible.
            available = candidates.keys() - {seen[-1]} if len(candidates) > 1 else candidates.keys()
            seen = []
        selected = choice(list(available))
        await message.reply(candidates[selected], parse_mode=None)
        history[chat_id] = [*seen, selected]
        try:
            _history_repository.save(history)
        except OSError as exc:
            _logger.warning("Could not save @pidorenko history: %s", exc)
