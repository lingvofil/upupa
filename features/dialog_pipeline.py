"""Explicit catch-all dialogue pipeline.

This module owns the production order of random reactions and direct dialogue.
Dialogue helpers come from focused ``AI.dialog`` modules; the legacy
``AI.random_reactions.process_random_reactions`` entrypoint remains available
for compatibility but production composes the reaction flow explicitly here.
"""

from collections import OrderedDict, deque
import time
from functools import partial
import logging

from aiogram.types import Message

from core.bot_appeal import bot_addresses_us
from core.telegram_markup import send_markdown_or_plain

import AI.dream_book as dream_book
import AI.random_reactions as random_reactions
import AI.situational_summary as situational_summary
from AI.dialog.delivery import send_dialog_response
from AI.dialog.generation import ModelFailureReply, handle_bot_conversation
from AI.dialog.participant_imitation import record_participant_message
from AI.dialog.serious_mode import handle_serious_mode_reply
from AI.dialog.settings import update_chat_settings
from core.loader import bot
from core.state import chat_settings
from core.telegram_message_text import telegram_message_text
from core.upupa_utils import normalize_upupa_command
from features.chat_settings import add_chat, save_chat_settings
from features.dialogue_video import send_dialogue_video
from features.lexicon_settings import save_user_message
from features.stat_rank_settings import track_message_statistics
from prompts import KEYWORDS


# Telegram delivers every item of an album as a separate Message with the same
# media_group_id. Keep a small per-chat window so the album can be treated as one
# conversational event without losing per-message accounting/statistics.
_seen_media_groups: dict[str, deque[str]] = {}
_MEDIA_GROUP_HISTORY_LIMIT = 100


def _media_group_is_followup(message: Message) -> bool:
    """Return True for every human album item after the first received item."""
    group_id = getattr(message, "media_group_id", None)
    user = getattr(message, "from_user", None)
    chat = getattr(message, "chat", None)
    chat_id = getattr(chat, "id", None)

    if not group_id or chat_id is None or not user or getattr(user, "is_bot", False):
        return False

    key = str(chat_id)
    seen = _seen_media_groups.get(key)
    if seen is None:
        seen = deque(maxlen=_MEDIA_GROUP_HISTORY_LIMIT)
        _seen_media_groups[key] = seen

    token = str(group_id)
    if token in seen:
        return True

    seen.append(token)
    return False


async def _account_human_message(message: Message) -> bool:
    """Register and account for one human Telegram message exactly once."""
    if not situational_summary._register_incoming_message(message):
        return False

    if not message.from_user or message.from_user.is_bot:
        return False

    await save_user_message(message)
    record_participant_message(message)
    await track_message_statistics(message)
    add_chat(message.chat.id, message.chat.title, message.chat.username)
    return True


async def _generate_live_situational_reaction(chat_id: int) -> str | None:
    """Generate the R3 situational summary from the dedicated live-chat buffer."""
    history = list(situational_summary._context_for_chat(chat_id))
    if not history:
        history = random_reactions.conversation_history.get(str(chat_id), [])

    return await situational_summary.generate_absurd_situational_reaction(
        chat_id,
        history,
        random_reactions.generate_with_model,
    )


async def process_random_reactions_once(message: Message) -> bool:
    """Run accounting and random reactions exactly once for one Telegram message."""
    if not await _account_human_message(message):
        return False

    chat_id = str(message.chat.id)
    if chat_id not in chat_settings:
        chat_settings[chat_id] = {
            "dialog_enabled": True,
            "reactions_enabled": True,
            "emoji_enabled": True,
        }
        save_chat_settings()

    chat_cfg = chat_settings.get(chat_id, {})

    if chat_cfg.get("emoji_enabled", True):
        emoji_prob = chat_cfg.get("emoji_prob", 0.01)
        if random_reactions.random.random() < emoji_prob:
            try:
                await random_reactions.set_random_emoji_reaction(message)
            except Exception as exc:
                logging.error("Emoji reaction failed: %s", exc, exc_info=True)

    if not chat_cfg.get("reactions_enabled", True):
        return False

    # Сонник реагирует на рассказ о сне, поэтому идёт раньше случайных реакций.
    dream_prob = chat_cfg.get("dream_prob", 1.0)
    try:
        if await dream_book.maybe_interpret_dream(message, probability=dream_prob):
            return True
    except Exception as exc:
        logging.error("Dream interpretation failed: %s", exc, exc_info=True)

    ai_prob = chat_cfg.get("ai_prob", 0.01)
    if random_reactions.random.random() < ai_prob:
        situational = await _generate_live_situational_reaction(message.chat.id)
        if situational:
            await send_markdown_or_plain(
                partial(message.bot.send_message, message.chat.id),
                situational,
            )
            return True

    random_word_prob = chat_cfg.get("random_word_prob", 0.005)
    if random_reactions.random.random() < random_word_prob:
        random_word_reaction = await random_reactions.generate_random_word_reaction(message.chat.id)
        if random_word_reaction:
            await message.bot.send_message(message.chat.id, random_word_reaction)
            return True

    if message.from_user.id == 1399269377 and message.text and random_reactions.random.random() < 0.3:
        if await random_reactions.generate_insult_for_lis(message):
            return True

    if message.from_user.id == 113086922 and random_reactions.random.random() < 0.005:
        if await random_reactions.generate_reaction_for_113086922(message):
            return True

    voice_prob = chat_cfg.get("voice_prob", 0.0001)
    if message.voice and random_reactions.random.random() < 0.001:
        if await random_reactions.send_random_voice_reaction(message):
            return True

    if random_reactions.random.random() < voice_prob:
        if await random_reactions.send_random_common_voice_reaction(message):
            return True

    if message.text and "пара дня" in message.text.lower() and random_reactions.random.random() < 0.05:
        if await random_reactions.send_para_voice_reaction(message):
            return True

    rhyme_prob = chat_cfg.get("rhyme_prob", 0.008)
    if message.text and random_reactions.random.random() < rhyme_prob:
        rhyme = await random_reactions.generate_rhyme_reaction(message)
        if rhyme:
            await message.reply(rhyme)
            return True

    regular_prob = chat_cfg.get("regular_prob", 0.008)
    if message.text and random_reactions.random.random() < regular_prob:
        regular = await random_reactions.generate_regular_reaction(message)
        if regular:
            await message.reply(regular)
            return True

    if message.text and message.chat.type in {"group", "supergroup"}:
        return await send_dialogue_video(message, automatic=True)
    return False


_bot_turns = OrderedDict()


def _allow_bot_turn(chat_id, sender_id):
    """Break reply loops until the other bot has been silent for a minute."""
    now = time.monotonic()
    key = (chat_id, sender_id)
    last, count = _bot_turns.pop(key, (now, 0))
    count = 1 if now - last >= 60 else count + 1
    _bot_turns[key] = (now, count)
    if len(_bot_turns) > 1024:
        _bot_turns.popitem(last=False)
    return count <= 5


async def process_general_dialog_message(message: Message) -> None:
    """Handle serious/direct dialogue without launching reactions again."""
    chat_id = str(message.chat.id)
    sender = message.from_user
    if not sender:
        return

    if not sender.is_bot and await handle_serious_mode_reply(message):
        return

    update_chat_settings(chat_id)
    current_settings = chat_settings.get(chat_id, {})

    is_direct_appeal = False
    is_private_chat = message.chat.type == "private"
    is_bot_message = sender.is_bot and not getattr(message, "sender_chat", None)
    replied_user = getattr(message.reply_to_message, "from_user", None)
    is_reply_to_bot = replied_user is not None and replied_user.id == bot.id

    appeal_text = getattr(message, "text", None) or getattr(message, "caption", None) or ""
    if is_bot_message:
        is_direct_appeal = bot_addresses_us(message, bot.id)
    elif appeal_text:
        if appeal_text.lower().startswith("упупа"):
            text_lower = normalize_upupa_command(appeal_text)
        else:
            text_lower = appeal_text.lower()

        if (
            text_lower.startswith("пися")
            or any(
                keyword in text_lower.split()
                for keyword in [key.lower() for key in KEYWORDS if key not in ["пирожок", "порошок"]]
            )
        ):
            is_direct_appeal = True

        appeal_entities = (getattr(message, "entities", None) if getattr(message, "text", None)
                           else getattr(message, "caption_entities", None))
        if not is_direct_appeal and appeal_entities:
            for entity in appeal_entities:
                if (
                    entity.type == "mention"
                    and appeal_text[entity.offset : entity.offset + entity.length]
                    == "@" + (await bot.get_me()).username
                ):
                    is_direct_appeal = True
                    break

    should_reply = is_direct_appeal or is_reply_to_bot or (is_private_chat and not is_bot_message)
    if should_reply and current_settings.get("dialog_enabled", True):
        if sender.is_bot and (sender.id == bot.id or not telegram_message_text(message)):
            return
        if is_bot_message and not _allow_bot_turn(chat_id, sender.id):
            return
        user_first_name = sender.first_name or "Пользователь"
        await bot.send_chat_action(chat_id=chat_id, action="typing")
        # Existing command/active game routers and serious replies retain priority.
        from features.agent_core import maybe_run_agent

        agent = None if sender.is_bot else await maybe_run_agent(message)
        if agent is not None and agent.delivered:
            return
        if agent is not None and agent.context:
            response = await handle_bot_conversation(message, user_first_name, agent_context=agent.context)
        else:
            response = await handle_bot_conversation(message, user_first_name)
        if is_bot_message and isinstance(response, ModelFailureReply):
            return
        await send_dialog_response(
            message,
            response,
            settings=chat_settings.get(chat_id, {}),
            bot=bot,
        )
        if is_bot_message:
            logging.info(
                "Bot dialog reply sent: chat=%s user_id=%s reply_to=%s",
                chat_id, sender.id, getattr(message, "message_id", None),
            )
        return

    logging.info(
        "Сообщение от %s в чате %s не вызвало реакции: %r",
        sender.full_name,
        chat_id,
        message.text,
    )


async def process_dialog_pipeline(message: Message) -> bool:
    """Run the canonical reaction -> direct-dialog sequence."""
    if _media_group_is_followup(message):
        # Album items are still individual Telegram messages for history/stats,
        # but only the first item is one conversational/reaction event.
        await _account_human_message(message)
        logging.debug(
            "[dialog] media group follow-up skipped chat=%s group=%s message=%s",
            message.chat.id,
            message.media_group_id,
            getattr(message, "message_id", None),
        )
        return False

    if await process_random_reactions_once(message):
        return True

    await process_general_dialog_message(message)
    return False
