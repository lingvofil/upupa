import asyncio
import hashlib
import hmac
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import urlencode

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from tests import test_smoke_imports  # noqa: F401
from games import model3d_webapp as viewer


def signed(settings, user_id, start):
    fields = {
        "auth_date": str(int(time.time())),
        "user": json.dumps({"id": user_id, "first_name": "Test"}),
        "start_param": start,
    }
    key = hmac.digest(b"WebAppData", settings.API_TOKEN.encode(), hashlib.sha256)
    check = "\n".join(f"{name}={fields[name]}" for name in sorted(fields))
    fields["hash"] = hmac.new(key, check.encode(), hashlib.sha256).hexdigest()
    return {"X-Telegram-Init-Data": urlencode(fields)}


def test_store_expiration_and_capacity(tmp_path):
    store = viewer.ModelStore(tmp_path, ttl=10, max_bytes=8)
    token = store.save(b"12345", -123, 42, now=100)
    assert store.get(token, now=105).path.read_bytes() == b"12345"
    assert store.get("../private", now=105) is None
    with pytest.raises(ValueError, match="full"):
        store.save(b"6789", -123, 42, now=105)
    assert store.get(token, now=110) is None
    assert store.cleanup(now=110) == (0, 0)
    assert not (tmp_path / token).exists()


def test_authenticated_viewer_and_membership(tmp_path, monkeypatch):
    from core import settings
    from games import crocodile
    store = viewer.ModelStore(tmp_path)
    monkeypatch.setattr(viewer, "STORE", store)
    monkeypatch.setattr(settings, "API_TOKEN", test_smoke_imports.FAKE_ENV["API_TOKEN"])
    monkeypatch.setattr(settings, "BLOCKED_USERS", [99])
    token = store.save(b"test-fbx", -123, 42)
    private = store.save(b"private", 42, 42)
    member = AsyncMock(return_value=SimpleNamespace(status="member"))
    monkeypatch.setattr(crocodile, "bot", SimpleNamespace(get_chat_member=member))
    async def scenario():
        # The production application is a singleton with Socket.IO and an
        # event-loop binding. Do not start it in a second asyncio.run() test:
        # reuse the real HTTP entry points in a fresh test application.
        app = web.Application()
        app.router.add_get("/game", crocodile.serve_index)
        app.router.add_post("/game", crocodile.serve_game_action)
        app.cleanup_ctx.append(viewer.cleanup_context)
        async with TestClient(TestServer(app)) as client:
            start = viewer.START_PREFIX + token
            async with client.get("/game", params={"tgWebAppStartParam": start}) as response:
                assert response.status == 200
                assert "3D Viewer" in await response.text()
            async with client.get("/game?view=model3d&asset=viewer.js") as response:
                assert response.status == 200
                assert "FBXLoader" in await response.text()
            async with client.get("/game?view=model3d&asset=../core/settings.py") as response:
                assert response.status == 404
            async def post(user, param=start, expected=200):
                headers = signed(settings, user, param) if user else {}
                async with client.post("/game?view=model3d", headers=headers) as response:
                    assert response.status == expected
                    if expected == 200:
                        assert await response.read() == b"test-fbx"
            await post(None, expected=401)
            await post(42)
            member.assert_not_awaited()
            await post(43)
            member.assert_awaited_once_with(chat_id=-123, user_id=43)
            member.return_value = SimpleNamespace(status="left")
            await post(43, expected=403)
            await post(99, expected=403)
            await post(43, viewer.START_PREFIX + private, expected=403)
            await post(42, viewer.START_PREFIX + "f" * 32, expected=404)
            await post(42, viewer.START_PREFIX + "../private", expected=404)
    asyncio.run(scenario())
