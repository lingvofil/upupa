# interactive_settings.py

import logging
from aiogram import types
from aiogram.utils.keyboard import InlineKeyboardBuilder

from core.loader import bot
from core.settings import ADMIN_ID
from core.state import chat_settings, sms_disabled_chats
from features.chat_settings import save_chat_settings
from features.dialogue_video import DEFAULT_PROBABILITY, PROBABILITY_KEY
from features.sms_settings import save_sms_disabled_chats
from prompts import PROMPTS_DICT, HELP_DICT
from features.content_filter import ANTISPAM_ENABLED_CHATS, save_antispam_settings
from features.stat_rank_settings import rank_notifications_disabled_chats, save_rank_notifications_settings
from features.revoice_settings import (
    get_revoice_selection_label,
    get_revoice_settings_markup,
    set_revoice_voice,
)
from features.world.permissions import is_strict_chat_admin
from features.world.service import get_world_service, is_world_enabled


PROBABILITY_OPTIONS = [0, 0.001, 0.005, 0.008, 0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1.0]

PROBABILITY_LABELS = {
    0: "0% (Выкл)", 0.001: "0.1%", 0.005: "0.5%", 0.008: "0.8%", 0.01: "1%",
    0.02: "2%", 0.05: "5%", 0.1: "10%", 0.2: "20%", 0.5: "50%", 1.0: "100%"
}

REACTION_TYPES = {
    "ai_prob": "🤖 Ремарки (AI)",
    "random_word_prob": "🗣️ Я %слово%",
    "emoji_prob": "😎 Эмодзи",
    "meme_prob": "🖼 Случайные мемы",
    "voice_prob": "🗣 Голосовые",
    "regular_prob": "👖 Штаны",
    "rhyme_prob": "📝 Рифмы",
    "dream_prob": "🔮 Сонник",
    PROBABILITY_KEY: "🎬 Диалог",
}

DEFAULT_PROBS = {
    "ai_prob": 0.01,
    "random_word_prob": 0.005,
    "emoji_prob": 0.01,
    "meme_prob": 0.01,
    "voice_prob": 0.0001,
    "regular_prob": 0.008,
    "rhyme_prob": 0.008,
    "dream_prob": 1.0,
    PROBABILITY_KEY: DEFAULT_PROBABILITY,
}

YTP_PRESETS = {
    "soft": "🟢 Мягко",
    "normal": "🟡 Нормально",
    "chaos": "🔴 Угар",
    "hell": "💀 Пиздец",
}

YTP_PRESET_DESC = {
    "soft": "зеркало, зум, стоп-кадр, замедление",
    "normal": "всё понемногу",
    "chaos": "заикание, earrape, строб, вспышки",
    "hell": "всё сразу на максималках",
}

YTP_DURATION_OPTIONS = [5, 7, 10, 15, 20, 30]


async def has_settings_permission(chat_id: int, user_id: int) -> bool:
    """Проверка прав: только админы или создатель могут менять настройки."""
    if user_id == ADMIN_ID:
        return True
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in ["administrator", "creator"]
    except Exception as e:
        logging.error(f"Permission check error: {e}")
        return False


async def get_main_settings_markup(chat_id: str):
    settings = chat_settings.get(chat_id, {})

    dialog_enabled = settings.get("dialog_enabled", True)
    reactions_enabled = settings.get("reactions_enabled", True)
    emoji_enabled = settings.get("emoji_enabled", True)
    random_memes_enabled = settings.get("random_memes_enabled", False)
    proactive_enabled = settings.get("proactive_enabled", True)
    holidays_enabled = settings.get("holidays_enabled", False)
    social_graph_enabled = settings.get("social_graph_enabled", True)
    social_digest_enabled = settings.get("social_digest_enabled", False)
    radio_enabled = settings.get("radio_enabled", True)
    leave_notifications_enabled = settings.get("leave_notifications_enabled", False)

    sms_enabled = chat_id not in sms_disabled_chats
    world_enabled = await is_world_enabled(chat_id)
    antispam_enabled = int(chat_id) in ANTISPAM_ENABLED_CHATS
    rank_notifications_enabled = chat_id not in rank_notifications_disabled_chats
    current_prompt_name = settings.get("prompt_name", "Не установлен")
    revoice_label = get_revoice_selection_label(chat_id)

    text = "⚙️ *Настройки чата*\n\n"
    text += f"🗣️ *Болталка:* {'Вкл. ✅' if dialog_enabled else 'Выкл. ❌'}\n"
    text += f"🎉 *Случайные ответы:* {'Вкл. ✅' if reactions_enabled else 'Выкл. ❌'}\n"
    text += f"👀 *Эмодзи-реакции:* {'Вкл. ✅' if emoji_enabled else 'Выкл. ❌'}\n"
    text += f"🖼️ *Случайные мемы:* {'Вкл. ✅' if random_memes_enabled else 'Выкл. ❌'}\n"
    text += f"💬 *СМС/ММС:* {'Вкл. ✅' if sms_enabled else 'Выкл. ❌'}\n"
    text += f"🌍 *Мир Упупы:* {'Вкл. ✅' if world_enabled else 'Выкл. ❌'}\n"
    text += f"🛡️ *Антиспам-фильтр:* {'Вкл. ✅' if antispam_enabled else 'Выкл. ❌'}\n"
    text += f"🏅 *Уведомления о рангах:* {'Вкл. ✅' if rank_notifications_enabled else 'Выкл. ❌'}\n"
    text += f"👻 *Проактивный режим:* {'Вкл. ✅' if proactive_enabled else 'Выкл. ❌'}\n"
    text += f"📅 *Празднеки:* {'Вкл. ✅' if holidays_enabled else 'Выкл. ❌'}\n"
    text += f"🕸 *Соцграф:* {'Вкл. ✅' if social_graph_enabled else 'Выкл. ❌'}\n"
    text += f"🥂 *Светская хроника:* {'Вкл. ✅' if social_digest_enabled else 'Выкл. ❌'}\n"
    text += f"📻 *Радио Упупы:* {'Вкл. ✅' if radio_enabled else 'Выкл. ❌'}\n"
    text += f"🚪 *Уведомления об уходе:* {'Вкл. ✅' if leave_notifications_enabled else 'Выкл. ❌'}\n"
    text += f"🎙 *Переозвучка:* {revoice_label}\n"
    text += f"🎭 *Текущий промпт:* `{current_prompt_name.capitalize()}`\n\n"
    text += "_Нажмите '📊 Настроить шансы', чтобы изменить частоту конкретных реакций._"

    builder = InlineKeyboardBuilder()
    builder.button(text=f"{'Выкл.' if dialog_enabled else 'Вкл.'} болталку", callback_data="settings:toggle:dialog")
    builder.button(text=f"{'Выкл.' if reactions_enabled else 'Вкл.'} ответы", callback_data="settings:toggle:reactions")
    builder.button(text=f"{'Выкл.' if emoji_enabled else 'Вкл.'} эмодзи", callback_data="settings:toggle:emojis")
    builder.button(text=f"{'Выкл.' if random_memes_enabled else 'Вкл.'} мемы", callback_data="settings:toggle:random_memes")
    builder.button(text=f"{'Выкл.' if sms_enabled else 'Вкл.'} СМС", callback_data="settings:toggle:sms")
    builder.button(text=f"{'Выкл.' if world_enabled else 'Вкл.'} Мир", callback_data="settings:toggle:world")
    builder.button(text=f"{'Выкл.' if antispam_enabled else 'Вкл.'} антиспам", callback_data="settings:toggle:antispam")
    builder.button(text=f"{'Выкл.' if rank_notifications_enabled else 'Вкл.'} ранги", callback_data="settings:toggle:rank_notifications")
    builder.button(text=f"{'Выкл.' if proactive_enabled else 'Вкл.'} проактив", callback_data="settings:toggle:proactive")
    builder.button(text=f"{'Выкл.' if holidays_enabled else 'Вкл.'} празднеки", callback_data="settings:toggle:holidays")
    builder.button(text=f"{'Выкл.' if social_graph_enabled else 'Вкл.'} соцграф", callback_data="settings:toggle:social_graph")
    builder.button(text=f"{'Выкл.' if social_digest_enabled else 'Вкл.'} светскую хронику", callback_data="settings:toggle:social_digest")
    builder.button(text=f"{'Выкл.' if leave_notifications_enabled else 'Вкл.'} уходы", callback_data="settings:toggle:leave_notifications")

    builder.button(text="📊 Настроить шансы", callback_data="settings:view:probs_menu")
    builder.button(text="🎭 Выбрать промпт", callback_data="settings:view:prompts")
    builder.button(text="🎬 Настройки YTP", callback_data="settings:view:ytp_menu")
    builder.button(text="🎙 Переозвучка", callback_data="settings:view:revoice_menu")

    builder.adjust(2)
    return text, builder.as_markup()


async def get_probs_menu_markup(chat_id: str):
    settings = chat_settings.get(chat_id, {})
    text = "📊 *Настройка вероятностей*\nВыберите тип реакции, чтобы изменить шанс срабатывания:\n\n"

    builder = InlineKeyboardBuilder()

    for key, label in REACTION_TYPES.items():
        current_val = settings.get(key, DEFAULT_PROBS.get(key, 0.01))
        percent_str = f"{current_val * 100:.3f}".rstrip('0').rstrip('.') + "%"
        text += f"{label}: `{percent_str}`\n"
        builder.button(text=f"{label} ({percent_str})", callback_data=f"settings:prob_type:{key}")

    builder.button(text="⬅️ Назад", callback_data="settings:view:main")
    builder.adjust(1)
    return text, builder.as_markup()


async def get_prob_value_markup(chat_id: str, prob_type: str):
    label = REACTION_TYPES.get(prob_type, "Реакция")
    text = f"🎯 *Настройка: {label}*\nВыберите новый шанс срабатывания:"
    if prob_type == PROBABILITY_KEY:
        text += "\n\n_0% отключает случайные ролики. Команда «диалог» доступна при любом шансе._"

    builder = InlineKeyboardBuilder()
    for val in PROBABILITY_OPTIONS:
        label_btn = PROBABILITY_LABELS.get(val, f"{val*100}%")
        builder.button(text=label_btn, callback_data=f"settings:set_prob:{prob_type}:{val}")

    builder.button(text="⬅️ Назад", callback_data="settings:view:probs_menu")
    builder.adjust(3)
    return text, builder.as_markup()


async def get_prompts_markup():
    text = "🎭 *Выберите персонажа для бота*"
    builder = InlineKeyboardBuilder()
    for prompt_name in PROMPTS_DICT.keys():
        builder.button(text=prompt_name.capitalize(), callback_data=f"settings:set_prompt:{prompt_name}")
    builder.button(text="⬅️ Назад", callback_data="settings:view:main")
    builder.adjust(2)
    return text, builder.as_markup()


async def get_ytp_menu_markup(chat_id: str):
    settings = chat_settings.get(chat_id, {})
    duration = settings.get("ytp_duration", 10)
    preset = settings.get("ytp_preset", "normal")

    text = "🎬 *Настройки YTP*\n\n"
    text += f"⏱ Длина: `{duration} сек`\n"
    text += f"🎚 Интенсивность: *{YTP_PRESETS[preset]}*\n"
    text += f"_{YTP_PRESET_DESC[preset]}_\n\n"
    text += "Выбери интенсивность:"

    builder = InlineKeyboardBuilder()
    for key, label in YTP_PRESETS.items():
        marker = "▶️ " if key == preset else ""
        builder.button(text=f"{marker}{label}", callback_data=f"settings:ytp:set_preset:{key}")
    builder.button(text=f"⏱ Длина: {duration} сек", callback_data="settings:ytp:duration_menu")
    builder.button(text="⬅️ Назад", callback_data="settings:view:main")
    builder.adjust(2, 1, 1)
    return text, builder.as_markup()


async def get_ytp_duration_markup(chat_id: str):
    settings = chat_settings.get(chat_id, {})
    current = settings.get("ytp_duration", 10)

    text = "⏱ *Длина YTP-видео (секунды)*\nВыберите целевую длину:"
    builder = InlineKeyboardBuilder()

    for val in YTP_DURATION_OPTIONS:
        marker = "▶️ " if val == current else ""
        builder.button(text=f"{marker}{val} сек", callback_data=f"settings:ytp:set_duration:{val}")

    builder.button(text="⬅️ Назад", callback_data="settings:ytp:menu")
    builder.adjust(3)
    return text, builder.as_markup()


async def send_settings_menu(message: types.Message):
    if not await has_settings_permission(message.chat.id, message.from_user.id):
        await message.reply("Настройки могут менять только админы.")
        return

    chat_id = str(message.chat.id)
    text, markup = await get_main_settings_markup(chat_id)
    await message.answer(text, reply_markup=markup, parse_mode="Markdown")


async def handle_settings_callback(query: types.CallbackQuery):
    if not await has_settings_permission(query.message.chat.id, query.from_user.id):
        await query.answer("Только админы могут менять настройки!", show_alert=True)
        return

    chat_id = str(query.message.chat.id)
    try:
        parts = query.data.split(":")
        action = parts[1]
    except (ValueError, IndexError):
        return

    if action == "view":
        target = parts[2]
        if target == "prompts":
            text, markup = await get_prompts_markup()
        elif target == "probs_menu":
            text, markup = await get_probs_menu_markup(chat_id)
        elif target == "ytp_menu":
            text, markup = await get_ytp_menu_markup(chat_id)
        elif target == "revoice_menu":
            text, markup = await get_revoice_settings_markup(chat_id)
        else:
            text, markup = await get_main_settings_markup(chat_id)

        await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
        await query.answer()

    elif action == "prob_type":
        prob_key = parts[2]
        text, markup = await get_prob_value_markup(chat_id, prob_key)
        await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
        await query.answer()

    elif action == "set_prob":
        prob_key = parts[2]
        prob_val = float(parts[3])

        chat_settings.setdefault(chat_id, {})
        chat_settings[chat_id][prob_key] = prob_val
        save_chat_settings()

        await query.answer("Сохранено!")
        text, markup = await get_probs_menu_markup(chat_id)
        await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")

    elif action == "set_prompt":
        prompt_name = parts[2]
        prompt_text = PROMPTS_DICT.get(prompt_name)
        if prompt_text:
            chat_settings.setdefault(chat_id, {})
            settings = chat_settings[chat_id]
            settings["prompt"] = prompt_text
            settings["prompt_name"] = prompt_name
            settings["prompt_type"] = "standard"
            save_chat_settings()
            await query.answer(f"Промпт изменен на: {prompt_name.capitalize()}")
            text, markup = await get_main_settings_markup(chat_id)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
        else:
            await query.answer("Ошибка: промпт не найден.")

    elif action == "ytp":
        sub = parts[2]

        if sub == "menu":
            text, markup = await get_ytp_menu_markup(chat_id)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
            await query.answer()

        elif sub == "duration_menu":
            text, markup = await get_ytp_duration_markup(chat_id)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
            await query.answer()

        elif sub == "set_duration":
            val = int(parts[3])
            chat_settings.setdefault(chat_id, {})
            chat_settings[chat_id]["ytp_duration"] = val
            save_chat_settings()
            await query.answer(f"Длина установлена: {val} сек")
            text, markup = await get_ytp_duration_markup(chat_id)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")

        elif sub == "set_preset":
            preset_key = parts[3]
            if preset_key in YTP_PRESETS:
                chat_settings.setdefault(chat_id, {})
                chat_settings[chat_id]["ytp_preset"] = preset_key
                save_chat_settings()
                await query.answer(f"Установлено: {YTP_PRESETS[preset_key]}")
                text, markup = await get_ytp_menu_markup(chat_id)
                await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")

    elif action == "revoice":
        sub = parts[2]

        if sub == "page":
            page = int(parts[3])
            text, markup = await get_revoice_settings_markup(chat_id, page=page)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
            await query.answer()

        elif sub == "refresh":
            page = int(parts[3]) if len(parts) > 3 else 0
            text, markup = await get_revoice_settings_markup(
                chat_id,
                page=page,
                force_refresh=True,
            )
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
            await query.answer("Список обновлён")

        elif sub == "set":
            voice_id = parts[3]
            try:
                selected_name = await set_revoice_voice(chat_id, voice_id)
            except ValueError:
                await query.answer(
                    "Этот голос больше недоступен. Обнови список.",
                    show_alert=True,
                )
                return
            except Exception as exc:
                logging.warning("Failed to save revoice voice: %s", type(exc).__name__)
                await query.answer(
                    "Не удалось выбрать голос ElevenLabs.",
                    show_alert=True,
                )
                return

            text, markup = await get_revoice_settings_markup(chat_id)
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
            await query.answer(f"Переозвучка: {selected_name}")

    elif action == "toggle":
        value = parts[2]
        chat_settings.setdefault(chat_id, {})
        answer_text = "Настройка сохранена"

        if value == "dialog":
            chat_settings[chat_id]["dialog_enabled"] = not chat_settings[chat_id].get("dialog_enabled", True)
        elif value == "reactions":
            chat_settings[chat_id]["reactions_enabled"] = not chat_settings[chat_id].get("reactions_enabled", True)
        elif value == "emojis":
            chat_settings[chat_id]["emoji_enabled"] = not chat_settings[chat_id].get("emoji_enabled", True)
        elif value == "random_memes":
            chat_settings[chat_id]["random_memes_enabled"] = not chat_settings[chat_id].get("random_memes_enabled", False)
        elif value == "sms":
            if chat_id in sms_disabled_chats:
                sms_disabled_chats.remove(chat_id)
            else:
                sms_disabled_chats.add(chat_id)
            save_sms_disabled_chats()
        elif value == "world":
            if getattr(query.message.chat, "type", None) not in {"group", "supergroup"}:
                await query.answer("Мир Упупы работает только в групповых чатах.", show_alert=True)
                return
            # Посол ведёт дипломатию, но включать и выключать Мир могут только настоящие админы.
            if not await is_strict_chat_admin(bot, query.message.chat.id, query.from_user.id):
                await query.answer("Мир Упупы могут включать и выключать только админы этого чата.", show_alert=True)
                return
            service = get_world_service()
            if await service.is_enabled(query.message.chat.id):
                await service.disable_state(query.message.chat.id)
                answer_text = "Мир Упупы выключен"
            else:
                previous = await service.get_state(query.message.chat.id)
                state = await service.enable_state(
                    query.message.chat.id,
                    query.message.chat.title or "Безымянное государство",
                )
                answer_text = f"Государство №{state.world_id} включено"
                try:
                    from features.world.onboarding import build_welcome_text

                    welcome = await build_welcome_text(service, state, returning=previous is not None)
                    await bot.send_message(query.message.chat.id, welcome)
                except Exception:
                    logging.exception("World welcome message failed chat_id=%s", query.message.chat.id)
        elif value == "antispam":
            cid = int(chat_id)
            if cid in ANTISPAM_ENABLED_CHATS:
                ANTISPAM_ENABLED_CHATS.remove(cid)
            else:
                ANTISPAM_ENABLED_CHATS.add(cid)
            save_antispam_settings()
        elif value == "rank_notifications":
            if chat_id in rank_notifications_disabled_chats:
                rank_notifications_disabled_chats.remove(chat_id)
            else:
                rank_notifications_disabled_chats.add(chat_id)
            save_rank_notifications_settings()
        elif value == "proactive":
            chat_settings[chat_id]["proactive_enabled"] = not chat_settings[chat_id].get("proactive_enabled", True)
        elif value == "holidays":
            chat_settings[chat_id]["holidays_enabled"] = not chat_settings[chat_id].get("holidays_enabled", False)
        elif value == "social_graph":
            chat_settings[chat_id]["social_graph_enabled"] = not chat_settings[chat_id].get("social_graph_enabled", True)
        elif value == "social_digest":
            chat_settings[chat_id]["social_digest_enabled"] = not chat_settings[chat_id].get("social_digest_enabled", False)
        elif value == "radio":
            chat_settings[chat_id]["radio_enabled"] = not chat_settings[chat_id].get("radio_enabled", True)
        elif value == "leave_notifications":
            chat_settings[chat_id]["leave_notifications_enabled"] = not chat_settings[chat_id].get("leave_notifications_enabled", False)

        save_chat_settings()
        text, markup = await get_main_settings_markup(chat_id)
        try:
            await query.message.edit_text(text, reply_markup=markup, parse_mode="Markdown")
        except Exception:
            pass
        await query.answer(answer_text)


GAME_HELP_PAGES = {
    "crocodile": "🦎 Кракадил",
    "guru": "🔮 Гуру",
    "gavno": "💩 гавно",
    "sasulka": "🧊 Сасулька",
    "dnd": "🧙‍♂️ ДНД",
    "quiz": "🎓 Векторины",
}


def get_help_keyboard(current_section="main"):
    """Генерация клавиатуры для навигации по справке."""
    builder = InlineKeyboardBuilder()

    if current_section == "creative":
        for section, label in GAME_HELP_PAGES.items():
            builder.button(text=label, callback_data=f"help:{section}")
        builder.adjust(1, 2, 1, 2)
        builder.row(types.InlineKeyboardButton(text="🔙 В ночало", callback_data="help:main"))
        return builder.as_markup()

    if current_section in GAME_HELP_PAGES:
        builder.row(types.InlineKeyboardButton(text="🔙 Игры", callback_data="help:creative"))
        builder.row(types.InlineKeyboardButton(text="🔙 В ночало", callback_data="help:main"))
        return builder.as_markup()

    builder.row(
        types.InlineKeyboardButton(text="🗣 Говорилка", callback_data="help:talking"),
        types.InlineKeyboardButton(text="📊 Стотистика и оналез", callback_data="help:stats")
    )
    builder.row(
        types.InlineKeyboardButton(text="🕸 Соцграф", callback_data="help:social"),
        types.InlineKeyboardButton(text="🎮 Игры", callback_data="help:creative")
    )
    builder.row(
        types.InlineKeyboardButton(text="🎨 Медиа", callback_data="help:media"),
        types.InlineKeyboardButton(text="📺 Коналы", callback_data="help:content")
    )
    builder.row(
        types.InlineKeyboardButton(text="🖼 Всякая хуйня", callback_data="help:utils"),
        types.InlineKeyboardButton(text="🌍 Мир Упупы", callback_data="help:world")
    )

    if current_section == "main":
        builder.row(
            types.InlineKeyboardButton(text=GAME_HELP_PAGES["guru"], callback_data="help:guru"),
            types.InlineKeyboardButton(text=GAME_HELP_PAGES["sasulka"], callback_data="help:sasulka"),
        )
    else:
        builder.row(types.InlineKeyboardButton(text="🔙 В ночало", callback_data="help:main"))

    return builder.as_markup()


async def send_help_menu(message: types.Message):
    """Отправка главного меню справки."""
    try:
        await message.answer(
            text=HELP_DICT["main"],
            reply_markup=get_help_keyboard("main"),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception as e:
        await message.reply("Справка недоступна (ошибка словаря).")
        logging.error(f"Help menu error: {e}")


async def handle_help_callback(query: types.CallbackQuery):
    """Обработка нажатий на кнопки справки."""
    try:
        section = query.data.split(":")[1]
    except IndexError:
        section = "main"

    text = HELP_DICT.get(section, HELP_DICT["main"])
    keyboard = get_help_keyboard(section)

    try:
        if query.message.text != text and query.message.caption != text:
            await query.message.edit_text(
                text=text,
                reply_markup=keyboard,
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
    except Exception:
        pass
    await query.answer()
