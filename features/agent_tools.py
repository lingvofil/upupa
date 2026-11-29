"""Allow-listed agent adapters. Chat/user IDs are bound by the application.

All read tools return data; they never send messages or mutate game state.
Only explicit, standalone media requests can select terminal tools.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
from collections import Counter
from dataclasses import dataclass
from typing import Any

from core.inflight import single_flight
from core.state import chat_settings
from features.world.agent_diplomacy import ACTIONS as DIPLOMACY_ACTIONS

MAX_RESULT_CHARS = 4500


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    argument: str | None = None
    direct: bool = False
    group_only: bool = False

    def schema(self) -> dict:
        properties = {}
        if self.argument:
            properties[self.argument] = {
                "type": "string", "description": {
                    "prompt": "Полное описание требуемого результата, без обращения к боту",
                    "city": "Название города из запроса",
                    "query": "Тема или поисковый запрос, без лишних слов",
                    "target": "Точное название или номер государства, указанные пользователем",
                    "text": "Точный текст для озвучивания",
                    "sign": "Английский ключ знака зодиака",
                    "question": "Краткий нейтральный уточняющий вопрос",
                    "level": "Один из уровней pro, max, ultra",
                }.get(self.argument, "Конкретный параметр из обращения пользователя"),
            }
        return {
            "name": self.name, "description": self.description,
            "parameters": {"type": "object", "properties": properties, "required": list(properties)},
        }

    def validate(self, arguments: Any) -> dict:
        if not isinstance(arguments, dict):
            raise ValueError("Arguments must be an object")
        expected = {self.argument} if self.argument else set()
        if set(arguments) != expected:
            raise ValueError("Unexpected or missing arguments")
        if self.argument:
            value = arguments[self.argument]
            limit = 500 if self.direct else 200
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise ValueError("Invalid argument length/type")
            value = value.strip()
            if self.argument == "level" and value not in {"pro", "max", "ultra"}:
                raise ValueError("Invalid planning level")
            return {self.argument: value}
        return {}


TOOLS = (
    ToolSpec("get_weather", "Текущая измеренная погода в конкретном городе", "city"),
    ToolSpec("get_weather_forecast", "Прогноз погоды по дням в городе", "city"),
    ToolSpec("get_holidays", "Сегодняшние праздники из календаря"),
    ToolSpec("search_web", "Поиск публичной информации в интернете, новости и фактчекинг; не искать внутренние данные чата", "query"),
    ToolSpec("search_chat_history", "Найти сообщения только текущего чата по теме, не отправлять их в интернет", "query", group_only=True),
    ToolSpec("recent_chat_history", "Последние 40 доступных сообщений текущего чата, для краткой сводки", group_only=True),
    ToolSpec("chat_activity", "Статистика числа сообщений участников текущего чата за последние 24 часа", group_only=True),
    ToolSpec("my_statistics", "Накопленная статистика только инициатора в текущем чате", group_only=True),
    ToolSpec("chat_lexicon", "Частотные слова текущего чата", group_only=True),
    ToolSpec("my_lexicon", "Частотные слова инициатора в текущем чате (ограниченная выборка)", group_only=True),
    ToolSpec("get_chronicle", "Недавние значимые события из Летописи текущего чата", group_only=True),
    ToolSpec("get_social_graph", "Сильнейшие связи по наблюдаемым взаимодействиям участников за 30 дней", group_only=True),
    ToolSpec("get_world_profile", "Публичный игровой профиль текущего государства, его союзы и войны; только чтение", group_only=True),
    ToolSpec("get_birthdays", "Дни рождения, сохранённые в текущем чате", group_only=True),
    ToolSpec("get_court_cases", "Судебная практика текущего чата (последние решения)", group_only=True),
    ToolSpec("dnd_status", "Текущее публичное состояние партии DnD, без выполнения ходов", group_only=True),
    ToolSpec("dnd_inventory", "Инвентарь только инициатора в текущем DnD", group_only=True),
    ToolSpec("generate_image", "Нарисовать новое изображение по описанию, включая иллюстрации, портреты и вымышленные сцены. Не искать готовые фото, не редактировать вложение. prompt — полное описание желаемого изображения, сохрани детали и надписи пользователя", "prompt", direct=True),
    ToolSpec("find_image", "Найти готовое публичное изображение в интернете, не рисовать. query — только публичный поисковый запрос пользователя", "query", direct=True),
    ToolSpec("find_gif", "Найти готовую публичную GIF-анимацию в интернете, не генерировать видео. query — публичная тема", "query", direct=True),
    ToolSpec("get_horoscope", "Развлекательный гороскоп из текущей ленты по одному знаку зодиака; sign — английский ключ знака, например aries, taurus, gemini, cancer, leo, virgo, libra, scorpio, sagittarius, capricorn, aquarius, pisces", "sign"),
    ToolSpec("speak_text", "Озвучить указанный пользователем текст, без генерации нового содержания", "text", direct=True),
    ToolSpec("radio_episode", "Записать стандартный выпуск Радио Упупы о недавней истории этого чата", direct=True, group_only=True),
)
# The existing comic service owns history -> script -> four images -> collage.
# This is one terminal action, not an arbitrary sequence of read/write tools.
COMIC_TOOL = ToolSpec(
    "generate_chat_comic",
    "Нарисовать комикс по реальным событиям и переписке текущего чата за последние 12 часов: сценарий, четыре панели и подписи. Без аргументов. Не использовать для вымышленных сюжетов или другого периода",
    direct=True, group_only=True,
)
MODEL3D_TOOL = ToolSpec(
    "generate_3d_model", "Создать трёхмерную модель FBX (файл, не изображение) по текстовому описанию объекта",
    "prompt", direct=True,
)
DIPLOMACY_TOOLS = tuple(
    ToolSpec("world_" + action, "Мир Упупы (игра): " + label + ". Только подготовить подтверждение; target — точное название или номер государства",
             "target", direct=True, group_only=True)
    for action, (label, _legacy_pattern) in DIPLOMACY_ACTIONS.items()
)
ATTACHMENT_TOOL = ToolSpec(
    "analyze_attachment",
    "Ответить на вопрос о реальном фото, скриншоте, видео, GIF, аудио или поддерживаемом медиафайле в текущем сообщении или реплае. Читать текст на картинке, оценивать шутку, объяснять смысл, распознавать содержание и отвечать по существу. Уточнения 'это', 'эта шутка', 'что думаешь' относятся к вложению. Не просить повторно прислать уже доступное медиа. Параметров нет: вопрос и файл привязаны к текущему сообщению. Не выбирать для обычного разговора или генерации нового изображения.",
)
REGISTRY = {tool.name: tool for tool in (*TOOLS, *DIPLOMACY_TOOLS, MODEL3D_TOOL, COMIC_TOOL, ATTACHMENT_TOOL)}


def model3d_available() -> bool:
    # Separate PR #893 can be merged before or after this agent PR.
    return importlib.util.find_spec("features.model3d") is not None


DIALOGUE_TOOL = ToolSpec("respond_in_dialogue", "Обычная беседа, вопрос на общие знания, шутка или просьба написать текст, не требующая внешних данных или действий. Не выбирать вместо доступного инструмента.")
CLARIFY_TOOL = ToolSpec("request_clarification", "Попросить недостающий обязательный параметр или уточнить неоднозначное намерение. question — один короткий вопрос", "question")
UNSUPPORTED_TOOL = ToolSpec("unsupported_action", "Пользователь явно просит действие, которое ни один доступный инструмент не умеет выполнять, либо требует недоступный период или комбинацию. Не выбирать если есть подходящая функция.")
ESCALATE_TOOL = ToolSpec("escalate_planning", "Передать сложное планирование более сильной модели до любых действий: pro — сложная неоднозначная задача, max — многошаговый анализ, ultra — несколько независимых источников и параллельные вызовы. Не повышать ради простого рисунка, комикса или одиночного поиска.", "level")
CONTROL_NAMES = frozenset(t.name for t in (DIALOGUE_TOOL, CLARIFY_TOOL, UNSUPPORTED_TOOL, ESCALATE_TOOL))


def available_tools(group: bool, media: bool = True, expert: bool = False, *, has_attachment: bool = False) -> tuple[ToolSpec, ...]:
    """Availability and authorization only; never filter by user wording."""
    tools = (*TOOLS, *DIPLOMACY_TOOLS, COMIC_TOOL, MODEL3D_TOOL)
    actions = tuple(t for t in tools if (group or not t.group_only)
                    and (media or not t.direct)
                    and (t.name != MODEL3D_TOOL.name or model3d_available()))
    return (*actions, *((ATTACHMENT_TOOL,) if media and has_attachment else ()),
            DIALOGUE_TOOL, CLARIFY_TOOL, UNSUPPORTED_TOOL,
            *((ESCALATE_TOOL,) if expert else ()))


def _compact(value: Any) -> str:
    if isinstance(value, str):
        return value[:MAX_RESULT_CHARS]
    return json.dumps(value, ensure_ascii=False, default=str)[:MAX_RESULT_CHARS]


async def execute_read(name: str, arguments: dict, message) -> str:
    chat_id = int(message.chat.id)
    user_id = int(message.from_user.id)
    if name == "analyze_attachment":
        from features.agent_attachments import analyze_attachment
        value = await analyze_attachment(message)
    elif name in {"get_weather", "get_weather_forecast"}:
        from services.weather import get_weather, get_weekly_forecast
        city = arguments["city"]
        if name == "get_weather":
            temp, description = await get_weather(city)
            value = {"city": city, "temperature_c": temp, "description": description}
        else:
            value = {"city": city, "forecast": await get_weekly_forecast(city)}
    elif name == "get_holidays":
        from services.holidays import fetch_today_holidays
        value = [{"title": h.title, "description": h.description[:180], "url": h.url}
                 for h in (await fetch_today_holidays())[:15]]
    elif name == "get_horoscope":
        from services.horoscope import get_forecasts
        forecast = (await get_forecasts()).get(arguments["sign"].lower())
        value = forecast.plain_text if forecast else "Гороскоп для этого знака недоступен."
    elif name == "search_web":
        from services.web_context import get_web_context
        value = await get_web_context(arguments["query"]) or "Поиск не вернул данных."
    elif name in {"search_chat_history", "recent_chat_history"}:
        from core.paths import USER_MESSAGES_LOG_PATH
        from core.history_store import get_history_repository
        repository = get_history_repository(USER_MESSAGES_LOG_PATH)
        if repository is None:
            return "Индекс истории недоступен."
        if name == "search_chat_history":
            rows = await asyncio.to_thread(repository.search, chat_id, arguments["query"], limit=20)
        else:
            rows = await asyncio.to_thread(repository.select, chat_id, limit=40, nonempty=True)
        value = [{"date": row.get("timestamp"), "author": row.get("full_name") or row.get("username"),
                  "text": str(row.get("text") or "")[:250]} for row in rows]
    elif name == "chat_activity":
        from features.statistics import get_chat_participant_activity
        rows = await get_chat_participant_activity(chat_id, period_hours=24, limit=20)
        value = [{k: v for k, v in row.items() if k not in {"user_id", "chat_id"}} for row in rows]
    elif name == "my_statistics":
        from features.stat_rank_settings import get_user_statistics
        value = (await get_user_statistics(str(chat_id), str(user_id)))[0]
    elif name == "chat_lexicon":
        from features.lexicon_settings import get_chat_frequent_words
        value = await get_chat_frequent_words(chat_id, top_n=20)
    elif name == "my_lexicon":
        from features.lexicon_settings import extract_user_messages, clean_text
        rows = await extract_user_messages(user_id, chat_id, sample_size=1000)
        value = Counter(clean_text(" ".join(rows))).most_common(20)
    elif name == "get_chronicle":
        from features.chronicle.config import CHRONICLE_ENABLED
        from features.chronicle.service import recent_events
        if not CHRONICLE_ENABLED:
            return "Летопись отключена."
        value = [{"date": event.event_started_at, "title": event.title,
                  "summary": event.summary[:300]} for event in await recent_events(chat_id, limit=12)]
    elif name == "get_social_graph":
        from features.social_graph.service import get_graph_data, is_social_graph_enabled
        from features.social_graph.analysis import aggregate_edges
        if not is_social_graph_enabled(chat_id):
            return "Соцграф отключён в этом чате."
        graph = await get_graph_data(chat_id)
        edges = sorted(aggregate_edges(graph.interactions), key=lambda e: e.total_weight, reverse=True)[:15]
        value = {"period_days": graph.period_days, "edges": [
            {"a": graph.names.get(e.user_a, "Участник"), "b": graph.names.get(e.user_b, "Участник"),
             "a_to_b": round(e.a_to_b, 2), "b_to_a": round(e.b_to_a, 2)} for e in edges]}
    elif name == "get_world_profile":
        from features.world.service import get_world_service
        profile = await get_world_service().get_profile(chat_id)
        if not profile:
            return "Мир Упупы не включён в этом чате."
        value = {"state": profile.state.title, "world_id": profile.state.world_id,
                 "allies": [s.title for s in profile.allies], "wars": [s.title for s in profile.wars]}
    elif name == "get_birthdays":
        from AI.birthday_calendar import get_birthday_list
        value = await asyncio.to_thread(get_birthday_list, chat_id)
    elif name == "get_court_cases":
        from features.court import list_chat_cases, format_judicial_practice
        value = format_judicial_practice(await list_chat_cases(chat_id, limit=10))
    elif name in {"dnd_status", "dnd_inventory"}:
        from AI import dnd
        from AI.dnd_state_commands import render_status, render_inventory
        if name == "dnd_status":
            value = render_status(dnd, chat_id)
        else:
            value = render_inventory(dnd, chat_id, user_id)
    else:
        raise ValueError("Unknown read tool")
    return _compact(value)


@single_flight("image", per="user", busy_text="Твою прошлую картинку ещё рисую, дождись её.")
async def _image(message, prompt: str) -> None:
    from aiogram.types import BufferedInputFile
    from features.image_generation import generate_image_bytes
    await message.reply("Рисую…")
    data, provider = await generate_image_bytes(prompt, log_context="agent")
    if not data:
        await message.reply("Не удалось нарисовать картинку.")
        return
    await message.reply_photo(BufferedInputFile(data, filename="upupa-agent.png"))


@single_flight("agent_speech", per="user", busy_text="Предыдущий голосовой запрос ещё выполняется.")
async def _speech(message, text: str) -> None:
    from aiogram.types import BufferedInputFile
    from services.speech import synthesize_speech
    audio = await synthesize_speech(text)
    await message.reply_voice(BufferedInputFile(audio.data, filename="upupa-agent." + audio.format))


@single_flight("radio", per="chat", busy_text="📻 Выпуск уже готовится, дождитесь его.")
async def _radio(message) -> None:
    from aiogram.types import BufferedInputFile
    from features.radio.service import build_radio_episode
    if not chat_settings.get(str(message.chat.id), {}).get("radio_enabled", True):
        await message.reply("Радио отключено администраторами этого чата.")
        return
    await message.reply("Готовлю выпуск радио…")
    episode = await build_radio_episode(str(message.chat.id))
    await message.reply_voice(BufferedInputFile(episode.audio, filename="upupa-radio.mp3"))


async def execute_direct(name: str, arguments: dict, message) -> None:
    if name == "generate_chat_comic":
        from AI.comic import process_comic_command
        from core.settings import BLOCKED_USERS
        if message.chat.type not in ("group", "supergroup") or not message.from_user or message.from_user.id in BLOCKED_USERS:
            return
        await process_comic_command(message)
    elif name.startswith("world_") and name.removeprefix("world_") in DIPLOMACY_ACTIONS:
        # Transport adapter: real message, real confirmation callback, no
        # fabricated Telegram updates and no direct state mutation by LLM.
        from handlers.world_interactions import prepare_agent_diplomacy
        await prepare_agent_diplomacy(message, name.removeprefix("world_"), arguments["target"])
    elif name == "generate_3d_model":
        from features.model3d import send_model
        await send_model(message, arguments["prompt"])
    elif name == "generate_image":
        await _image(message, arguments["prompt"])
    elif name in {"find_image", "find_gif"}:
        from services.search import (
            process_image_search, process_gif_search,
            save_and_send_searched_image, save_and_send_gif,
        )
        search, send = (process_image_search, save_and_send_searched_image) if name == "find_image" else (process_gif_search, save_and_send_gif)
        ok, _, data = await search(arguments["query"])
        if ok and data:
            await send(message, data)
        else:
            await message.reply("Не удалось найти файл.")
    elif name == "speak_text":
        await _speech(message, arguments["text"])
    elif name == "radio_episode":
        await _radio(message)
    else:
        raise ValueError("Unknown direct tool")
