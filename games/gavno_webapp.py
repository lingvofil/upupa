"""Serve the shared pit and pass authenticated moves to its private Node worker."""

import asyncio
import json
import logging
from pathlib import Path
from urllib.parse import parse_qsl

from aiohttp import web

from infrastructure.subprocess_runner import LineWorker
from core.paths import DATA_DIR, PROJECT_ROOT
from games.webapp_auth import WebAppAuthError, validate_telegram_init_data

ROOT = PROJECT_ROOT / "assets" / "gavno"
DB = DATA_DIR / "gavno.db"
NODE = "/opt/upupa-node/node" if Path("/opt/upupa-node/node").is_file() else "node"
FILES = {"index.html", "app.mjs", "catalog.mjs", "heap.mjs", "style.css",
         "three.core.min.js", "three.module.min.js", "assets/insect-dung-cutaway.webp"}
_worker = LineWorker(timeout=8, limit=4 * 1024 * 1024)


async def serve_gavno(request):
    asset = request.match_info.get("asset", "index.html")
    if asset not in FILES:
        raise web.HTTPNotFound()
    headers = {"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"}
    if asset.endswith((".mjs", ".js")):
        headers["Content-Type"] = "text/javascript"
    return web.FileResponse(ROOT / "public" / asset, headers=headers)


async def stop_gavno(app):
    await _worker.close()


async def gavno_api(request):
    from core.settings import API_TOKEN, BLOCKED_USERS, GURU_APP_LINK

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
        payload = json.dumps({"player": player, "command": command}, allow_nan=False).encode()
    except (ValueError, RecursionError):
        return reply(400, {"error": "Не удалось прочитать действие."})

    try:
        args = [NODE, str(ROOT / "worker.mjs"), str(DB), GURU_APP_LINK]
        status, body = json.loads(await _worker.request(args, payload))
    except (OSError, ValueError, asyncio.TimeoutError):
        logging.exception("Gavno worker unavailable")
        return reply(503, {"error": "Яма временно недоступна."})
    return reply(status, body)
