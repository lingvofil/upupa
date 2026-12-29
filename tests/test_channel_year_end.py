import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from tests import test_smoke_imports  # noqa: F401
from features.channel import storage, year_end
from features.channel.scheduler import MOSCOW_TZ


def test_moscow_window():
    for raw, expected in [
        ("2026-12-30 20:00", False), ("2026-12-31 17:59", False),
        ("2026-12-31 18:00", True), ("2026-12-31 23:59", True),
        ("2027-01-01 00:00", False), ("2027-12-31 18:00", False),
    ]:
        assert year_end.due(MOSCOW_TZ.localize(datetime.fromisoformat(raw))) is expected


def test_recap_from_public_history_survives_restart(monkeypatch, tmp_path):
    from AI import summarize

    monkeypatch.setattr(storage, "POSTS_FILE", tmp_path / "posts.json")
    for day, kind, text in [
        ("2025-12-31", "normal", "прошлогоднее"),
        ("2026-06-05", "normal", "футбол"),
        ("2026-09-10", "external_comment", "чужое"),
        ("2026-12-10", "poll", "голосование"),
    ]:
        storage.append_post(dict(created_at=day, post_kind=kind, text=text))
    current = MOSCOW_TZ.localize(datetime(2026, 12, 31, 18))
    monkeypatch.setattr(year_end, "datetime", Mock(now=Mock(return_value=current)))
    result = "Главным спортом года у меня был футбол. Пока в голосовании не победил сон."
    generate = AsyncMock(return_value=result)
    monkeypatch.setattr(summarize, "_generate_with_active_model", generate)
    bot = SimpleNamespace(send_message=AsyncMock(return_value=SimpleNamespace(message_id=55)))
    for _ in range(2):
        asyncio.run(year_end.publish_once(bot, current))
    prompt = generate.call_args.args[0]
    assert "футбол" in prompt and "голосование" in prompt
    assert "прошлогоднее" not in prompt and "2026-09-10" not in prompt
    bot.send_message.assert_awaited_once_with(year_end.service.CHANNEL_TARGET, result, parse_mode=None)
    assert storage.load_posts()[-1]["message_id"] == 55


def test_fallback_without_history():
    text = asyncio.run(year_end.compose([]))
    assert "итоги года" in text and not year_end.service._validate_post(text, [])
