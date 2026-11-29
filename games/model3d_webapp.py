"""Temporary, chat-authorized FBX storage and Mini App on the existing /game."""
from __future__ import annotations

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import json
import logging
from pathlib import Path
import re
import secrets
import shutil
import threading
import time

from aiohttp import web
from aiogram.exceptions import TelegramAPIError

from core.paths import PROJECT_ROOT
from games.webapp_auth import WebAppAuthError, validate_telegram_init_data

logger = logging.getLogger(__name__)
ASSETS = PROJECT_ROOT / "assets" / "model3d_app"
TTL_SECONDS = 7 * 86400
MAX_BYTES = 45 * 1024 * 1024
MAX_STORAGE_BYTES = 512 * 1024 * 1024
MAX_MODELS = 128
MODEL_ID = re.compile(r"[a-f0-9]{32}")
START_PREFIX = "model3d_"
STATIC = {"index.html": "text/html", "viewer.js": "text/javascript", "viewer.css": "text/css"}
HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}


@dataclass(frozen=True)
class StoredModel:
    token: str
    chat_id: int
    owner_id: int
    created: float
    size: int
    path: Path


class ModelStore:
    """Atomic directory publication, bounded disk usage; no user path input."""
    def __init__(self, root: Path, *, ttl=TTL_SECONDS, max_bytes=MAX_STORAGE_BYTES):
        self.root = root
        self.ttl = ttl
        self.max_bytes = max_bytes
        self.lock = threading.RLock()

    def _read(self, token: str, now: float) -> StoredModel | None:
        if not MODEL_ID.fullmatch(token):
            return None
        folder = self.root / token
        if folder.is_symlink() or not folder.is_dir():
            return None
        try:
            meta = folder / "meta.json"
            path = folder / "model.fbx"
            if meta.is_symlink() or path.is_symlink():
                return None
            if meta.stat().st_size > 2048:
                return None
            row = json.loads(meta.read_text(encoding="utf-8"))
            created = float(row["created"])
            size = path.stat().st_size
            if not (0 <= now - created < self.ttl and 0 < size <= MAX_BYTES):
                return None
            return StoredModel(token, int(row["chat_id"]), int(row["owner_id"]), created, size, path)
        except (OSError, ValueError, TypeError, KeyError):
            return None

    def get(self, token: str, *, now=None) -> StoredModel | None:
        with self.lock:
            return self._read(token, time.time() if now is None else now)

    def cleanup(self, *, now=None) -> tuple[int, int]:
        with self.lock:
            now = time.time() if now is None else now
            size = count = 0
            if not self.root.is_dir():
                return size, count
            for child in self.root.iterdir():
                if child.is_symlink() or not child.is_dir():
                    continue
                if MODEL_ID.fullmatch(child.name):
                    item = self._read(child.name, now)
                    if item:
                        size += item.size
                        count += 1
                    else:
                        shutil.rmtree(child)
                elif re.fullmatch(r"\.tmp-[a-f0-9]{32}", child.name):
                    if now - child.stat().st_mtime > 3600:
                        shutil.rmtree(child)
            return size, count

    def save(self, data: bytes, chat_id: int, owner_id: int, *, now=None) -> str:
        if not 0 < len(data) <= MAX_BYTES:
            raise ValueError("Invalid model size")
        with self.lock:
            now = time.time() if now is None else now
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            size, count = self.cleanup(now=now)
            if size + len(data) > self.max_bytes or count >= MAX_MODELS:
                raise ValueError("Viewer storage full")
            token = secrets.token_hex(16)
            temp = self.root / (".tmp-" + token)
            temp.mkdir(mode=0o700)
            try:
                (temp / "model.fbx").write_bytes(data)
                (temp / "meta.json").write_text(json.dumps({
                    "chat_id": int(chat_id), "owner_id": int(owner_id), "created": now,
                }), encoding="utf-8")
                temp.rename(self.root / token)
            finally:
                if temp.exists():
                    shutil.rmtree(temp)
            return token


STORE = ModelStore(PROJECT_ROOT / ".model3d-viewer")


def viewer_link(token: str) -> str:
    from core.settings import GURU_APP_LINK
    if not MODEL_ID.fullmatch(token):
        raise ValueError("Invalid model token")
    return GURU_APP_LINK + "?startapp=" + START_PREFIX + token


async def serve_model3d(request):
    asset = request.query.get("asset", "index.html")
    if asset not in STATIC:
        raise web.HTTPNotFound()
    return web.FileResponse(ASSETS / asset, headers={
        **HEADERS, "Content-Type": STATIC[asset],
        "Content-Security-Policy": (
            "default-src 'none'; script-src 'self' https://telegram.org https://cdn.jsdelivr.net 'unsafe-inline'; "
            "style-src 'self'; connect-src 'self' https://cdn.jsdelivr.net; "
            "img-src 'self' data: blob:; worker-src blob:; object-src 'none'; base-uri 'none'; form-action 'none'"
        ),
    })


async def model3d_api(request, bot):
    from core.settings import API_TOKEN, BLOCKED_USERS
    try:
        identity = validate_telegram_init_data(request.headers.get("X-Telegram-Init-Data", ""), API_TOKEN)
    except WebAppAuthError:
        raise web.HTTPUnauthorized(text="Открой модель через Telegram.")
    if identity.user_id in BLOCKED_USERS:
        raise web.HTTPForbidden()
    start = identity.start_param or ""
    if not start.startswith(START_PREFIX):
        raise web.HTTPBadRequest(text="Нет ссылки на модель.")
    token = start[len(START_PREFIX):]
    record = await asyncio.to_thread(STORE.get, token)
    if not record:
        raise web.HTTPNotFound(text="Модель не найдена или срок хранения истёк.")
    if identity.user_id != record.owner_id:
        if record.chat_id >= 0:
            raise web.HTTPForbidden()
        try:
            member = await bot.get_chat_member(chat_id=record.chat_id, user_id=identity.user_id)
        except TelegramAPIError:
            raise web.HTTPForbidden(text="Не удалось подтвердить участие в чате.")
        if not (member.status in {"creator", "administrator", "member"}
                or (member.status == "restricted" and member.is_member)):
            raise web.HTTPForbidden(text="Модель доступна участникам исходного чата.")
    return web.FileResponse(record.path, headers={
        **HEADERS, "Content-Type": "application/octet-stream",
        "Content-Disposition": 'attachment; filename="upupa-model.fbx"',
    })


async def cleanup_context(app):
    async def loop():
        while True:
            try:
                await asyncio.to_thread(STORE.cleanup)
            except Exception:
                logger.warning("[model3d] viewer cleanup failed", exc_info=True)
            await asyncio.sleep(3600)

    task = asyncio.create_task(loop(), name="model3d-viewer-cleanup")
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
