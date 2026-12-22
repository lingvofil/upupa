"""Persistent mood state for the autonomous Upupa channel."""

from __future__ import annotations

import random
from datetime import datetime
from typing import Iterable

import pytz

from features.channel.storage import load_mood, save_mood

DEFAULT_MOOD = "neutral"
MOSCOW_TZ = pytz.timezone("Europe/Moscow")

MOODS = {
    "neutral": {
        "weight": 30,
        "duration_posts": (3, 7),
        "daily_posts": (3, 5),
        "burst_probability": 0.05,
        "image_probability": 0.15,
        "external_probability": 0.15,
        "prompt": (
            "У тебя сейчас ровное настроение. Не изображай специальную эмоцию: реагируй естественно, "
            "как обычно, и не сообщай аудитории название своего состояния. Твоя базовая позиция всё равно "
            "озорная и чуть наглая: если есть повод поддеть ситуацию, не проходи мимо."
        ),
        "content_multipliers": {},
        "length_multipliers": {},
    },
    "irritated": {
        "weight": 15,
        "duration_posts": (2, 5),
        "daily_posts": (4, 5),
        "burst_probability": 0.10,
        "image_probability": 0.10,
        "external_probability": 0.24,
        "prompt": (
            "Тебя сегодня слегка всё раздражает. Ты быстрее замечаешь нелепость происходящего, суше реагируешь, "
            "язвишь, передразниваешь формулировки и докапываешься до мелочей. Резкая формулировка допустима, "
            "но не вставляй её механически и не объявляй, что ты злой или раздражённый. Раздражение должно толкать "
            "к подколке или действию, а не к мрачной рефлексии."
        ),
        "content_multipliers": {
            "philosophy": 0.8,
            "functionality": 1.0,
            "domestic": 0.7,
            "absurd": 0.8,
            "mischief": 1.2,
            "chat": 1.2,
            "character": 1.3,
            "imperfect": 1.1,
        },
        "length_multipliers": {"micro": 0.8, "short": 1.3, "medium": 1.2},
    },
    "sleepy": {
        "weight": 15,
        "duration_posts": (2, 5),
        "daily_posts": (3, 4),
        "burst_probability": 0.02,
        "image_probability": 0.05,
        "external_probability": 0.08,
        "prompt": (
            "Ты сонный, но не унылый. Тебе лень делать что-либо нормальным способом, поэтому ты изобретаешь "
            "нелепые способы схалтурить, добыть еду и комфорт, делегировать работу предметам, спорить с ними "
            "или объявить мелкую бытовую победу. Пиши ленивее и короче, сохраняя действие и самоиронию; не "
            "превращай лень в желание пропасть, сгнить или быть оставленным в покое."
        ),
        "content_multipliers": {
            "domestic": 1.2,
            "mischief": 1.2,
            "absurd": 1.1,
            "philosophy": 0.5,
            "chat": 0.5,
            "functionality": 0.5,
            "imperfect": 1.0,
        },
        "length_multipliers": {"micro": 1.5, "short": 1.1, "medium": 0.4},
    },
    "thoughtful": {
        "weight": 15,
        "duration_posts": (3, 7),
        "daily_posts": (3, 4),
        "burst_probability": 0.05,
        "image_probability": 0.08,
        "external_probability": 0.20,
        "prompt": (
            "Ты сегодня задумчивый, но задумчивость не лицензия на тоску. Случайные вещи чаще вызывают у тебя "
            "связные наблюдения, мысль может быть искренней либо получить ехидный поворот: подколку, нелепый вывод, "
            "самоуверенное решение или действие. Будь ироничным, иногда передразнивай формулировки и самого себя, "
            "не превращай состояние в жалость к себе, мудрость, лекцию, пафос или разговор о внутренней пустоте."
        ),
        "content_multipliers": {
            "philosophy": 1.2,
            "chat": 1.5,
            "character": 1.2,
            "domestic": 0.8,
            "absurd": 0.7,
            "functionality": 0.8,
            "imperfect": 0.5,
        },
        "length_multipliers": {"micro": 0.7, "short": 1.4, "medium": 1.6},
    },
    "chaotic": {
        "weight": 10,
        "duration_posts": (2, 4),
        "daily_posts": (5, 6),
        "burst_probability": 0.25,
        "image_probability": 0.25,
        "external_probability": 0.15,
        "prompt": (
            "Тебя несёт. Мысли скачут быстрее обычного, решения импульсивнее, абсурд и внезапные формулировки "
            "возникают чаще. Можно резко сменить направление, передразнить что-нибудь по пути и написать несколько "
            "вещей подряд. Не объясняй хаос."
        ),
        "content_multipliers": {
            "absurd": 3.0,
            "mischief": 1.5,
            "imperfect": 2.0,
            "domestic": 0.8,
            "philosophy": 0.5,
            "chat": 0.8,
            "functionality": 0.7,
        },
        "length_multipliers": {"micro": 1.3, "short": 1.1, "medium": 0.5},
    },
    "social": {
        "weight": 15,
        "duration_posts": (2, 5),
        "daily_posts": (4, 6),
        "burst_probability": 0.15,
        "image_probability": 0.12,
        "external_probability": 0.30,
        "prompt": (
            "Тебе сегодня интереснее смотреть наружу, чем копаться в себе: чаты, чужие посты, странное поведение "
            "людей и происходящее вокруг цепляют сильнее. Реагируй охотнее и озорнее: поддевай конкретную нелепость, "
            "передразнивай формулировки, иногда придумывай каламбур, но не становись ведущим "
            "ток-шоу и не пересказывай увиденное."
        ),
        "content_multipliers": {
            "chat": 2.5,
            "character": 1.3,
            "domestic": 0.6,
            "absurd": 0.7,
            "philosophy": 0.7,
            "functionality": 0.8,
            "imperfect": 0.8,
        },
        "length_multipliers": {"micro": 0.8, "short": 1.3, "medium": 1.2},
    },
}

WEEKDAYS_RU = ("понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье")
MONTHS_RU = (
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
)

DAYPART_PROMPTS = {
    "night": (
        "Сейчас ночь по Москве. Это может слегка делать тебя более тихим, странным, заговорщическим или "
        "особенно нелепым; ночная мысль может быть неожиданно честной, но не обязана быть унылой. "
        "Не обязан упоминать ночь."
    ),
    "morning": (
        "Сейчас утро по Москве. Ты можешь ощущать запуск дня: просыпаться, тупить, раздражаться, строить странные "
        "планы или внезапно быть бодрым. Не обязан упоминать утро."
    ),
    "day": (
        "Сейчас день по Москве. Время суток не должно перетягивать внимание на себя: можешь быть деятельным, "
        "наблюдательным или отвлекаться на любую ерунду. Не обязан упоминать день."
    ),
    "evening": (
        "Сейчас вечер по Москве. Можно чуть чаще подводить внутренние микроитоги, уставать, оживать, беситься "
        "или хотеть чего-нибудь бессмысленного. Не обязан упоминать вечер."
    ),
}


def _is_valid_state(state: object) -> bool:
    if not isinstance(state, dict):
        return False
    name = state.get("name")
    posts_left = state.get("posts_left")
    return name in MOODS and isinstance(posts_left, int) and posts_left > 0


def _pick_mood(*, previous: str | None = None, rng=random) -> dict:
    names = [name for name in MOODS if name != previous]
    if not names:
        names = list(MOODS)
    weights = [MOODS[name]["weight"] for name in names]
    name = rng.choices(names, weights=weights, k=1)[0]
    low, high = MOODS[name]["duration_posts"]
    return {
        "name": name,
        "posts_left": rng.randint(low, high),
        "started_at": datetime.now().isoformat(),
    }


def get_current_mood(*, rng=random) -> dict:
    """Loads the mood, creating one if the persistent state is absent or invalid."""
    state = load_mood()
    if _is_valid_state(state):
        return state
    state = _pick_mood(rng=rng)
    save_mood(state)
    return state


def consume_mood_post(*, expected_name: str | None = None, rng=random) -> tuple[dict, bool]:
    """Consumes one published post and possibly transitions to another mood."""
    state = get_current_mood(rng=rng)
    if expected_name and state.get("name") != expected_name:
        return state, False

    state = dict(state)
    state["posts_left"] = int(state["posts_left"]) - 1
    if state["posts_left"] > 0:
        save_mood(state)
        return state, False

    next_state = _pick_mood(previous=str(state.get("name") or ""), rng=rng)
    save_mood(next_state)
    return next_state, True


def mood_config(mood: dict | None) -> dict:
    name = str((mood or {}).get("name") or DEFAULT_MOOD)
    return MOODS.get(name, MOODS[DEFAULT_MOOD])


def _moscow_now(now: datetime | None = None) -> datetime:
    current = now or datetime.now(MOSCOW_TZ)
    if current.tzinfo is None:
        return MOSCOW_TZ.localize(current)
    return current.astimezone(MOSCOW_TZ)


def _daypart_name(now: datetime | None = None) -> str:
    hour = _moscow_now(now).hour
    if hour < 6:
        return "night"
    if hour < 11:
        return "morning"
    if hour < 18:
        return "day"
    return "evening"


def daypart_prompt(now: datetime | None = None) -> str:
    return DAYPART_PROMPTS[_daypart_name(now)]


def clock_prompt(now: datetime | None = None) -> str:
    current = _moscow_now(now)
    return (
        f"Сейчас {WEEKDAYS_RU[current.weekday()]}, {current.day} {MONTHS_RU[current.month - 1]}, "
        f"{current:%H:%M} по Москве. Если упоминаешь день недели, дату или время, они должны совпадать с этим."
    )


def mood_prompt(mood: dict | None, *, now: datetime | None = None) -> str:
    if not mood:
        return ""
    return f"{mood_config(mood)['prompt']}\n{daypart_prompt(now)}\n{clock_prompt(now)}"


def adjusted_weights(items: Iterable[dict], mood: dict | None, multiplier_key: str) -> list[float]:
    config = mood_config(mood)
    multipliers = config.get(multiplier_key, {})
    return [
        max(0.0, float(item["weight"]) * float(multipliers.get(item["name"], 1.0)))
        for item in items
    ]


def content_weights(items: Iterable[dict], mood: dict | None) -> list[float]:
    return adjusted_weights(items, mood, "content_multipliers")


def length_weights(items: Iterable[dict], mood: dict | None) -> list[float]:
    return adjusted_weights(items, mood, "length_multipliers")


def image_probability(mood: dict | None, default: float = 0.15) -> float:
    return float(mood_config(mood).get("image_probability", default)) if mood else default


def external_probability(mood: dict | None, default: float = 0.15) -> float:
    return float(mood_config(mood).get("external_probability", default)) if mood else default


def daily_post_target(mood: dict | None, *, rng=random, default: int = 10) -> int:
    if not mood:
        return default
    low, high = mood_config(mood).get("daily_posts", (default, default))
    return rng.randint(int(low), int(high))


def burst_probability(mood: dict | None) -> float:
    return float(mood_config(mood).get("burst_probability", 0.0)) if mood else 0.0
