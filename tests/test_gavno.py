import asyncio
import hashlib
import hmac
import json
import subprocess
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from tests import test_smoke_imports


def signed(player, start="gavno", group="15738642", age=0):
    fields = {"user": json.dumps({"id": player, "first_name": f"Игрок {player}"}),
              "start_param": start, "auth_date": str(int(time.time()) - age),
              "chat_type": "supergroup", "chat_instance": group}
    token = test_smoke_imports.FAKE_ENV["API_TOKEN"]
    key = hmac.digest(b"WebAppData", token.encode(), hashlib.sha256)
    check = "\n".join(f"{name}={fields[name]}" for name in sorted(fields))
    fields["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(fields)


def test_gavno_command():
    from core.settings import GURU_APP_LINK
    from handlers.basic import open_gavno, router
    message = SimpleNamespace(text=" ГаВнО ", from_user=SimpleNamespace(id=42), reply=AsyncMock())
    handler = next(item for item in router.message.handlers if item.callback is open_gavno)
    assert asyncio.run(handler.check(message))[0]
    asyncio.run(open_gavno(message))
    button = message.reply.call_args.kwargs["reply_markup"].inline_keyboard[0][0]
    assert button.url == GURU_APP_LINK + "?startapp=gavno"


def test_gavno(tmp_path, monkeypatch):
    from core import settings
    from games import crocodile, gavno_webapp

    monkeypatch.setattr(settings, "API_TOKEN", test_smoke_imports.FAKE_ENV["API_TOKEN"])
    monkeypatch.setattr(settings, "BLOCKED_USERS", {99})
    monkeypatch.setattr(gavno_webapp, "DB", tmp_path / "test.db")
    app = web.Application()
    app.router.add_get("/game", crocodile.serve_index)
    app.router.add_post("/game", crocodile.serve_game_action)
    app.on_cleanup.append(gavno_webapp.stop_gavno)

    async def scenario():
        async with TestClient(TestServer(app)) as client:
            response = await client.get("/game?tgWebAppStartParam=gavno")
            assert "<title>гавно</title>" in await response.text()

            async def play(init, status=200, **command):
                response = await client.post("/game?view=gavno", json=command or {"type": "launch"},
                                             headers={"X-Telegram-Init-Data": init})
                assert response.status == status
                return (await response.json()).get("view")

            await play("", 401)
            await play(signed(99), 403)
            await play(signed(4, age=90000), 401)
            await play(signed(1).replace("15738642", "15738643"), 401)
            a = await play(signed(1))
            b = await play(signed(2))
            assert a["key"] == b["key"] and len(b["members"]) == 2
            assert a["telegramLink"] == settings.GURU_APP_LINK + "?startapp=gavno_" + a["invite"]
            other = await play(signed(3, group="42"))
            assert other["key"] != a["key"]
            invited = await play(signed(3, "gavno_" + a["invite"], group="42"))
            assert len(invited["members"]) == 3
            await play(signed(1), type="feed", layer=0, scrap="cow", secret=True)
            await gavno_webapp.stop_gavno(app)
            assert (await play(signed(2)))["pending"] == 1

    asyncio.run(scenario())


def test_gavno_engine():
    from games.gavno_webapp import NODE, ROOT
    subprocess.run([NODE, "--test", *sorted((ROOT / "test").glob("*.test.mjs"))],
                   cwd=ROOT, check=True, timeout=60)
