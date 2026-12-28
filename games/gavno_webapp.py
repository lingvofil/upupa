"""Serve the shared pit and pass authenticated moves to its private Node worker."""

import asyncio
import json
import logging
import os
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

from core.paths import DATA_DIR, PROJECT_ROOT
from games.webapp_auth import WebAppAuthError, validate_telegram_init_data

ROOT = PROJECT_ROOT / "assets" / "gavno"
DB = DATA_DIR / "gavno.db"
NODE = "/opt/upupa-node/node" if Path("/opt/upupa-node/node").is_file() else "node"
FILES = {"index.html", "app.mjs", "catalog.mjs", "heap.mjs", "style.css",
         "three.core.min.js", "three.module.min.js", "assets/insect-dung-cutaway.webp"}
_worker = None
_lock = asyncio.Lock()


async def serve_gavno(request):
    asset = request.match_info.get("asset", "index.html")
    if asset not in FILES:
        raise web.HTTPNotFound()
    headers = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
    if asset.endswith((".mjs", ".js")):
        headers["Content-Type"] = "text/javascript"
    return web.FileResponse(ROOT / "public" / asset, headers=headers)


async def stop_gavno(app):
    global _worker
    process, _worker = _worker, None
    if process and process.returncode is None:
        process.kill()
        await process.wait()


async def _exchange(payload):
    global _worker
    from core.settings import GURU_APP_LINK

    if _worker is None or _worker.returncode is not None:
        _worker = await asyncio.create_subprocess_exec(
            NODE, str(ROOT / "worker.mjs"), str(DB), GURU_APP_LINK,
            env={k: os.environ[k] for k in ("PATH", "SystemRoot") if k in os.environ},
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            limit=4 * 1024 * 1024,
        )
    _worker.stdin.write(payload)
    await _worker.stdin.drain()
    return json.loads(await _worker.stdout.readline())


async def gavno_api(request):
    from core.settings import API_TOKEN, BLOCKED_USERS

    def reply(status, body):
        return web.json_response(body, status=status, headers={"Cache-Control": "no-store"})

    init = request.headers.get("X-Telegram-Init-Data", "")
    try:
        user = validate_telegram_init_data(init, API_TOKEN)
    except (WebAppAuthError, TypeError):
        return reply(401, {"error": "Открой игру заново через Telegram."})
    if user.user_id in BLOCKED_USERS or user.user_id <= 0:
        return reply(403, {"error": "Доступ закрыт."})
    fields = dict(parse_qsl(init, keep_blank_values=True))
    group = fields.get("chat_instance") if fields.get("chat_type") in ("group", "supergroup") else None
    start = user.start_param or ""
    player = {"id": f"tg-{user.user_id}", "name": str(json.loads(fields["user"]).get("first_name") or "Гавновед")[:32],
              "group": group, "invitation": start[6:] if start.startswith("gavno_") else None}
    raw = bytearray()
    async for chunk in request.content.iter_chunked(4096):
        raw.extend(chunk)
        if len(raw) > 4096:
            return reply(413, {"error": "Слишком большой запрос."})
    try:
        command = json.loads(raw)
        if not isinstance(command, dict) or not isinstance(command.get("type"), str):
            raise ValueError
        payload = (json.dumps({"player": player, "command": command}, allow_nan=False) + "\n").encode()
    except (ValueError, RecursionError):
        return reply(400, {"error": "Не удалось прочитать действие."})

    # Keep one request in flight. Discard the stream on cancellation so a late
    # response can never be delivered to another player.
    async with _lock:
        try:
            status, body = await asyncio.wait_for(_exchange(payload), timeout=8)
        except asyncio.CancelledError:
            await stop_gavno(request.app)
            raise
        except (OSError, ValueError, asyncio.TimeoutError):
            logging.exception("Gavno worker unavailable")
            await stop_gavno(request.app)
            return reply(503, {"error": "Яма временно недоступна."})
    return reply(status, body)
