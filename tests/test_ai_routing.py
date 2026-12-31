import asyncio
import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PIL import Image

from tests import test_smoke_imports  # noqa: F401
from infrastructure.ai import budget, clients, media_routes, routing
from infrastructure.ai.execution import TokenTrackedText


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("UPUPA_AI_DB", str(tmp_path / "ai.sqlite"))
    monkeypatch.setenv("UPUPA_AI_ROUTING", "1")
    monkeypatch.setattr(clients, "groq_ai", Mock())
    monkeypatch.setattr(clients, "openrouter_ai", Mock())
    monkeypatch.setattr(routing, "cloud", Mock(side_effect=RuntimeError("offline")))


def test_quota_is_atomic_and_survives_reopen():
    def attempt(_):
        try:
            budget.call("openrouter", "chat", lambda: "ok", calls=5)
            return True
        except budget.Unavailable:
            return False

    with ThreadPoolExecutor(5) as pool:
        assert sum(pool.map(attempt, range(25))) == 5
    assert "5/50" in budget.report()


def test_daily_limit_transfers_to_free_router_and_blocks_retries():
    clients.groq_ai.generate_text.side_effect = RuntimeError(
        "429 tokens per day try again in 2h3m"
    )
    clients.openrouter_ai.generate_text.return_value = "reserve"
    assert routing.generate("private text") == "reserve"
    assert routing.generate("private text") == "reserve"
    clients.groq_ai.generate_text.assert_called_once()
    assert "суточный лимит" in budget.report()
    assert "private text" not in budget.report()
    assert budget.cooldown(RuntimeError("429 daily try again in 2h3m"))[0] == 7381


def test_separate_pools_and_true_usage():
    text = TokenTrackedText("ok", usage={"total_tokens": 7})
    opts = dict(cap=100, calls=10)
    budget.call("groq/120b", "chat", lambda: text, reserve=60, pool="chat", **opts)
    with pytest.raises(budget.Unavailable):
        budget.call("groq/120b", "chat", lambda: text, reserve=64, pool="chat", **opts)
    budget.call("groq/120b", "game", lambda: text, reserve=20, pool="game", **opts)
    budget.call(
        "groq/120b", "summary", lambda: text, reserve=10, pool="reserve", **opts
    )
    assert "21" in budget.report()


def test_chronicle_cannot_consume_chat_budget():
    from AI.summarize import _generate_with_active_model

    with pytest.raises(budget.Unavailable):
        asyncio.run(_generate_with_active_model("test", "-100", feature="chronicle"))
    clients.groq_ai.generate_text.assert_not_called()
    clients.openrouter_ai.generate_text.assert_not_called()


def test_chronicle_failures_persist_and_do_not_change_activity(tmp_path):
    from features.chronicle.service import SQLiteChronicleCandidateStore

    db = tmp_path / "history.db"
    store = SQLiteChronicleCandidateStore(db)
    store.init_schema()
    now = datetime.now(timezone.utc).replace(microsecond=0)
    args = dict(chat_id=42, candidate_key="test", timestamp=now, due_at=now)
    cid = store.upsert_candidate(**args)
    for i, delay in enumerate((5, 30)):
        store.record_ai_failure(cid, now)
        store = SQLiteChronicleCandidateStore(db)
        row = store.get_candidate(cid)
        assert row.due_at == now + timedelta(minutes=delay)
        assert row.last_activity_at == now
    store.record_ai_failure(cid, now)
    store.upsert_candidate(**args)
    assert not store.due_candidates(now + timedelta(days=1))


def test_background_summary_never_mutates_model():
    clients.groq_ai.generate_text.return_value = "short"
    assert routing.generate("history", feature="summary") == "short"
    assert (
        clients.groq_ai.generate_text.call_args.kwargs["model_name"]
        == "openai/gpt-oss-20b"
    )
    clients.openrouter_ai.generate_text.assert_not_called()


def test_cloudflare_response_and_neurons(monkeypatch):
    monkeypatch.setattr(
        routing,
        "cloud",
        lambda *a, **kw: {
            "choices": [{"message": {"content": "<think>xx</think>ok"}}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20},
        },
    )
    assert routing.generate("data", feature="chronicle") == "ok"
    with budget.transaction() as db:
        assert db.execute("SELECT units FROM spend").fetchone() == (10,)


def test_region_exclusion_is_persistent():
    budget.pause(
        "gemini", RuntimeError("User location is not supported for the API use.")
    )
    with pytest.raises(budget.Unavailable):
        budget.call("gemini", "chat", lambda: pytest.fail("unexpected Gemini call"))
    assert "регион" in budget.report()


def test_vision_fallback_and_video(monkeypatch):
    buf = io.BytesIO()
    Image.new("RGB", (5, 5)).save(buf, "PNG")
    clients.groq_ai.analyze_image.side_effect = RuntimeError("429")
    monkeypatch.setattr(media_routes, "_gemma", lambda *a: "seen")
    assert media_routes.analyze(buf.getvalue(), "image/png", "describe") == "seen"
    assert media_routes.analyze(b"video", "video/mp4", "describe") == "seen"
    assert "2/50" in budget.report()


def test_video_frame_fallback(monkeypatch):
    monkeypatch.setattr(media_routes, "_gemma", Mock(side_effect=ValueError()))
    monkeypatch.setattr(media_routes, "_frames", lambda data: b"sheet")
    clients.groq_ai.analyze_image.return_value = "ok"
    assert media_routes.analyze(b"video", "video/mp4", "prompt") == "ok"
    assert clients.groq_ai.analyze_image.call_args.args[0] == b"sheet"


def test_embeddings_fallback(monkeypatch):
    from services import smart_search

    monkeypatch.setattr(smart_search, "EMBEDDING_MODEL_NAME", routing.BGE)
    monkeypatch.setattr(smart_search, "_embedding_available", lambda: False)
    assert asyncio.run(
        smart_search.find_relevant_context("красный", ["зелёный", "красный цвет"])
    ) == ["красный цвет"]


def test_russian_voices_restart_full_script(monkeypatch):
    from services import russian_speech

    monkeypatch.setenv("AZURE_SPEECH_REGION", "westeurope")
    monkeypatch.setenv("AZURE_SPEECH_KEY", "test")
    wav = b"RIFF" + bytes(64)
    monkeypatch.setattr(
        russian_speech, "azure", Mock(side_effect=[wav, RuntimeError("offline")])
    )
    local = Mock(return_value=wav)
    monkeypatch.setattr(russian_speech, "piper", local)
    name, clips = asyncio.run(russian_speech.utterances([("тест", 0), ("тест два", 1)]))
    assert name == "piper" and len(clips) == 2 and local.call_count == 2


def test_dnd_fallback_preserves_one_turn(monkeypatch):
    from AI import dnd_generation_resilience as dnd

    stub = SimpleNamespace(generate_session_response=None)
    dnd.configure_dnd_generation_resilience(stub)
    session = SimpleNamespace(active_model="gemini", conversation=[], chat_id=1)
    monkeypatch.setattr(dnd, "_fallback_prompt", lambda *args: "move")
    monkeypatch.setattr(
        dnd, "_guarded_groq_text", Mock(side_effect=RuntimeError("429"))
    )
    clients.openrouter_ai.unwrap.return_value.generate_text.return_value = "result"
    assert asyncio.run(stub.generate_session_response(session, "move")) == "result"
    assert session._dnd_last_generation_provider == "openrouter"
    assert len(session.conversation) == 2


def test_chat_uses_cloud_after_both_rate_limits(monkeypatch):
    clients.groq_ai.generate_text.side_effect = RuntimeError("429")
    clients.openrouter_ai.generate_text.side_effect = RuntimeError("429")
    monkeypatch.setattr(routing, "cloud", lambda *a, **kw: {"response": "ok"})
    assert routing.generate("hello") == "ok"
    assert "cf/text" in budget.report()


def test_gemini_probe_does_not_rotate_or_resend(monkeypatch):
    fake = Mock()
    fake.models.generate_content.side_effect = RuntimeError(
        "User location is not supported"
    )
    monkeypatch.setattr(clients, "gemini_client", fake)
    routing.probe_gemini()
    routing.probe_gemini()
    fake.models.generate_content.assert_called_once()
    assert fake.models.generate_content.call_args.kwargs["contents"] == "Reply OK"


def test_chronicle_yields_to_search_and_interactive():
    budget.call("cf/text", "chronicle", lambda: "ok", reserve=7400, cap=7500)
    assert not budget.chronicle_available()
    with pytest.raises(budget.Unavailable):
        budget.call("cf/text", "chronicle", lambda: "no", reserve=150, cap=7500)
    assert (
        budget.call("cf/search", "memory", lambda: "ok", reserve=100, cap=9000) == "ok"
    )


def test_status_is_admin_only(monkeypatch):
    from unittest.mock import AsyncMock
    from handlers.ai_modes import ai_status

    monkeypatch.setattr(routing.settings, "ADMIN_ID", 111)
    msg = SimpleNamespace(
        sender_chat=None, from_user=SimpleNamespace(id=222), reply=AsyncMock()
    )
    asyncio.run(ai_status(msg))
    msg.reply.assert_not_called()
    msg.from_user.id = 111
    asyncio.run(ai_status(msg))
    msg.reply.assert_awaited_once()


def test_gigachat_reserve(monkeypatch):
    monkeypatch.setattr(routing.settings, "GIGACHAT_API_KEY", "fake")
    giga = Mock()
    monkeypatch.setattr(clients, "gigachat_model", giga)
    giga.generate_content.return_value = SimpleNamespace(text="ok", _upupa_usage={"total_tokens": 8})
    giga.analyze_image.return_value = SimpleNamespace(text="caption")
    for model in (routing.LARGE, routing.ROUTER, routing.CLOUD, "groq/qwen", "cf/vision"):
        budget.pause(model, RuntimeError("429"))
    assert routing.generate("hello", max_tokens=123, with_provider=True) == ("ok", "gigachat")
    assert giga.generate_content.call_args.kwargs["max_tokens"] == 123
    assert "токенов 8" in budget.report()
    assert routing.route("chat", "gigachat").count("gigachat") == 1
    assert "gigachat" not in routing.route("chronicle")
    photo = io.BytesIO()
    Image.new("RGB", (40, 40)).save(photo, "PNG")
    clients.groq_ai.analyze_image.side_effect = RuntimeError("429")
    assert media_routes.analyze(photo.getvalue(), "image/png", "test", caption=True) == "caption"
    assert giga.analyze_image.call_args.args[1:] == (media_routes.GIGACHAT_CAPTION, 160)
    assert "без оскорблений" in media_routes.GIGACHAT_CAPTION
    media_routes.analyze(photo.getvalue(), "image/png", "original description")
    assert giga.analyze_image.call_args.args[1:] == ("original description", 384)


def test_cloudflare_daily_pause_shared():
    import requests
    response = requests.Response()
    response.status_code = 429
    response._content = b'{"errors":[{"code":4006}]}'
    budget.pause("cf/vision", requests.HTTPError(response=response))
    assert not budget.chronicle_available()
    with pytest.raises(budget.Deferred):
        routing.generate("test", feature="chronicle")
    with pytest.raises(budget.Deferred):
        budget.call("cf/search", "memory", lambda: "unexpected")
    assert budget.call("openrouter", "chat", lambda: "ok") == "ok"
