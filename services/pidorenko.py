"""Find and share poems from the public @pidorenko channel."""

import logging
from random import choice

import aiohttp
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message
from bs4 import BeautifulSoup


_CHANNEL = "pidorenko"
_PREVIEW_URL = f"https://t.me/s/{_CHANNEL}"
_FAILURE_TEXT = "Не получилось загрузить стих из @pidorenko. Попробуй позже."
_logger = logging.getLogger(__name__)


def _parse_poems(html: str) -> dict[int, str]:
    page = BeautifulSoup(html, "html.parser")
    poems = {}
    for post in page.select(f'.tgme_widget_message[data-post^="{_CHANNEL}/"]'):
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
        post_id = post["data-post"].split("/", 1)[1]
        if post_id.isascii() and post_id.isdecimal():
            poems[int(post_id)] = poem
    return poems


async def _recent_poems() -> dict[int, str]:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        async with session.get(_PREVIEW_URL) as response:
            response.raise_for_status()
            return _parse_poems(await response.text())


async def send_random_poem(message: Message) -> None:
    try:
        poems = await _recent_poems()
    except (aiohttp.ClientError, TimeoutError) as exc:
        _logger.warning("Could not load @pidorenko preview: %s", exc)
        poems = {}
    if not poems:
        await message.reply(_FAILURE_TEXT)
        return

    post_id, poem = choice(list(poems.items()))
    source = InlineKeyboardButton(text="Оригинал в @pidorenko", url=f"https://t.me/{_CHANNEL}/{post_id}")
    await message.reply(
        poem,
        parse_mode=None,
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[source]]),
    )
