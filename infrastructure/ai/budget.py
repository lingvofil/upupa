"""Cross-process quota reservations. No prompts, IDs or credentials on disk."""

import os
import re
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from infrastructure.ai.execution import _extract_token_usage


class Unavailable(RuntimeError):
    pass


class Deferred(Unavailable):
    """No request was made because of a quota or cooldown."""


@contextmanager
def transaction():
    with (
        closing(
            sqlite3.connect(os.getenv("UPUPA_AI_DB", "ai_budget.sqlite3"), timeout=4)
        ) as db,
        db,
    ):
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS spend(
            period TEXT, model TEXT, feature TEXT, pool TEXT,
            calls INTEGER, units INTEGER, errors INTEGER, estimated INTEGER,
            PRIMARY KEY(period,model,feature,pool))""")
        db.execute(
            "CREATE TABLE IF NOT EXISTS pauses(model TEXT PRIMARY KEY, until REAL, reason TEXT)"
        )
        yield db


def cooldown(exc):
    msg = str(exc).lower()
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if "user location is not supported" in msg:
        return 21600, "регион"
    if status in (401, 403, 404) or "decommissioned" in msg:
        return 3600, "доступ или модель"
    if status == 429 or "429" in msg or "rate limit" in msg:
        retry = getattr(getattr(exc, "response", None), "headers", {}).get(
            "Retry-After"
        )
        wait = re.search(r"try again in ((?:[\d.]+(?:ms|[hms]))+)", msg)
        daily = any(x in msg for x in ("per day", "daily", "tpd", "rpd"))
        seconds = 3600 if daily else 60
        if wait:
            seconds = sum(
                float(n) * {"h": 3600, "m": 60, "s": 1, "ms": 0.001}[u]
                for n, u in re.findall(r"([\d.]+)(ms|[hms])", wait[1])
            )
        if retry and str(retry).isdigit():
            seconds = int(retry)
        return max(
            60 if daily else 5, seconds + 1
        ), "суточный лимит" if daily else "лимит"
    if status == 400 or isinstance(exc, ValueError):
        return 0, "запрос"
    return 30, "ошибка"


def pause(model, exc):
    seconds, reason = cooldown(exc)
    response = getattr(exc, "response", None)
    if model.startswith("cf/") and getattr(response, "status_code", None) == 429:
        try:
            errors = response.json()["errors"]
            if any(str(item.get("code")) == "4006" for item in errors):
                model = "cf/*"
                seconds, reason = 86405 - time.time() % 86400, "суточный лимит"
        except (ValueError, KeyError, TypeError, AttributeError):
            pass
    if seconds:
        with transaction() as db:
            db.execute(
                """INSERT INTO pauses VALUES(?,?,?) ON CONFLICT(model) DO UPDATE
                SET until=excluded.until,reason=excluded.reason WHERE excluded.until>until""",
                (model, time.time() + seconds, reason),
            )


def check(db, model):
    if db.execute(
        "SELECT 1 FROM pauses WHERE model IN (?,?) AND until>?",
        (model, "cf/*" if model.startswith("cf/") else model, time.time()),
    ).fetchone():
        raise Deferred(model)


def period(model):
    return datetime.now(timezone.utc).strftime(
        "%Y-%m" if model == "azure" else "%Y-%m-%d"
    )


def scope(model):
    return "cf/%" if model.startswith("cf/") else model


def call(
    model, feature, invoke, *, pool="other", reserve=0, cap=0, calls=0, meter=None
):
    key = (period(model), model, feature, pool)
    with transaction() as db:
        check(db, model)
        used, count = db.execute(
            """SELECT coalesce(sum(units),0),coalesce(sum(calls),0)
            FROM spend WHERE period=? AND model LIKE ?""",
            (key[0], scope(model)),
        ).fetchone()
        if (cap and used + reserve > cap) or (calls and count >= calls):
            raise Deferred(model)
        if pool in ("chat", "game", "reserve"):
            fraction = {"chat": 0.7, "game": 0.2, "reserve": 0.1}[pool]
            spent, n = db.execute(
                """SELECT coalesce(sum(units),0),coalesce(sum(calls),0)
                FROM spend WHERE period=? AND model=? AND pool=?""",
                (key[0], model, pool),
            ).fetchone()
            if spent + reserve > cap * fraction or n >= calls * fraction:
                raise Deferred(pool)
        db.execute(
            """INSERT INTO spend VALUES(?,?,?,?,1,?,0,0)
            ON CONFLICT(period,model,feature,pool) DO UPDATE SET calls=calls+1,units=units+excluded.units""",
            (*key, reserve),
        )
    actual, error, estimated = reserve, 0, 0
    try:
        result = invoke()
        if not result or (isinstance(result, str) and not result.strip()):
            raise ValueError("empty response")
        if meter:
            actual = meter(result)
        elif model.startswith("gigachat"):
            actual = _extract_token_usage(result)["total_tokens"] or 0
        elif reserve and model.startswith("groq/"):
            tokens = _extract_token_usage(result)["total_tokens"]
            actual, estimated = tokens or reserve, int(not tokens)
        return result
    except Exception as exc:
        error = 1
        actual = 0
        pause(model, exc)
        raise
    finally:
        with transaction() as db:
            db.execute(
                """UPDATE spend SET units=units+?,errors=errors+?,estimated=estimated+?
                WHERE period=? AND model=? AND feature=? AND pool=?""",
                (actual - reserve, error, estimated, *key),
            )


def chronicle_available():
    with transaction() as db:
        try:
            check(db, "cf/text")
        except Unavailable:
            return False
        return (
            db.execute(
                "SELECT coalesce(sum(units),0) FROM spend WHERE period=? AND model LIKE 'cf/%'",
                (period("day"),),
            ).fetchone()[0]
            < 7300
        )


def report():
    lines = ["AI Upupa · сегодня UTC · локальные счётчики"]
    with transaction() as db:
        shared = db.execute(
            "SELECT coalesce(sum(units),0) FROM spend WHERE period=? AND model LIKE 'cf/%'",
            (period("day"),),
        ).fetchone()[0]
        lines.append(f"Cloudflare ≈{shared}/9000 нейронов · летопись до 7500")
        for model, n, units, errors, est in db.execute(
            """SELECT model,sum(calls),sum(units),sum(errors),sum(estimated)
                FROM spend WHERE period IN (?,?) GROUP BY model""",
            (period("day"), period("azure")),
        ):
            unit = (
                "нейронов ≈"
                if model.startswith("cf/")
                else "симв. за месяц"
                if model == "azure"
                else "токенов"
            )
            limit = {
                "openrouter": 50,
                "groq/120b": 100,
                "groq/20b": 100,
                "groq/qwen": 100,
                "whisper": 100,
            }.get(model)
            lines.append(
                f"{model} · {n}"
                + (f"/{limit}" if limit else "")
                + f" выз., ошибок {errors}"
                + (f", {unit} {'≈' if est else ''}{units}" if units else "")
            )
        for model, until, reason in db.execute(
            "SELECT * FROM pauses WHERE until>?", (time.time(),)
        ):
            lines.append(f"⏸ {model} · {reason} · ещё {int(until - time.time()) + 1} с")
        for model, pool, tokens, n in db.execute(
            """SELECT model,pool,sum(units),sum(calls) FROM spend WHERE period=?
               AND pool IN ('chat','game','reserve') GROUP BY model,pool""",
            (period("day"),),
        ):
            label, cap = {
                "chat": ("диалог", 70),
                "game": ("игры", 20),
                "reserve": ("резерв", 10),
            }[pool]
            lines.append(
                f"{model} · {label} {tokens}/{cap * 2000} ток., {n}/{cap} выз."
            )
        lines.append("По функциям · вызовы / ошибки")
        for feature, n, e, tokens, neurons in db.execute(
            """SELECT feature,sum(calls),sum(errors),
            sum(CASE WHEN model LIKE 'groq/%' THEN units ELSE 0 END),
            sum(CASE WHEN model LIKE 'cf/%' THEN units ELSE 0 END) FROM spend
            WHERE period IN (?,?) GROUP BY feature ORDER BY sum(calls) DESC LIMIT 25""",
            (period("day"), period("azure")),
        ):
            lines.append(
                f"{feature} · {n} / {e}"
                + (f" · {tokens} ток." if tokens else "")
                + (f" · ≈{neurons} нейр." if neurons else "")
            )
    return "\n".join(lines)[:3900]
