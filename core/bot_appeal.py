"""Address checks for incoming messages from other Telegram bots."""

import re

from core.telegram_message_text import telegram_message_text
from prompts import KEYWORDS


_NAMES = {word.casefold() for word in KEYWORDS} - {"пирожок", "порошок"}


def bot_addresses_us(message, our_id: int) -> bool:
    if message.from_user.id == our_id:
        return False
    author = getattr(message.reply_to_message, "from_user", None)
    if author and author.id == our_id:
        return True
    text = telegram_message_text(message).casefold()
    return any(word in _NAMES for word in re.findall(r"\w+", text))
