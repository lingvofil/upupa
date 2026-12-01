"""Mood-aware orchestration for autonomous channel publications."""

from __future__ import annotations

import asyncio
import logging
import random
import re

from features.channel import chat_context, dreams, polls, reposts, screams, verses, voice_posts
from features.channel import service as base
from features.channel.mood import (
    consume_mood_post,
    content_weights,
    external_probability,
    get_current_mood,
    image_probability,
    length_weights,
    mood_prompt,
)
from prompts.channel import (
    CHANNEL_IMAGE_POST_PROMPT,
    CHANNEL_PERSONA,
    CHARACTER_THREADS,
    EXTERNAL_COMMENT_PROMPT,
    POST_CONTENT_MODES,
    POST_LENGTH_MODES,
)

CHANNEL_TARGET = base.CHANNEL_TARGET

_GROUNDED_CHAT_INSTRUCTION = (
    "Ниже дан свежий фрагмент реальной переписки из одного из чатов. ОБЯЗАТЕЛЬНО зацепись за одну "
    "конкретную деталь, тему, настроение или повторяющийся паттерн из него и отреагируй коротко от себя. "
    "Связь с перепиской должна угадываться читателем даже после обезличивания. Не пересказывай весь диалог, "
    "не цитируй дословно длинные куски и не называй участников. Нельзя игнорировать фрагмент и писать "
    "независимый случайный импульс: этот пост существует именно из-за увиденной переписки. Имён и прозвищ "
    "людей не используй, даже если они есть в тексте; [имя] означает скрытое имя."
)


def _mood_metadata(mood: dict) -> dict:
    return {
        "mood": mood.get("name"),
        "mood_posts_left": mood.get("posts_left"),
    }


def _mood_block(mood: dict) -> str:
    return (
        "ТВОЁ ТЕКУЩЕЕ ВНУТРЕННЕЕ СОСТОЯНИЕ:\n"
        f"{mood_prompt(mood)}\n"
        "Не называй это состояние и не объясняй его аудитории; просто дай ему влиять на выбор мыслей и тон."
    )


def _choose_content_mode(mood: dict, *, rng=random) -> dict:
    modes = list(POST_CONTENT_MODES)
    return rng.choices(modes, weights=content_weights(modes, mood), k=1)[0]


def _choose_non_chat_content_mode(mood: dict, *, rng=random) -> dict:
    modes = [mode for mode in POST_CONTENT_MODES if not mode.get("use_chat_context")]
    return rng.choices(modes, weights=content_weights(modes, mood), k=1)[0]


def _grounded_chat_mode() -> dict:
    mode = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "chat")
    return {**mode, "instruction": _GROUNDED_CHAT_INSTRUCTION}


def _choose_length_mode(mood: dict, *, allow_micro: bool = True, rng=random) -> dict:
    modes = [mode for mode in POST_LENGTH_MODES if allow_micro or mode["name"] != "micro"]
    return rng.choices(modes, weights=length_weights(modes, mood), k=1)[0]


def _pick_character_thread(published_posts: list[dict], *, rng=random) -> dict | None:
    """Постоянная тема персонажа, которой не было в последних постах; иначе она стала бы тиком."""
    available = []
    for thread in CHARACTER_THREADS:
        recent = published_posts[-int(thread["cooldown_posts"]):]
        if any(post.get("character_thread") == thread["name"] for post in recent):
            continue
        if any(re.search(thread["pattern"], str(post.get("text") or ""), re.IGNORECASE) for post in recent):
            continue
        available.append(thread)
    if not available:
        return None
    return rng.choices(available, weights=[thread["weight"] for thread in available], k=1)[0]


def _character_mode(published_posts: list[dict], mood: dict, *, rng=random) -> dict:
    thread = _pick_character_thread(published_posts, rng=rng)
    if thread is not None:
        base_mode = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "character")
        return {**base_mode, "instruction": thread["instruction"], "character_thread": thread["name"]}
    modes = [
        mode
        for mode in POST_CONTENT_MODES
        if not mode.get("use_chat_context") and mode["name"] != "character"
    ]
    return rng.choices(modes, weights=content_weights(modes, mood), k=1)[0]


def _should_try_image_post(published_posts: list[dict], mood: dict, *, rng=random) -> bool:
    recent = published_posts[-base.IMAGE_POST_COOLDOWN_POSTS:]
    if any(post.get("post_kind") == "image" for post in recent):
        return False
    return rng.random() < image_probability(mood, default=base.IMAGE_POST_PROBABILITY)


def _build_prompt(
    recent_posts: list[dict],
    chat_fragment: str | None,
    length_mode: dict,
    content_mode: dict,
    allow_batya_mention: bool,
    mood: dict,
    retry_note: str = "",
) -> str:
    prompt = base._build_prompt(
        recent_posts,
        chat_fragment,
        length_mode,
        content_mode,
        allow_batya_mention,
        retry_note,
    )
    marker = "ТИП ИМПУЛЬСА ДЛЯ ЭТОГО ПОСТА:"
    prompt = prompt.replace(marker, f"{_mood_block(mood)}\n\n{marker}", 1)

    if chat_fragment:
        prompt = prompt.replace(
            "Если тебе дали фрагмент чужой переписки, можешь его проигнорировать.",
            "Если тебе дан фрагмент чужой переписки, ты обязан использовать его как основу текущего поста.",
            1,
        )
        prompt = prompt.replace(
            "СЛУЧАЙНЫЙ ФРАГМЕНТ ОДНОГО ИЗ ЧАТОВ (необязательный материал):",
            "СВЕЖИЙ ФРАГМЕНТ ОДНОГО ИЗ ЧАТОВ (ОБЯЗАТЕЛЬНАЯ ОПОРА ДЛЯ ПОСТА):",
            1,
        )
        grounding_block = (
            "\n\nПРОВЕРКА ПРИВЯЗКИ К ЧАТУ — ОБЯЗАТЕЛЬНО:\n"
            "Перед ответом мысленно выбери одну конкретную деталь из фрагмента. Текущий пост должен быть "
            "реакцией именно на неё. Если эту деталь убрать из переписки, идея поста должна потерять причину "
            "своего появления. Независимую фразу вместо реакции писать нельзя."
        )
        prompt = prompt.replace("\n\nТЕКУЩИЙ ПОСТ:", f"{grounding_block}\n\nТЕКУЩИЙ ПОСТ:", 1)

    return prompt


def _external_source_material(source_post: dict, image_description: str | None) -> str:
    return base._external_source_material(source_post, image_description)


def _build_external_prompt(
    source: dict,
    source_post: dict,
    mood: dict,
    retry_note: str = "",
    *,
    image_description: str | None = None,
    source_history: str = "",
) -> str:
    source_material = _external_source_material(source_post, image_description)
    history_block = f"{source_history}\n\n" if source_history else ""
    retry_block = (
        f"\n\nПредыдущая попытка не прошла техническую проверку: {retry_note}. Дай другой комментарий."
        if retry_note
        else ""
    )
    return (
        f"{CHANNEL_PERSONA}\n\n"
        f"{_mood_block(mood)}\n\n"
        f"{history_block}"
        f"{EXTERNAL_COMMENT_PROMPT.format(source_description=source['description'], source_text=source_material)}"
        f"{retry_block}"
    )


def _build_image_prompt(mood: dict, retry_note: str = "") -> str:
    retry_block = (
        f"\n\nПредыдущая попытка не прошла техническую проверку: {retry_note}. Придумай другой вариант."
        if retry_note
        else ""
    )
    return f"{CHANNEL_IMAGE_POST_PROMPT}\n\n{_mood_block(mood)}{retry_block}"


async def _try_generate_external_comment(
    published_posts: list[dict],
    recent_posts: list[dict],
    mood: dict,
) -> tuple[str, dict] | None:
    from AI.summarize import _generate_with_active_model

    sources = list(base.EXTERNAL_COMMENT_SOURCES)
    random.shuffle(sources)

    selected_source = None
    selected_post = None
    for source in sources:
        source_posts = await base.fetch_public_posts(source["channel"], limit=base.EXTERNAL_POSTS_LIMIT)
        source_post = base._pick_uncommented_external_post(source_posts, published_posts)
        if source_post:
            selected_source = source
            selected_post = source_post
            break

    if not selected_source or not selected_post:
        return None

    image_description = None
    if selected_post.get("image_url"):
        try:
            image_description = await base._describe_external_image(selected_post)
        except Exception as exc:
            logging.warning("[channel] external image mode failed: %s", exc)
        if not selected_post.get("text") and not image_description:
            logging.warning("[channel] image-only external post could not be described, fallback to normal")
            return None

    retry_note = ""
    allow_batya_reference = bool(selected_source.get("allow_batya_reference"))
    source_history = base._source_history_block(str(selected_source["channel"]), published_posts)
    for attempt in range(1, base.MAX_GENERATION_ATTEMPTS + 1):
        prompt = _build_external_prompt(
            selected_source,
            selected_post,
            mood,
            retry_note,
            image_description=image_description,
            source_history=source_history,
        )
        raw_comment = await _generate_with_active_model(prompt, str(base.SPECIAL_CHAT_ID))
        comment = (raw_comment or "").strip()
        reason = base._validate_external_comment(comment, allow_batya_mention=allow_batya_reference)
        final_text = f"{selected_post['url']}\n\n{comment}"
        if not reason:
            reason = base._validate_post(final_text, recent_posts)
        if not reason:
            metadata = {
                "post_kind": "external_comment",
                "chat_context_used": False,
                "external_source_channel": f"@{selected_source['channel']}",
                "external_source_url": selected_post["url"],
                "external_source_has_image": bool(selected_post.get("image_url")),
                "external_image_analyzed": bool(image_description),
                **_mood_metadata(mood),
            }
            if selected_source.get("owner"):
                metadata["external_source_owner"] = selected_source["owner"]
            return final_text, metadata
        logging.warning(
            "[channel] external comment @%s attempt %s rejected: %s",
            selected_source["channel"],
            attempt,
            reason,
        )
        retry_note = reason

    logging.warning(
        "[channel] external comment @%s exhausted, falling back to normal post",
        selected_source["channel"],
    )
    return None


async def _try_generate_image_post(
    published_posts: list[dict],
    mood: dict,
) -> tuple[bytes, str, dict] | None:
    from AI.summarize import _generate_with_active_model
    from features.channel.image_generation import generate_channel_image

    recent_posts = published_posts[-base.RECENT_POSTS_LIMIT:]
    retry_note = ""
    image_prompt = ""
    caption = ""

    for attempt in range(1, base.MAX_GENERATION_ATTEMPTS + 1):
        raw = await _generate_with_active_model(
            _build_image_prompt(mood, retry_note),
            str(base.SPECIAL_CHAT_ID),
        )
        plan = base._parse_image_plan(raw or "")
        if plan is None:
            reason = "нужны ровно две строки КАРТИНКА/ПОДПИСЬ"
        else:
            image_prompt, caption = plan
            reason = base._validate_image_plan(image_prompt, caption, recent_posts)
        if not reason:
            break
        logging.warning("[channel] image plan attempt %s rejected: %s", attempt, reason)
        retry_note = reason
    else:
        logging.warning("[channel] image plan generation exhausted, falling back to text")
        return None

    image_bytes, provider = await generate_channel_image(image_prompt)
    if not image_bytes:
        logging.warning("[channel] image providers returned no image, falling back to text")
        return None

    return image_bytes, caption, {
        "post_kind": "image",
        "chat_context_used": False,
        "image_prompt": image_prompt,
        "image_provider": provider,
        **_mood_metadata(mood),
    }


async def generate_channel_post(
    mood: dict,
    *,
    forced_chat_episode: dict | None = None,
) -> tuple[str, dict]:
    from AI.summarize import _generate_with_active_model

    published_posts = await asyncio.to_thread(base.load_posts)
    recent_posts = published_posts[-base.RECENT_POSTS_LIMIT:]

    repost_event = None
    if forced_chat_episode is None:
        repost_event = await asyncio.to_thread(reposts.pick_reaction_event, published_posts)

    if forced_chat_episode is None and repost_event is None and random.random() < external_probability(
        mood,
        default=base.EXTERNAL_COMMENT_PROBABILITY,
    ):
        try:
            external_post = await _try_generate_external_comment(published_posts, recent_posts, mood)
        except Exception as exc:
            logging.warning("[channel] external comment mode failed, fallback to normal: %s", exc)
            external_post = None
        if external_post is not None:
            return external_post

    chat_episode = forced_chat_episode
    if chat_episode is not None:
        content_mode = _grounded_chat_mode()
    elif repost_event is not None:
        content_mode = {
            "name": reposts.REACTION_MODE_NAME,
            "instruction": reposts.reaction_instruction(repost_event),
            "use_chat_context": False,
            "include_capabilities": False,
        }
    else:
        content_mode = _choose_content_mode(mood)
        if content_mode.get("use_chat_context"):
            chat_episode = await asyncio.to_thread(chat_context.pick_chat_episode, published_posts)
            if chat_episode is None:
                content_mode = _choose_non_chat_content_mode(mood)
            else:
                content_mode = _grounded_chat_mode()
        if content_mode["name"] == "character":
            content_mode = _character_mode(published_posts, mood)

    chat_fragment = str(chat_episode.get("fragment") or "") if chat_episode else None
    # Постоянной теме и реакции на репост двух-трёх слов не хватает: читатель не поймёт, о чём речь.
    length_mode = _choose_length_mode(
        mood,
        allow_micro=not (content_mode.get("character_thread") or repost_event),
    )
    batya_reposted = bool(repost_event) and repost_event.get("channel") == base.BATYA_CHANNEL
    allow_batya_mention = batya_reposted or base._should_allow_batya_mention(published_posts)
    retry_note = ""

    for attempt in range(1, base.MAX_GENERATION_ATTEMPTS + 1):
        prompt = _build_prompt(
            recent_posts,
            chat_fragment,
            length_mode,
            content_mode,
            allow_batya_mention,
            mood,
            retry_note,
        )
        text = await _generate_with_active_model(prompt, str(base.SPECIAL_CHAT_ID))
        reason = base._validate_post(text or "", recent_posts)
        if not reason:
            reason = base._validate_length_mode(text or "", length_mode)
        if not reason:
            reason = base._validate_batya_mention_policy(
                text or "",
                allow_batya_mention=allow_batya_mention,
            )
        if not reason:
            metadata = {
                "post_kind": "normal",
                "chat_context_used": bool(chat_episode),
                "length_mode": length_mode["name"],
                "content_mode": content_mode["name"],
                "batya_mention_allowed": allow_batya_mention,
                **_mood_metadata(mood),
            }
            if content_mode.get("character_thread"):
                metadata["character_thread"] = content_mode["character_thread"]
            if repost_event:
                metadata["repost_reaction_url"] = repost_event.get("url")
            if chat_episode:
                metadata.update(
                    {
                        "chat_context_key": chat_episode.get("key"),
                        "chat_context_latest_at": chat_episode.get("latest_at"),
                        "chat_context_messages": chat_episode.get("message_count"),
                        "chat_context_participants": chat_episode.get("participant_count"),
                        "chat_context_forced": forced_chat_episode is not None,
                    }
                )
            return text.strip(), metadata
        logging.warning("[channel] generation attempt %s rejected: %s", attempt, reason)
        retry_note = reason

    raise RuntimeError("Не удалось получить технически валидный пост за три попытки")


async def _consume_after_publish(mood: dict, message_id: int | None) -> None:
    next_mood, changed = await asyncio.to_thread(
        consume_mood_post,
        expected_name=str(mood.get("name") or ""),
    )
    logging.info(
        "[channel] mood applied message_id=%s mood=%s posts_left_before=%s",
        message_id,
        mood.get("name"),
        mood.get("posts_left"),
    )
    if changed:
        logging.info(
            "[channel] mood changed %s -> %s posts_left=%s",
            mood.get("name"),
            next_mood.get("name"),
            next_mood.get("posts_left"),
        )


async def publish_channel_post(bot, *, source: str) -> tuple[object, str]:
    """Publish one mood-aware text, image or poll and advance mood only after success."""
    async with base._publish_lock:
        published_posts = await asyncio.to_thread(base.load_posts)
        mood = await asyncio.to_thread(get_current_mood)

        forced_chat_episode = None
        if chat_context.should_force_chat_post(published_posts):
            forced_chat_episode = await asyncio.to_thread(
                chat_context.pick_chat_episode,
                published_posts,
            )
            if forced_chat_episode is not None:
                logging.info(
                    "[channel] reserving publication for daily chat context key=%s messages=%s participants=%s",
                    forced_chat_episode.get("key"),
                    forced_chat_episode.get("message_count"),
                    forced_chat_episode.get("participant_count"),
                )

        if forced_chat_episode is None:
            try:
                poll_plan = await polls.prepare_poll(published_posts, mood)
            except Exception as exc:
                logging.warning("[channel] poll mode failed, fallback to regular post: %s", exc, exc_info=True)
                poll_plan = None

            if poll_plan is not None:
                sent = await bot.send_poll(
                    CHANNEL_TARGET,
                    question=poll_plan["question"],
                    options=poll_plan["options"],
                    is_anonymous=True,
                    allows_multiple_answers=False,
                )
                metadata = {
                    "post_kind": "poll",
                    "chat_context_used": False,
                    "poll_question": poll_plan["question"],
                    "poll_options": poll_plan["options"],
                    "poll_anonymous": True,
                    **_mood_metadata(mood),
                }
                await base._store_published_post(
                    sent,
                    source=source,
                    text=poll_plan["question"],
                    metadata=metadata,
                )
                try:
                    await polls.register_published_poll(
                        sent,
                        plan=poll_plan,
                        source=source,
                        published_count_before=len(published_posts),
                    )
                except Exception as exc:
                    logging.error(
                        "[channel] poll published but lifecycle state was not saved message_id=%s: %s",
                        getattr(sent, "message_id", None),
                        exc,
                        exc_info=True,
                    )
                await _consume_after_publish(mood, getattr(sent, "message_id", None))
                return sent, poll_plan["question"]

            try:
                verse_post = await verses.prepare_bawdy_verse(published_posts, mood)
            except Exception as exc:
                logging.warning("[channel] bawdy verse mode failed, fallback to other formats: %s", exc, exc_info=True)
                verse_post = None

            if verse_post is None and source == "scheduled":
                try:
                    verse_post = await verses.prepare_pidorenko_reply(published_posts, mood)
                except Exception as exc:
                    logging.warning("[channel] @pidorenko reply failed, trying other formats: %s", exc, exc_info=True)

            if verse_post is not None:
                verse_text, metadata = verse_post
                if metadata["post_kind"] == verses.PIDORENKO_REPLY_KIND:
                    sent = await bot.send_message(CHANNEL_TARGET, verse_text, parse_mode=None)
                else:
                    sent = await bot.send_message(CHANNEL_TARGET, verse_text)
                await base._store_published_post(sent, source=source, text=verse_text, metadata=metadata)
                await _consume_after_publish(mood, getattr(sent, "message_id", None))
                return sent, verse_text

            try:
                dream_post = await dreams.prepare_dream_post(published_posts, mood)
            except Exception as exc:
                logging.warning("[channel] dream mode failed, fallback to other formats: %s", exc, exc_info=True)
                dream_post = None

            if dream_post is not None:
                dream_text, metadata = dream_post
                sent = await bot.send_message(CHANNEL_TARGET, dream_text)
                await base._store_published_post(sent, source=source, text=dream_text, metadata=metadata)
                await _consume_after_publish(mood, getattr(sent, "message_id", None))
                return sent, dream_text

            try:
                voice_post = await voice_posts.prepare_voice_post(published_posts, mood)
            except Exception as exc:
                logging.warning("[channel] voice mode failed, fallback to other formats: %s", exc, exc_info=True)
                voice_post = None

            if voice_post is not None:
                from aiogram import types

                audio_bytes, spoken_text, metadata = voice_post
                voice = types.BufferedInputFile(audio_bytes, filename="upupa-channel-voice.mp3")
                sent = await bot.send_voice(CHANNEL_TARGET, voice=voice)
                await base._store_published_post(
                    sent,
                    source=source,
                    text=spoken_text,
                    metadata=metadata,
                )
                await _consume_after_publish(mood, getattr(sent, "message_id", None))
                return sent, spoken_text

            scream_post = screams.prepare_scream(published_posts, mood)
            if scream_post is not None:
                scream_text, metadata = scream_post
                sent = await bot.send_message(CHANNEL_TARGET, scream_text)
                await base._store_published_post(sent, source=source, text=scream_text, metadata=metadata)
                await _consume_after_publish(mood, getattr(sent, "message_id", None))
                return sent, scream_text

            if _should_try_image_post(published_posts, mood):
                try:
                    image_post = await _try_generate_image_post(published_posts, mood)
                except Exception as exc:
                    logging.warning("[channel] image mode failed, fallback to text: %s", exc, exc_info=True)
                    image_post = None

                if image_post is not None:
                    from aiogram import types

                    image_bytes, caption, metadata = image_post
                    photo = types.BufferedInputFile(image_bytes, filename="upupa-channel.png")
                    sent = await bot.send_photo(CHANNEL_TARGET, photo, caption=caption)
                    await base._store_published_post(sent, source=source, text=caption, metadata=metadata)
                    await _consume_after_publish(mood, getattr(sent, "message_id", None))
                    return sent, caption

        text, metadata = await generate_channel_post(
            mood,
            forced_chat_episode=forced_chat_episode,
        )
        sent = await bot.send_message(CHANNEL_TARGET, text)
        await base._store_published_post(sent, source=source, text=text, metadata=metadata)
        await _consume_after_publish(mood, getattr(sent, "message_id", None))
        return sent, text
