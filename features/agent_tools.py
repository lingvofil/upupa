"""Allow-listed agent adapters. Chat/user IDs are bound by the application.

All read tools return data; they never send messages or mutate game state.
Only explicit, standalone media requests can select terminal tools.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import re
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
    pattern: str
    argument: str | None = None
    direct: bool = False
    group_only: bool = False

    def schema(self) -> dict:
        properties = {}
        if self.argument:
            properties[self.argument] = {
                "type": "string", "description": "Конкретный запрос или параметр из обращения пользователя",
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
            return {self.argument: value.strip()}
        return {}


TOOLS = (
    ToolSpec("get_weather", "Текущая измеренная погода в конкретном городе", r"погод|температур|градус", "city"),
    ToolSpec("get_weather_forecast", "Прогноз погоды по дням в городе", r"погод|прогноз|температур", "city"),
    ToolSpec("get_holidays", "Сегодняшние праздники из календаря", r"праздник|праздну"),
    ToolSpec("search_web", "Поиск публичной информации в интернете, новости и фактчекинг; не искать внутренние данные чата", r"новост|интернет|загугл|погугл|фактчек|проверь|что происходит в мире|курс валют", "query"),
    ToolSpec("search_chat_history", "Найти сообщения только текущего чата по теме, не отправлять их в интернет", r"истори[ию]|архив|обсужда|говорил|писал|сообщени|цитат|вспомн|мем|срач", "query", group_only=True),
    ToolSpec("recent_chat_history", "Последние 40 доступных сообщений текущего чата, для краткой сводки", r"чобыло|пропустил|пропустила|сводк|что было|что происходило|срач|итог", group_only=True),
    ToolSpec("chat_activity", "Статистика числа сообщений участников текущего чата за последние 24 часа", r"статистик|активн|флуд|больше всех|сколько.*сообщен|лидер|писал", group_only=True),
    ToolSpec("my_statistics", "Накопленная статистика только инициатора в текущем чате", r"статистик|сколько.*я|мой ранг|мои сообщени", group_only=True),
    ToolSpec("chat_lexicon", "Частотные слова текущего чата", r"лексикон|словечк|част.*слов|материт|слов[ао]", group_only=True),
    ToolSpec("my_lexicon", "Частотные слова инициатора в текущем чате (ограниченная выборка)", r"лексикон|мои слов|мой стиль|как я пишу", group_only=True),
    ToolSpec("get_chronicle", "Недавние значимые события из Летописи текущего чата", r"летопис|зал славы|хроник|событи|мем|итог", group_only=True),
    ToolSpec("get_social_graph", "Сильнейшие связи по наблюдаемым взаимодействиям участников за 30 дней", r"соцграф|отношени|связ[ьи]|фракци|сблиз|центров|кто с кем|досье", group_only=True),
    ToolSpec("get_world_profile", "Публичный игровой профиль текущего государства, его союзы и войны; только чтение", r"государств|дипломат|союз|войн|мира упупы|авторитет|санкци", group_only=True),
    ToolSpec("get_birthdays", "Дни рождения, сохранённые в текущем чате", r"дн[ияиь] рожден|день рожден|именинник|др\b", group_only=True),
    ToolSpec("get_court_cases", "Судебная практика текущего чата (последние решения)", r"суд|вердикт|рассуд|решени.*спор", group_only=True),
    ToolSpec("dnd_status", "Текущее публичное состояние партии DnD, без выполнения ходов", r"днд|dnd|партия|квест|герой|инвентар", group_only=True),
    ToolSpec("dnd_inventory", "Инвентарь только инициатора в текущем DnD", r"инвентар|мои вещи|мой герой", group_only=True),
    ToolSpec("generate_image", "Создать одно новое изображение по явной просьбе пользователя, не редактировать вложение", r"(нарисуй|сгенерируй|создай|сделай).{0,70}(картин|изображен|иллюстрац|портрет|обложк)|нарисуй", "prompt", direct=True),
    ToolSpec("speak_text", "Озвучить указанный пользователем текст, без генерации нового содержания", r"озвучь|прочитай вслух|произнеси", "text", direct=True),
    ToolSpec("radio_episode", "Записать стандартный выпуск Радио Упупы о недавней истории этого чата", r"(сделай|запиши|подготовь|включи).{0,50}(радио|выпуск радио)", direct=True, group_only=True),
)
# The existing comic service owns history -> script -> four images -> collage.
# This is one terminal action, not an arbitrary sequence of read/write tools.
COMIC_TOOL = ToolSpec(
    "generate_chat_comic",
    "Создать штатный комикс из четырёх панелей по последним 12 часам текущего чата",
    r"комикс", direct=True, group_only=True,
)
_COMIC_REQUEST = re.compile(
    r"^\s*(?:(?:упупа|пися)[\s,!:]+)?"
    r"(?:(?:а\s+)?(?:ты\s+)?(?:можешь|можно|давай)\s+)?"
    r"(?:пожалуйста[\s,]+)?"
    r"(?:нарисуй|нарисовать|рисуй|рисовать|сделай|сделать|создай|создать|"
    r"сгенерируй|сгенерировать)\s+(?:нам\s+)?комикс"
    r"(?:\s+(?:по\s+(?:чату|истории\s+чата|переписке)|про\s+(?:нас|чат)|"
    r"о\s+событиях\s+чата|за\s+последние\s+12\s+часов))?"
    r"(?:[\s,]+пожалуйста)?[\s.!?]*$", re.I,
)


def is_chat_comic_request(text: str) -> bool:
    """Only explicit standalone requests for the standard chat comic."""
    return bool(_COMIC_REQUEST.fullmatch(text))


MODEL3D_TOOL = ToolSpec(
    "generate_3d_model", "Создать 3D-модель FBX по явному текстовому описанию",
    r"(?:создай|сгенерируй|сделай|смоделируй|нарисуй|построй).{0,45}(?:3\s*d|3д|3-д|тр[её]хмерн|объ[её]мн.{0,10}модел)|смоделируй",
    "prompt", direct=True,
)
DIPLOMACY_TOOLS = tuple(
    ToolSpec("world_" + action, "Мир Упупы (игра): " + label + ". Только подготовить подтверждение; target — точное название или номер государства",
             pattern, "target", direct=True, group_only=True)
    for action, (label, pattern) in DIPLOMACY_ACTIONS.items()
)
REGISTRY = {tool.name: tool for tool in (*TOOLS, *DIPLOMACY_TOOLS, MODEL3D_TOOL, COMIC_TOOL)}


def model3d_available() -> bool:
    # Separate PR #893 can be merged before or after this agent PR.
    return importlib.util.find_spec("features.model3d") is not None


def select_tools(text: str, group: bool, media: bool = True) -> tuple[ToolSpec, ...]:
    """Shortlist by local cues, no extra LLM classifier or full tool catalog."""
    if is_chat_comic_request(text):
        return (COMIC_TOOL,) if group and media else ()
    diplomacy = tuple(t for t in DIPLOMACY_TOOLS if group and re.search(t.pattern, text, re.I))
    if diplomacy:
        # Diplomatic operations have their own confirmation and may never be
        # grouped with unrelated read or media operations.
        return diplomacy if len(diplomacy) == 1 else ()
    if media and model3d_available() and re.search(MODEL3D_TOOL.pattern, text, re.I):
        return (MODEL3D_TOOL,)
    selected = tuple(
        tool for tool in TOOLS if (group or not tool.group_only)
        and (media or not tool.direct) and re.search(tool.pattern, text, re.I)
    )
    # A direct media tool must never be smuggled into a read/compose task.
    # Compound media tasks remain native until artifact/dependency support lands.
    direct = tuple(t for t in selected if t.direct)
    reads = tuple(t for t in selected if not t.direct)
    if direct and reads:
        return ()
    if len(direct) > 1:
        return ()
    return selected


def _compact(value: Any) -> str:
    if isinstance(value, str):
        return value[:MAX_RESULT_CHARS]
    return json.dumps(value, ensure_ascii=False, default=str)[:MAX_RESULT_CHARS]


async def execute_read(name: str, arguments: dict, message) -> str:
    chat_id = int(message.chat.id)
    user_id = int(message.from_user.id)
    if name in {"get_weather", "get_weather_forecast"}:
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
    elif name == "speak_text":
        await _speech(message, arguments["text"])
    elif name == "radio_episode":
        await _radio(message)
    else:
        raise ValueError("Unknown direct tool")
