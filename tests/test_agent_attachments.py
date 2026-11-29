import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

from tests import test_smoke_imports  # noqa: F401
from features import agent_core, agent_tools, agent_attachments
from infrastructure.ai.gigachat_agent import LITE, decode_response


def message():
    return NS(text="упупа как оценил бы эту шутку?", caption=None,
              chat=NS(id=-123, type="group"), from_user=NS(id=7, is_bot=False),
              message_id=1, bot=NS(), reply=AsyncMock(),
              reply_to_message=NS(chat=NS(id=-123), caption="как оцениваете шутку",
                                  photo=[NS(file_id="small"), NS(file_id="secret-photo-id")]))


def test_resolve_reply_and_current_photo():
    msg = message()
    att = agent_attachments.resolve_attachment(msg)
    assert (att.source, att.kind, att.file_id) == ("reply", "photo", "secret-photo-id")
    msg.photo = [NS(file_id="current")]
    assert agent_attachments.resolve_attachment(msg).file_id == "current"


def test_reject_foreign_chat_and_non_media_document():
    msg = message()
    msg.reply_to_message.chat.id = -999
    assert agent_attachments.resolve_attachment(msg) is None
    msg.document = NS(file_id="pdf", mime_type="application/pdf")
    assert agent_attachments.resolve_attachment(msg) is None


def test_planner_metadata_no_file_id_or_caption():
    msg = message()
    text = agent_attachments.planner_request(msg.text, msg)
    assert '"type": "photo"' in text and '"source": "reply"' in text
    assert msg.text in text
    assert "secret-photo-id" not in text and msg.reply_to_message.caption not in text
    assert "analyze_attachment" in {t.name for t in agent_tools.available_tools(True, has_attachment=True)}
    assert "analyze_attachment" not in {t.name for t in agent_tools.available_tools(True)}
    assert "analyze_attachment" not in {t.name for t in agent_tools.available_tools(True, media=False, has_attachment=True)}


def test_reply_photo_analysis_uses_real_question_and_bytes(monkeypatch):
    from infrastructure import media_io
    from AI import whatisthere
    msg = message()
    download = AsyncMock(return_value=b"actual-image")
    analyze = AsyncMock(return_value="Шутка про психолога: смена ролей.")
    monkeypatch.setattr(media_io, "download_telegram_bytes", download)
    monkeypatch.setattr(whatisthere, "analyze_media_bytes", analyze)
    result = asyncio.run(agent_attachments.analyze_attachment(msg))
    assert result["status"] == "ok" and "психолога" in result["analysis"]
    download.assert_awaited_once_with(msg.bot, "secret-photo-id", max_bytes=20 * 1024 * 1024)
    args = analyze.call_args.args
    assert args[:2] == (b"actual-image", "image/jpeg")
    assert msg.text in args[2] and msg.reply_to_message.caption in args[2]
    assert analyze.call_args.kwargs["strict_errors"] is True


def test_analysis_failure_is_not_missing_attachment(monkeypatch):
    from infrastructure import media_io
    monkeypatch.setattr(media_io, "download_telegram_bytes", AsyncMock(side_effect=RuntimeError("private")))
    result = asyncio.run(agent_attachments.analyze_attachment(message()))
    assert result["status"] == "error" and "Вложение есть" in result["detail"]
    assert "private" not in str(result)


def test_semantic_planner_can_analyze_reply(monkeypatch):
    msg = message()
    native = decode_response(LITE, {"choices": [{"finish_reason": "function_call", "message": {
        "role": "assistant", "content": "", "functions_state_id": "state",
        "function_call": {"name": "analyze_attachment", "arguments": {}},
    }}]})
    stop = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "done"}}]})
    planner = AsyncMock(side_effect=[native, stop])
    read = AsyncMock(return_value="Распознанная шутка про психолога")
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_read", read)
    tools = agent_tools.available_tools(True, has_attachment=True)
    outcome = asyncio.run(agent_core._execute(msg, msg.text, tools))
    assert not outcome.delivered
    assert "Распознанная шутка про психолога" in outcome.context
    read.assert_awaited_once_with("analyze_attachment", {}, msg)
    first = planner.call_args_list[0].args
    assert '"source": "reply"' in first[1][1]["content"]
    assert "analyze_attachment" in {s["name"] for s in first[2]}


def test_oversize_never_downloaded(monkeypatch):
    from infrastructure import media_io
    msg = message()
    msg.reply_to_message.photo[-1].file_size = 21 * 1024 * 1024
    download = AsyncMock()
    monkeypatch.setattr(media_io, "download_telegram_bytes", download)
    assert asyncio.run(agent_attachments.analyze_attachment(msg))["status"] == "error"
    download.assert_not_awaited()
