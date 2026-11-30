"""Find and forward poems from the public @pidorenko channel."""

import logging
from random import sample

import aiohttp
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.types import Message
from bs4 import BeautifulSoup


_CHANNEL = "pidorenko"
_PREVIEW_URL = f"https://t.me/s/{_CHANNEL}"
_FAILURE_TEXT = "Не получилось переслать стих из @pidorenko. Попробуй позже."
_logger = logging.getLogger(__name__)


def _poem_ids(html: str) -> list[int]:
    page = BeautifulSoup(html, "html.parser")
    ids = set()
    for post in page.select(f'.tgme_widget_message[data-post^="{_CHANNEL}/"]'):
        text = post.select_one(".tgme_widget_message_text")
        if text is None or post.select_one(
            ".tgme_widget_message_forwarded_from, .tgme_widget_message_photo_wrap, "
            ".tgme_widget_message_video_player, .tgme_widget_message_document_wrap"
        ):
            continue
        for line_break in text.find_all("br"):
            line_break.replace_with("\n")
        lines = [line.strip() for line in text.get_text().splitlines() if line.strip()]
        # The channel marks poems with *** or an uppercase title above the verse.
        if len(lines) < 3 or not (lines[0] == "***" or lines[0].isupper()):
            continue
        post_id = post["data-post"].split("/", 1)[1]
        if post_id.isascii() and post_id.isdecimal():
            ids.add(int(post_id))
    return sorted(ids)


async def _recent_poem_ids() -> list[int]:
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
        async with session.get(_PREVIEW_URL) as response:
            response.raise_for_status()
            return _poem_ids(await response.text())


async def send_random_poem(message: Message, bot: Bot) -> None:
    try:
        ids = await _recent_poem_ids()
    except (aiohttp.ClientError, TimeoutError) as exc:
        _logger.warning("Could not load @pidorenko preview: %s", exc)
        await message.reply(_FAILURE_TEXT)
        return

    for post_id in sample(ids, k=min(len(ids), 3)):
        try:
            await bot.forward_message(
                chat_id=message.chat.id,
                from_chat_id=f"@{_CHANNEL}",
                message_id=post_id,
                message_thread_id=message.message_thread_id if message.is_topic_message else None,
            )
        except TelegramBadRequest as exc:
            _logger.warning("Could not forward @pidorenko/%s: %s", post_id, exc)
        except TelegramAPIError as exc:
            _logger.warning("Telegram failed to forward @pidorenko/%s: %s", post_id, exc)
            break
        else:
            return
    await message.reply(_FAILURE_TEXT)
