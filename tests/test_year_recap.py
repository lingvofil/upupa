import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests import test_smoke_imports  # noqa: F401
from AI import summarize as summary


def sample(date="01.01"):
    return {"date": date, "display_name": "Алиса", "text": "Первая лыжня!"}


def test_year_budget_includes_dates_names_and_all_months():
    rows = [
        dict(
            sample(f"{day:02d}.{month:02d}"),
            display_name="Я" * 100,
            text="длинный текст " * 150,
        )
        for month in range(1, 13)
        for day in range(1, 29)
    ]
    prompt, local = summary._year_material(rows)
    assert len(prompt) <= 9000
    assert all(f"[01.{month:02d}]" in prompt for month in range(1, 13))
    assert "336 сообщений" in local
    assert len(local) < 1000


@pytest.mark.parametrize(
    "answer", [None, " ", RuntimeError("private diagnostic"), "итоги" * 900]
)
def test_year_delivery(monkeypatch, answer):
    status = SimpleNamespace(edit_text=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1),
        reply=AsyncMock(return_value=status),
        answer=AsyncMock(),
    )
    monkeypatch.setattr(
        summary, "_get_chat_messages", lambda *a, **k: ([sample()], {}, None)
    )
    generate = AsyncMock(return_value=answer)
    if isinstance(answer, Exception):
        generate.side_effect = answer
    monkeypatch.setattr(summary, "_generate_with_active_model", generate)
    assert asyncio.run(summary.summarize_year(message, None, "test", ["typing"]))
    first = status.edit_text.await_args.args[0]
    assert status.edit_text.await_args.kwargs["parse_mode"] is None
    if isinstance(answer, str) and answer.strip():
        assert first + message.answer.await_args.args[0] == answer
    else:
        assert "Алиса" in first and "01.01" in first and "выборке" in first
        assert "private diagnostic" not in first
    assert ("year", "1") not in summary._active_summaries


def test_year_history_does_not_scan_participants(monkeypatch):
    from unittest.mock import Mock
    from datetime import datetime

    repo = Mock()
    repo.select.return_value = [
        dict(
            timestamp=datetime.now().isoformat(),
            full_name="Анна",
            username="test",
            text="привет",
        )
    ]
    monkeypatch.setattr(summary, "get_history_repository", lambda path: repo)
    rows, _, _ = summary._get_chat_messages(
        "test", "1", datetime.now(), 5000, include_participants=False
    )
    assert rows[0]["text"] == "привет"
    repo.participants.assert_not_called()
