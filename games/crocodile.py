#crocodile.py

import asyncio
import base64
import logging
import os
import random
import time
import json
import html
import re
from functools import partial
from typing import Dict, Optional

from aiohttp import web
import socketio
from aiogram import types
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    BufferedInputFile,
    InputMediaPhoto,
)
from thefuzz import fuzz

from core.chronicle_sink import chronicle_participant, report_chronicle_event
from core.loader import bot
from core.paths import PROJECT_ROOT
from core.telegram_markup import escape_markdown, send_markdown_or_plain
from core.settings import API_TOKEN
from games.token_dashboard import serve_token_dashboard, token_dashboard_api
from games.social_webapp import serve_social_app, social_api
from games.guru_webapp import guru_api, serve_guru
from games.gavno_webapp import gavno_api, serve_gavno, stop_gavno
from games.sasulka_webapp import sasulka_api, serve_sasulka
from games.model3d_webapp import model3d_api, serve_model3d, cleanup_context as model3d_cleanup
from games.webapp_auth import (
    WebAppAuthError,
    authorize_crocodile_drawer,
    normalize_crocodile_room,
    validate_telegram_init_data,
)

# ================== НАСТРОЙКИ ==================
BOT_USERNAME = "expertyebaniebot"
WEB_APP_SHORT_NAME = "upupadile"
SOCKET_SERVER_HOST = "127.0.0.1"
SOCKET_SERVER_PORT = 8080

# Как часто обновлять картинку в существующем сообщении
PREVIEW_UPDATE_INTERVAL = 2.5  # сек

# Как часто "поднимать" картинку вниз (переотправлять сообщением)
BUMP_INTERVAL = 90  # сек

# Сколько лидеров показывать после игры
LEADERBOARD_TOP = 10

# Реакции на догадки
CORRECT_GUESS_REACTION = "💋"
CLOSE_GUESS_REACTION = "👀"
CLOSE_GUESS_MIN_RATIO = 80
CLOSE_GUESS_MIN_LENGTH = 4

# Файлы данных
WORDS_FILE = os.path.join(os.path.dirname(__file__), "crocowords.txt")
SCORES_FILE = os.path.join(os.path.dirname(__file__), "crocodile_scores.json")

BLANK_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
)

# chat_id(str) -> session dict
game_sessions: dict[str, dict] = {}
_task_supervisor = None


def configure_task_supervisor(supervisor):
    """Передать владельца динамических задач игры из composition root."""
    global _task_supervisor
    _task_supervisor = supervisor


def _start_background_task(coro, *, name: str):
    if _task_supervisor is None:
        coro.close()
        raise RuntimeError("Crocodile task supervisor is not configured")
    return _task_supervisor.start(coro, name=name)


# chat_id(str) -> { user_id(str): {"pts": int, "name": str} }
_scores: Dict[str, Dict[str, dict]] = {}

# =============== socket.io server ===============
# python-socketio's default CORS policy is same-origin. Do not widen it to '*':
# the Mini App and its Socket.IO endpoint are served from the same origin.
sio = socketio.AsyncServer(
    async_mode="aiohttp",
    ping_timeout=60,
    ping_interval=25,
    max_http_buffer_size=10 * 1024 * 1024,
)
app = web.Application(client_max_size=20 * 1024 * 1024)
sio.attach(app)
app.cleanup_ctx.append(model3d_cleanup)


# ================== УТИЛИТЫ ==================
def get_chat_id_from_room(room: str) -> str:
    """room = tg start_param пример: m4611982229 -> -4611982229"""
    room = str(room)
    if room.startswith("m"):
        return str(int(room.replace("m", "-")))
    return room


def drawer_preview_caption(session: dict) -> str:
    """Подпись превью холста; имя экранировано для legacy Markdown."""
    return f"🎨 *Рисует:* {escape_markdown(session.get('drawer_name') or 'Player')}"


def _load_words() -> list[str]:
    """Читает слова из crocowords.txt"""
    try:
        if not os.path.exists(WORDS_FILE):
            return ["кот", "дом", "лес", "кит", "сыр", "сок", "мяч", "жук", "зуб", "нос"]
        out = []
        with open(WORDS_FILE, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                out.append(s)
        if not out:
            return ["кот", "дом", "лес", "кит", "сыр"]
        return out
    except Exception as e:
        logging.error(f"[crocodile] Failed to load words: {e}", exc_info=True)
        return ["кот", "дом", "лес"]


def _pick_word() -> str:
    words = _load_words()
    return random.choice(words)


def _normalize_guess(s: str) -> str:
    return " ".join(s.strip().lower().replace("ё", "е").split())


def _contains_answer(text: str, word: str) -> bool:
    """Проверяет, встречается ли ответ в сообщении как отдельное слово/фраза."""
    normalized_text = _normalize_guess(text)
    normalized_word = _normalize_guess(word)
    if not normalized_text or not normalized_word:
        return False
    pattern = rf"(?<!\w){re.escape(normalized_word)}(?!\w)"
    return re.search(pattern, normalized_text) is not None


def _is_close_guess(guess: str, word: str) -> bool:
    """Похожая по написанию догадка, но не точное совпадение."""
    if not guess or not word or guess == word:
        return False
    if min(len(guess), len(word)) < CLOSE_GUESS_MIN_LENGTH:
        return False
    return fuzz.ratio(guess, word) >= CLOSE_GUESS_MIN_RATIO


async def _safe_react_to_guess(msg: types.Message, emoji: str) -> None:
    """Ставит реакцию, не ломая игру, если реакция запрещена в чате."""
    try:
        await bot.set_message_reaction(
            chat_id=msg.chat.id,
            message_id=msg.message_id,
            reaction=[types.ReactionTypeEmoji(emoji=emoji)],
        )
    except Exception as e:
        logging.warning(
            "[crocodile] failed to react chat=%s message=%s emoji=%s: %s",
            msg.chat.id,
            msg.message_id,
            emoji,
            e,
        )


def _scores_load():
    global _scores
    try:
        if os.path.exists(SCORES_FILE):
            with open(SCORES_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = {}
        normalized: Dict[str, Dict[str, dict]] = {}
        for cid, table in (raw or {}).items():
            normalized[str(cid)] = {}
            if not isinstance(table, dict):
                continue
            for uid, v in table.items():
                uid = str(uid)
                if isinstance(v, int):
                    normalized[str(cid)][uid] = {"pts": int(v), "name": ""}
                elif isinstance(v, dict):
                    pts = int(v.get("pts", 0))
                    name = str(v.get("name", "") or "")
                    normalized[str(cid)][uid] = {"pts": pts, "name": name}
        _scores = normalized
    except Exception as e:
        logging.error(f"[scores] load failed: {e}", exc_info=True)
        _scores = {}


def _scores_save():
    try:
        with open(SCORES_FILE, "w", encoding="utf-8") as f:
            json.dump(_scores, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logging.error(f"[scores] save failed: {e}", exc_info=True)


CHRONICLE_SCORE_MILESTONES = frozenset({25, 50, 100, 200, 300, 500, 750, 1000})
CHRONICLE_MIN_LEADER_POINTS = 10


def _leader(table: dict) -> tuple[str, int] | None:
    if not table:
        return None
    uid, row = max(table.items(), key=lambda item: int(item[1].get("pts", 0)))
    return uid, int(row.get("pts", 0))


def _report_score_to_chronicle(chat_id: str, uid: str, before_leader: tuple[str, int] | None) -> None:
    """Only rare score moments reach the Chronicle: round milestones and a new leader."""
    table = _scores.get(chat_id) or {}
    row = table.get(uid) or {}
    pts = int(row.get("pts", 0))
    name = str(row.get("name") or "Игрок")
    facts = []
    if pts in CHRONICLE_SCORE_MILESTONES:
        facts.append(f"{name} набрал {pts} очков в Крокодиле за всё время.")
    if (
        before_leader is not None
        and before_leader[0] != uid
        and pts > before_leader[1]
        and pts >= CHRONICLE_MIN_LEADER_POINTS
    ):
        previous = table.get(before_leader[0]) or {}
        facts.append(
            f"{name} вышел на первое место рейтинга Крокодила с {pts} очками, "
            f"обогнав {previous.get('name') or 'прежнего лидера'} ({before_leader[1]})."
        )
    if not facts or not str(chat_id).startswith("-"):
        return
    try:
        user_id = int(uid)
    except ValueError:
        return
    report_chronicle_event(
        chat_id=int(chat_id),
        context="Крокодил: " + " ".join(facts),
        source="crocodile",
        participants=[chronicle_participant(user_id, name)],
    )


def add_point(chat_id: str, user_id: int, user_name: str = ""):
    cid = str(chat_id)
    uid = str(user_id)
    if cid not in _scores:
        _scores[cid] = {}
    before_leader = _leader(_scores[cid])
    if uid not in _scores[cid]:
        _scores[cid][uid] = {"pts": 0, "name": ""}
    _scores[cid][uid]["pts"] = int(_scores[cid][uid].get("pts", 0)) + 1
    if user_name:
        _scores[cid][uid]["name"] = str(user_name)
    _scores_save()
    try:
        _report_score_to_chronicle(cid, uid, before_leader)
    except Exception as exc:
        logging.warning("[crocodile] chronicle report failed: %s", exc)


def format_leaderboard(chat_id: str, title: str = "🏆 Рейтинг игроков") -> str:
    cid = str(chat_id)
    table = _scores.get(cid, {})
    if not table:
        return f"{title}\n(пока пусто)"
    items = sorted(
        table.items(),
        key=lambda x: int((x[1] or {}).get("pts", 0)),
        reverse=True,
    )[:LEADERBOARD_TOP]
    lines = [title]
    for i, (_uid, data) in enumerate(items, start=1):
        pts = int((data or {}).get("pts", 0))
        name = ((data or {}).get("name") or "").strip() or "игрок"
        safe_name = html.escape(name.replace("@", "@\u200b"))
        lines.append(f"{i}. {safe_name} — <b>{pts}</b>")
    return "\n".join(lines)


async def _safe_delete_message(chat_id: int, message_id: int) -> bool:
    """Удалить сообщение и сообщить, можно ли безопасно публиковать замену."""
    try:
        await bot.delete_message(chat_id, message_id)
        return True
    except Exception as e:
        # Если сообщение уже исчезло, замена всё равно безопасна. Любая другая
        # ошибка удаления означает, что старое превью могло остаться в чате.
        if "message to delete not found" in str(e).lower():
            return True
        logging.warning(
            "[crocodile] failed to delete message chat=%s message=%s: %s",
            chat_id,
            message_id,
            e,
        )
        return False


async def _safe_edit_media(chat_id: int, message_id: int, image_bytes: bytes, caption: str):
    try:
        media = InputMediaPhoto(
            media=BufferedInputFile(image_bytes, filename="preview.jpg"),
            caption=caption,
            parse_mode="Markdown",
        )
        await bot.edit_message_media(
            media=media,
            chat_id=chat_id,
            message_id=message_id,
        )
    except Exception as e:
        if "message is not modified" not in str(e).lower():
            logging.warning(f"Edit media error: {e}")


def _preview_replace_lock(session: dict) -> asyncio.Lock:
    """Один lock на сессию, чтобы два bump-а не заменяли превью параллельно."""
    lock = session.get("_preview_replace_lock")
    if lock is None:
        lock = asyncio.Lock()
        session["_preview_replace_lock"] = lock
    return lock


async def _ensure_session(chat_id: str) -> Optional[dict]:
    session = game_sessions.get(chat_id)
    if session:
        return session
    try:
        # Если сессия в памяти пропала, пробуем создать минимально рабочую
        blank = base64.b64decode(BLANK_PNG_B64)
        new_msg = await bot.send_photo(
            int(chat_id),
            BufferedInputFile(blank, "b.png"),
            caption="🔄 Сессия восстановлена",
        )
        session = {
            "word": "???",
            "drawer_id": 0,
            "drawer_name": "Художник",
            "preview_message_id": new_msg.message_id,
            "last_preview_time": 0,
            "last_preview_bytes": blank,
            "bump_task": None,
        }
        game_sessions[chat_id] = session
        return session
    except Exception as e:
        logging.error(f"[ensure_session] failed: {e}", exc_info=True)
        return None


async def _stop_session(chat_id: str, reason: str = ""):
    cid = str(chat_id)
    sess = game_sessions.get(cid)
    if not sess:
        return

    # Отмена bump задачи
    task = sess.get("bump_task")
    if task and isinstance(task, asyncio.Task) and not task.done():
        task.cancel()
        try:
            await task
        except Exception:
            pass

    # Удаляем старое превью
    if sess.get("preview_message_id"):
        await _safe_delete_message(int(cid), int(sess["preview_message_id"]))

    game_sessions.pop(cid, None)
    logging.info(f"[crocodile] session stopped chat={cid} reason={reason}")


async def _bump_preview_once(chat_id: str, session: dict) -> bool:
    """Поднять одно превью без риска оставить рядом старую копию."""
    cid = str(chat_id)
    async with _preview_replace_lock(session):
        if game_sessions.get(cid) is not session:
            return False

        img = session.get("last_preview_bytes")
        if not img:
            return False

        old_mid = session.get("preview_message_id")
        if old_mid:
            deleted = await _safe_delete_message(int(cid), int(old_mid))
            if not deleted:
                logging.warning(
                    "[crocodile] preview bump skipped to avoid duplicate "
                    "chat=%s message=%s",
                    cid,
                    old_mid,
                )
                return False

        # Пока ждали Telegram, раунд мог завершиться или смениться.
        if game_sessions.get(cid) is not session:
            return False

        msg = await bot.send_photo(
            int(cid),
            BufferedInputFile(img, "preview.jpg"),
            caption=drawer_preview_caption(session),
            parse_mode="Markdown",
        )
        session["preview_message_id"] = msg.message_id
        session["last_preview_time"] = time.time()
        return True


async def _bump_loop(chat_id: str):
    if not BUMP_INTERVAL or BUMP_INTERVAL <= 0:
        return
    cid = str(chat_id)
    try:
        while True:
            await asyncio.sleep(BUMP_INTERVAL)
            sess = game_sessions.get(cid)
            if not sess:
                return
            try:
                await _bump_preview_once(cid, sess)
            except asyncio.CancelledError:
                raise
            except Exception:
                # Одиночный сбой Telegram не должен навсегда убивать bump-задачу.
                logging.exception("[bump_loop] preview bump failed chat=%s", cid)
    except asyncio.CancelledError:
        return
    except Exception as e:
        logging.error(f"[bump_loop] {e}", exc_info=True)


async def _process_snapshot(room: str, image_data: str, source: str) -> str:
    if not room or not image_data:
        return "Bad Request"
    chat_id = get_chat_id_from_room(room)
    session = await _ensure_session(chat_id)
    if not session:
        return "No session"

    now = time.time()
    last_time = session.get("last_preview_time", 0)
    if last_time != 0 and (now - last_time < PREVIEW_UPDATE_INTERVAL):
        return "Skipped (Throttled)"

    msg_id = session.get("preview_message_id")
    if not msg_id:
        return "No preview_message_id"

    try:
        if "," in image_data:
            header, encoded = image_data.split(",", 1)
        else:
            encoded = image_data
        image_bytes = base64.b64decode(encoded)
    except Exception:
        return "Bad image"

    session["last_preview_bytes"] = image_bytes
    try:
        await _safe_edit_media(
            chat_id=int(chat_id),
            message_id=int(msg_id),
            image_bytes=image_bytes,
            caption=drawer_preview_caption(session),
        )
        session["last_preview_time"] = now
        return "OK"
    except Exception as e:
        logging.error(f"Snapshot update error: {e}")
        return "Error"


# ================== КЛАВИАТУРЫ ==================
def _default_game_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    room_param = str(chat_id).replace("-", "m") if chat_id < 0 else str(chat_id)
    v = int(time.time())
    app_link = f"https://t.me/{BOT_USERNAME}/{WEB_APP_SHORT_NAME}?startapp={room_param}&v={v}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🎨 Открыть холст", url=app_link)],
            [
                InlineKeyboardButton(text="👁 Слово", callback_data=f"cr_w_{chat_id}"),
                InlineKeyboardButton(text="🔄 Другое", callback_data=f"cr_n_{chat_id}"),
                InlineKeyboardButton(text="🛑 Стоп", callback_data=f"cr_stop_{chat_id}"),
            ],
        ]
    )


_game_keyboard_renderer = _default_game_keyboard


def get_default_game_keyboard_renderer():
    """Return the immutable base in-game keyboard renderer."""
    return _default_game_keyboard


def get_game_keyboard_renderer():
    """Return the currently configured in-game keyboard renderer."""
    return _game_keyboard_renderer


def configure_game_keyboard_renderer(renderer) -> None:
    """Install the composed in-game keyboard renderer."""
    global _game_keyboard_renderer
    _game_keyboard_renderer = renderer


def get_game_keyboard(chat_id: int) -> InlineKeyboardMarkup:
    return _game_keyboard_renderer(chat_id)


def _default_end_game_keyboard(likes: int = 0) -> InlineKeyboardMarkup:
    """Клавиатура, которая показывается под финальным рисунком."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"❤️ {likes}", callback_data="btn_like"),
                InlineKeyboardButton(text="🎨 Хочу рисовать", callback_data="btn_want_draw"),
            ]
        ]
    )


_end_game_keyboard_renderer = _default_end_game_keyboard


def get_default_end_game_keyboard_renderer():
    """Return the immutable base end-game keyboard renderer."""
    return _default_end_game_keyboard


def get_end_game_keyboard_renderer():
    """Return the currently configured end-game keyboard renderer."""
    return _end_game_keyboard_renderer


def configure_end_game_keyboard_renderer(renderer) -> None:
    """Install the composed end-game keyboard renderer."""
    global _end_game_keyboard_renderer
    _end_game_keyboard_renderer = renderer


def get_end_game_keyboard(likes: int = 0) -> InlineKeyboardMarkup:
    return _end_game_keyboard_renderer(likes)


# ================== SOCKET SECURITY ==================
async def _default_authorize_socket_room(sid, data, *, bind_room: bool = False):
    socket_session = await sio.get_session(sid)
    try:
        user_id = int(socket_session["telegram_user_id"])
    except (KeyError, TypeError, ValueError) as exc:
        raise WebAppAuthError("socket has no verified Telegram user") from exc

    requested_room = data.get("room") if isinstance(data, dict) else None
    if bind_room:
        canonical_room, chat_id = authorize_crocodile_drawer(
            requested_room,
            user_id,
            game_sessions,
        )
        start_param = socket_session.get("start_param")
        if start_param:
            signed_room, _signed_chat_id = normalize_crocodile_room(start_param)
            if signed_room != canonical_room:
                raise WebAppAuthError("room does not match signed start_param")
        socket_session["room"] = canonical_room
        socket_session["chat_id"] = chat_id
        await sio.save_session(sid, socket_session)
        return canonical_room, chat_id, game_sessions[chat_id]

    bound_room = socket_session.get("room")
    if not bound_room:
        raise WebAppAuthError("socket has not joined an authorized room")

    if requested_room:
        requested_canonical, _requested_chat_id = normalize_crocodile_room(requested_room)
        if requested_canonical != bound_room:
            raise WebAppAuthError("socket attempted to switch rooms")

    canonical_room, chat_id = authorize_crocodile_drawer(
        bound_room,
        user_id,
        game_sessions,
    )
    return canonical_room, chat_id, game_sessions[chat_id]


_socket_room_authorizer = _default_authorize_socket_room


def get_default_socket_room_authorizer():
    """Return the immutable base socket-room authorizer."""
    return _default_authorize_socket_room


def get_socket_room_authorizer():
    """Return the currently configured socket-room authorizer."""
    return _socket_room_authorizer


def configure_socket_room_authorizer(authorizer) -> None:
    """Install the composed socket-room authorizer used by socket handlers."""
    global _socket_room_authorizer
    _socket_room_authorizer = authorizer


async def _authorize_socket_room(sid, data, *, bind_room: bool = False):
    return await _socket_room_authorizer(sid, data, bind_room=bind_room)


# ================== SOCKET EVENTS ==================
@sio.event
async def connect(sid, environ, auth=None):
    try:
        init_data = auth.get("initData", "") if isinstance(auth, dict) else ""
        identity = validate_telegram_init_data(init_data, API_TOKEN)
        await sio.save_session(
            sid,
            {
                "telegram_user_id": identity.user_id,
                "start_param": identity.start_param,
            },
        )
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected unauthenticated Mini App connection: %s", exc)
        return False

    logging.info("[socket] authenticated Telegram user=%s", identity.user_id)
    return True


@sio.event
async def disconnect(sid):
    logging.info("[socket] Client disconnected")


@sio.event
async def join_room(sid, data):
    try:
        room, _chat_id, _session = await _authorize_socket_room(
            sid,
            data,
            bind_room=True,
        )
        await sio.enter_room(sid, room)
        logging.info("[socket] verified drawer joined room=%s", room)
        return {"ok": True}
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected room join: %s", exc)
        return {"ok": False, "error": "unauthorized"}


@sio.event
async def draw_step(sid, data):
    try:
        room, _chat_id, _session = await _authorize_socket_room(sid, data)
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected draw_step: %s", exc)
        return

    safe_data = {
        key: data.get(key)
        for key in ("px", "py", "x", "y", "color", "width")
        if key in data
    }
    await sio.emit("draw_data", safe_data, room=room, skip_sid=sid)


@sio.event
async def snapshot(sid, data, callback=None):
    try:
        room, _chat_id, _session = await _authorize_socket_room(sid, data)
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected snapshot: %s", exc)
        result = "Unauthorized"
    else:
        image_data = data.get("image") or ""
        result = await _process_snapshot(room, image_data, source="socket")
        logging.info("[snapshot] room=%s result=%s", room, result)

    if callback:
        await callback(result)
    return result


@sio.event
async def skip_turn(sid, data):
    try:
        room, _chat_id, session = await _authorize_socket_room(sid, data)
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected skip_turn: %s", exc)
        return

    new_w = _pick_word()
    session["word"] = new_w
    await sio.emit("new_word_data", {"word": new_w}, room=room)


@sio.event
async def final_frame(sid, data):
    """Завершение игры кнопкой 🏁 в webapp"""
    try:
        _room, chat_id, session = await _authorize_socket_room(sid, data)
    except WebAppAuthError as exc:
        logging.warning("[socket] rejected final_frame: %s", exc)
        return

    try:
        _, encoded = data["image"].split(",", 1)
        image_bytes = base64.b64decode(encoded)
        drawer_name = session.get('drawer_name', 'Художник')
        word = session['word']

        # Останавливаем сессию перед отправкой финала
        await _stop_session(chat_id, reason="final_frame")

        # Сессия уже остановлена: итог нельзя потерять из-за разметки в имени.
        await send_markdown_or_plain(
            partial(
                bot.send_photo,
                chat_id=int(chat_id),
                photo=BufferedInputFile(image_bytes, filename="result.jpg"),
            ),
            f"🏁 **{escape_markdown(drawer_name)}** завершил рисование!\n"
            f"Слово было: **{escape_markdown(word)}**",
            text_field="caption",
            reply_markup=get_end_game_keyboard(0),
        )
        await bot.send_message(
            int(chat_id),
            format_leaderboard(chat_id, "🏆 Самые умные педорасы"),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
    except Exception as e:
        logging.error(f"[final_frame] {e}", exc_info=True)


# ================== HTTP ==================
async def serve_index(request: web.Request):
    view = str(request.query.get("view", "")).strip().lower()
    start = request.query.get("tgWebAppStartParam", "")
    if view == "gavno" or start == "gavno" or start.startswith("gavno_"):
        return await serve_gavno(request)
    if view == "model3d" or start.startswith("model3d_"):
        return await serve_model3d(request)
    if view == "sasulka" or start == "drop" or start.startswith("drop_"):
        return await serve_sasulka(request)
    if view == "guru" or start.startswith("guru_"):
        return await serve_guru(request)
    if view == "tokens":
        return await serve_token_dashboard(request)
    if view == "tokens-api":
        return await token_dashboard_api(request)
    if view == "social":
        return await serve_social_app(request)
    if view == "social-api":
        return await social_api(request, bot)

    resp = web.FileResponse(PROJECT_ROOT / "index.html")
    resp.headers["Cache-Control"] = "no-store"
    return resp

app.on_cleanup.append(stop_gavno)
app.router.add_get("/game/gavno/{asset:.+}", serve_gavno)
app.router.add_get("/game", serve_index)
app.router.add_get("/game/", serve_index)


async def serve_game_action(request: web.Request):
    view = request.query.get("view")
    if view == "model3d":
        return await model3d_api(request, bot)
    if view == "guru":
        return await guru_api(request, bot)
    if view == "gavno":
        return await gavno_api(request)
    if view == "sasulka":
        return await sasulka_api(request)
    raise web.HTTPNotFound()


app.router.add_post("/game", serve_game_action)
app.router.add_post("/game/", serve_game_action)


async def start_socket_server():
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, SOCKET_SERVER_HOST, SOCKET_SERVER_PORT)
    await site.start()
    logging.info(f"[crocodile] Socket.io server running on {SOCKET_SERVER_HOST}:{SOCKET_SERVER_PORT}")


# ================== BOT LOGIC ==================
async def _default_start_new_game(chat_id: int, user_id: int, user_full_name: str):
    """Запуск новой игры"""
    if not _scores:
        _scores_load()
    # Если была старая сессия - убиваем
    if str(chat_id) in game_sessions:
        await _stop_session(str(chat_id), reason="restart")

    word = _pick_word()
    await send_markdown_or_plain(
        partial(bot.send_message, chat_id),
        f"🎮 **КРАКАДИЛ**\nХуйдожник: {escape_markdown(user_full_name)}",
        reply_markup=get_game_keyboard(chat_id),
    )

    blank = base64.b64decode(BLANK_PNG_B64)
    prev = await bot.send_photo(
        chat_id,
        BufferedInputFile(blank, "b.png"),
        caption="⏳ *Ждем первый мазок...*",
        parse_mode="Markdown",
    )

    cid = str(chat_id)
    game_sessions[cid] = {
        "word": word,
        "drawer_id": user_id,
        "drawer_name": user_full_name,
        "preview_message_id": prev.message_id,
        "last_preview_time": 0,
        "last_preview_bytes": blank,
        "bump_task": None,
    }
    if BUMP_INTERVAL and BUMP_INTERVAL > 0:
        game_sessions[cid]["bump_task"] = _start_background_task(
            _bump_loop(cid),
            name=f"crocodile-bump:{cid}",
        )


_start_new_game_handler = _default_start_new_game


def get_default_start_new_game_handler():
    """Return the immutable base new-game handler."""
    return _default_start_new_game


def get_start_new_game_handler():
    """Return the currently configured new-game handler."""
    return _start_new_game_handler


def configure_start_new_game_handler(handler) -> None:
    """Install the composed new-game handler."""
    global _start_new_game_handler
    _start_new_game_handler = handler


async def start_new_game(chat_id: int, user_id: int, user_full_name: str):
    return await _start_new_game_handler(chat_id, user_id, user_full_name)


async def handle_start_game(message: types.Message):
    await start_new_game(message.chat.id, message.from_user.id, message.from_user.full_name)


async def handle_text_stop(message: types.Message):
    cid = str(message.chat.id)
    if cid not in game_sessions:
        await message.reply("Игра не запущена.")
        return
    await _stop_session(cid, reason="text stop")
    await message.reply("🛑 Игра остановлена.")
    await message.answer(
        format_leaderboard(cid, "🏆 Рейтинг (текущий)"),
        parse_mode="HTML",
        disable_web_page_preview=True,
    )


async def _default_handle_callback(cb: types.CallbackQuery):
    """Обработчик всех callback-кнопок в игре Крокодил"""
    data = cb.data
    
    # === ЛОГИКА ЛАЙКОВ (работает БЕЗ активной сессии) ===
    if data == "btn_like":
        try:
            current_kb = cb.message.reply_markup
            if not current_kb or not current_kb.inline_keyboard:
                return await cb.answer("Ошибка кнопки")
            
            btn = current_kb.inline_keyboard[0][0]
            text = btn.text
            match = re.search(r'\d+', text)
            count = int(match.group(0)) if match else 0
            new_count = count + 1
            
            user_name = cb.from_user.full_name
            await send_markdown_or_plain(
                partial(bot.send_message, cb.message.chat.id),
                f"❤️ **{escape_markdown(user_name)}** поставил лайк хуйдожнику!",
            )
            
            await cb.message.edit_reply_markup(reply_markup=get_end_game_keyboard(new_count))
            return await cb.answer("Лайк поставлен!")
        except Exception as e:
            logging.error(f"Like error: {e}", exc_info=True)
            return await cb.answer("Не удалось лайкнуть :(")

    # === ЛОГИКА "ХОЧУ РИСОВАТЬ" (работает БЕЗ активной сессии) ===
    if data == "btn_want_draw":
        try:
            await cb.answer("Готовим холст...")
            await start_new_game(cb.message.chat.id, cb.from_user.id, cb.from_user.full_name)
            return
        except Exception as e:
            logging.error(f"Want draw error: {e}", exc_info=True)
            return await cb.answer("Не удалось запустить игру :(")

    # === ИГРОВАЯ ЛОГИКА (требует активную сессию) ===
    if data.startswith("cr_"):
        chat_id = data.split("_")[-1]
        session = game_sessions.get(chat_id)
        
        if not session:
            return await cb.answer("Игра уже закончилась")

        is_drawer = bool(cb.from_user and cb.from_user.id == session.get("drawer_id"))
        
        if data.startswith("cr_w_"):
            if not is_drawer:
                return await cb.answer("Это может смотреть только загадывающий 👀", show_alert=True)
            return await cb.answer(f"Слово: {session['word'].upper()}", show_alert=True)

        elif data.startswith("cr_n_"):
            if not is_drawer:
                return await cb.answer("Менять слово может только загадывающий 🔒", show_alert=True)
            new_w = _pick_word()
            session["word"] = new_w
            room = f"m{chat_id.replace('-', '')}" if chat_id.startswith("-") else chat_id
            await sio.emit("new_word_data", {"word": new_w}, room=room)
            return await cb.answer(f"Новое: {new_w.upper()}", show_alert=True)

        elif data.startswith("cr_stop_"):
            await _stop_session(chat_id, reason="manual stop")
            await cb.message.answer("🛑 Игра остановлена.")
            await cb.message.answer(
                format_leaderboard(chat_id, "🏆 Рейтинг (текущий)"),
                parse_mode="HTML",
                disable_web_page_preview=True,
            )
            return await cb.answer("Остановлено")


_callback_handler = _default_handle_callback


def get_default_callback_handler():
    """Return the immutable base callback handler."""
    return _default_handle_callback


def get_callback_handler():
    """Return the currently configured Crocodile callback handler."""
    return _callback_handler


def configure_callback_handler(handler) -> None:
    """Install the composed Crocodile callback handler."""
    global _callback_handler
    _callback_handler = handler


async def handle_callback(cb: types.CallbackQuery):
    return await _callback_handler(cb)


async def _default_check_answer(msg: types.Message) -> bool:
    cid = str(msg.chat.id)
    sess = game_sessions.get(cid)
    if not sess or not msg.text:
        return False

    guess = _normalize_guess(msg.text)
    word = _normalize_guess(sess["word"])
    contains_answer = _contains_answer(msg.text, sess["word"])

    if msg.from_user and msg.from_user.id == sess["drawer_id"] and contains_answer:
        return True

    if contains_answer:
        await _safe_react_to_guess(msg, CORRECT_GUESS_REACTION)
        if msg.from_user:
            add_point(cid, msg.from_user.id, msg.from_user.full_name)
        final_img = sess.get("last_preview_bytes")
        await _stop_session(cid, reason="guessed")
        caption_text = (
            f"🎉 **{escape_markdown(msg.from_user.full_name)}** пабедил!\n"
            f"Слово: **{escape_markdown(sess['word'])}**"
        )

        # Сессия уже остановлена: итог нельзя потерять из-за разметки в имени.
        if final_img:
            await send_markdown_or_plain(
                partial(msg.answer_photo, BufferedInputFile(final_img, "final.jpg")),
                caption_text,
                text_field="caption",
                reply_markup=get_end_game_keyboard(0),
            )
        else:
            await send_markdown_or_plain(
                msg.answer,
                caption_text,
                reply_markup=get_end_game_keyboard(0),
            )

        await bot.send_message(
            int(cid),
            format_leaderboard(cid, "🏆 Самые умные педорасы"),
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        return True

    if not (msg.from_user and msg.from_user.id == sess["drawer_id"]) and _is_close_guess(guess, word):
        await _safe_react_to_guess(msg, CLOSE_GUESS_REACTION)

    return False


_check_answer_handler = _default_check_answer


def get_default_check_answer_handler():
    """Return the immutable base answer checker."""
    return _default_check_answer


def get_check_answer_handler():
    """Return the currently configured Crocodile answer checker."""
    return _check_answer_handler


def configure_check_answer_handler(handler) -> None:
    """Install the composed Crocodile answer checker."""
    global _check_answer_handler
    _check_answer_handler = handler


async def check_answer(msg: types.Message) -> bool:
    return await _check_answer_handler(msg)
