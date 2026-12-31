import asyncio
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from tests import test_smoke_imports  # noqa: F401
from AI import summarize as summary
from AI.year_recap import collect, commentary, pages, prompt_for
from infrastructure.persistence.sqlite_history import SQLiteHistoryRepository


def rows():
    for month in range(1, 13):
        for i in range(4):
            yield (
                f"2026-{month:02d}-10T12:0{i}:00",
                str(i % 2),
                ["Аня", "Маша"][i % 2],
                "",
                f"Кто поедет смотреть маяки в этом месяце? Встречаемся у вокзала, рейс {month}/{i}.",
            )


def test_all_months_and_complete_excerpts():
    report = collect(rows())
    prompt = prompt_for(report)
    assert len(prompt) <= 9000
    assert "2026" in prompt
    parts = pages(report, {})
    assert len(parts) > 1
    assert all(len(p.encode("utf-16-le")) <= 8192 for p in parts)
    output = "\n".join(parts)
    assert "Итоги 2026 года" in output and "2023" not in output
    assert "сообщений — 48" in output and "Аня — 24" in output
    for month in range(1, 13):
        assert any(
            f"10.{month:02d}.2026" in p and f"рейс {month}/3." in p for p in parts
        )
    assert output.endswith("4,0.")


def test_no_isolated_words_commands_or_unrelated_events():
    data = list(rows())[:1] + [("2026-01-10T12:01:00", "1", "Маша", "", "Кворум")]
    assert not collect(data).scenes
    data = list(rows())[:1] + [
        ("2026-01-10T12:25:00", "1", "Маша", "", "Идём встречать друзей!")
    ]
    assert not collect(data).scenes
    report = collect(rows())
    assert commentary(report, '{"1":"Как в 2023 году стояли маяки!"}') == {}
    assert commentary(report, '{"1":"**Самый креативный пользователь') == {}
    assert commentary(report, '{"1":"Пылесосы снова в моде."}') == {}
    assert commentary(report, '{"1":"Маяки теперь ждут гостей!"}') == {
        1: "Маяки теперь ждут гостей!"
    }


@pytest.mark.parametrize(
    "answer",
    [
        None,
        RuntimeError("private diagnostic"),
        "**Чат‑Гала 2023 | незаконченная таблица",
    ],
)
def test_year_delivery(monkeypatch, answer):
    status = SimpleNamespace(edit_text=AsyncMock())
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1),
        reply=AsyncMock(return_value=status),
        answer=AsyncMock(),
    )
    monkeypatch.setattr(summary, "_year_rows", lambda *a: rows())
    generate = AsyncMock(return_value=answer)
    if isinstance(answer, Exception):
        generate.side_effect = answer
    monkeypatch.setattr(summary, "_generate_with_active_model", generate)
    assert asyncio.run(summary.summarize_year(message, None, "test", ["typing"]))
    first = status.edit_text.await_args.args[0]
    assert status.edit_text.await_args.kwargs["parse_mode"] is None
    assert "2023" not in first and "private diagnostic" not in first
    assert "Итоги 2026" in first
    assert message.answer.await_args.args[0].endswith("4,0.")
    assert ("year", "1") not in summary._active_summaries


def test_yearly_stream_scoped_to_chat_and_calendar_year(tmp_path):
    path = tmp_path / "user_messages.log"
    path.write_text(
        "".join(
            f"{date}T12:00:00.000000 - Chat {chat} (Чат) - User 1 (test) [Аня]: пример\n"
            for date, chat in [
                ("2025-12-31", -1),
                ("2026-01-01", -1),
                ("2026-02-01", -2),
                ("2027-01-01", -1),
            ]
        ),
        encoding="utf-8",
    )
    repo = SQLiteHistoryRepository(tmp_path / "history.db", path)
    repo.initialize()
    report = collect(
        repo.yearly_messages("-1", datetime(2026, 1, 1), datetime(2027, 1, 1))
    )
    assert report.days == {"2026-01-01": 1}


def test_statistics_are_not_limited_to_sample():
    report = collect(
        (f"2026-07-04T11:00:00", str(i % 2), "Имя", "", "текст") for i in range(5101)
    )
    output = pages(report, {})[0]
    assert "5 101" in output and "Авторов — 2" in output
    assert "04.07.2026" in output
