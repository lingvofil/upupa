"""Offline contract/regression tests: no provider credentials or real network."""
import asyncio
from types import SimpleNamespace

import pytest

from features import agent_core, agent_tools
from infrastructure.ai.gigachat_agent import (
    LITE, PRO, MAX, ULTRA, append_receipts, build_payload, decode_response, initial_messages,
)


def test_lite_only_outside_expert_and_budget_degrades():
    text = "Сравни статистику, соцграф и историю чата"
    tools = agent_tools.select_tools(text, True)
    expert = agent_core.SPECIAL_CHAT_ID
    assert agent_core.model_chain(123, text, tools) == (LITE,)
    assert agent_core.model_chain(expert, text, tools)[0] == ULTRA
    assert agent_core.model_chain(expert, text, tools, {ULTRA: 2_000_000})[0] == MAX
    assert agent_core.model_chain(expert, text, tools, {ULTRA: 2_000_000, MAX: 2_000_000, PRO: 2_000_000}) == (LITE,)


def test_select_tools_chat_scope_and_explicit_media():
    assert not agent_tools.select_tools("привет как дела", True)
    assert not agent_tools.select_tools("какая статистика в чате", False)
    assert not agent_tools.select_tools("нарисуй жабу", True, media=False)
    assert agent_tools.select_tools("нарисуй жабу", True)[0].name == "generate_image"
    assert not agent_tools.select_tools("нарисуй картинку про историю чата", True)
    assert all(not t.direct for t in agent_tools.select_tools("Какая погода и праздники?", True))


def test_registry_rejects_untrusted_ids_and_types():
    tool = agent_tools.REGISTRY["search_chat_history"]
    assert tool.validate({"query": "мем"}) == {"query": "мем"}
    for args in ({"query": "мем", "chat_id": 1}, {"query": 1}, {"query": " "}, {}):
        with pytest.raises(ValueError):
            tool.validate(args)


def test_native_v2_parallel_contract_and_correlated_receipts():
    messages = initial_messages(ULTRA, "system", "weather")
    path, payload = build_payload(ULTRA, messages, [agent_tools.REGISTRY["get_weather"].schema()])
    assert path == "/v2/chat/completions"
    assert payload["model_options"]["parallel_tool_calls"] is True
    assert payload["tools"][0]["functions"]["specifications"][0]["name"] == "get_weather"
    body = {"model": ULTRA, "finish_reason": "function_call", "messages": [
        {"role": "assistant", "tools_state_id": "state", "content": [
            {"function_call": {"id": "a", "name": "get_weather", "arguments": {"city": "Москва"}}},
            {"function_call": {"id": "b", "name": "get_weather", "arguments": {"city": "Казань"}}},
        ]}
    ], "usage": {"total_tokens": 80}}
    response = decode_response(ULTRA, body)
    assert len(response.calls) == 2
    following = append_receipts(ULTRA, messages, response, [{"status": "ok"}, {"status": "ok"}])
    assert following[-1]["role"] == "tool"
    assert following[-1]["tools_state_id"] == "state"
    assert [p["function_result"]["id"] for p in following[-1]["content"]] == ["a", "b"]


def test_native_v1_and_filter():
    path, payload = build_payload(LITE, initial_messages(LITE, "system", "weather"), [])
    assert path == "/v1/chat/completions"
    assert payload["function_call"] == "auto"
    body = {"choices": [{"finish_reason": "function_call", "message": {
        "role": "assistant", "content": "", "functions_state_id": "state",
        "function_call": {"name": "get_weather", "arguments": {"city": "Москва"}},
    }}]}
    response = decode_response(LITE, body)
    following = append_receipts(LITE, payload["messages"], response, [{"status": "ok"}])
    assert following[-1]["role"] == "function"
    assert following[-1]["name"] == "get_weather"
    body["choices"][0]["finish_reason"] = "blacklist"
    assert not decode_response(LITE, body).calls


def test_parallel_results_not_returned_to_planner(monkeypatch):
    chat_id = agent_core.SPECIAL_CHAT_ID
    message = SimpleNamespace(chat=SimpleNamespace(id=chat_id, type="group"), from_user=SimpleNamespace(id=7))
    text = "Сравни статистику и погоду в Москве"
    tools = agent_tools.select_tools(text, True)
    calls = []
    async def usage():
        return {}
    async def plan(model, messages, schemas):
        calls.append((model, messages))
        return decode_response(ULTRA, {"messages": [{
            "role": "assistant", "content": [
                {"function_call": {"id": "1", "name": "chat_activity", "arguments": {}}},
                {"function_call": {"id": "2", "name": "get_weather", "arguments": {"city": "Москва"}}},
            ],
        }]})
    async def read(name, args, msg):
        return "RAW_PRIVATE_TOOL_RESULT"
    monkeypatch.setattr(agent_core, "_recent_usage", usage)
    monkeypatch.setattr(agent_core, "_plan", plan)
    monkeypatch.setattr(agent_core, "execute_read", read)
    result = asyncio.run(agent_core._execute(message, text, tools))
    assert "RAW_PRIVATE_TOOL_RESULT" in result.context
    assert len(calls) == 1
    assert "RAW_PRIVATE_TOOL_RESULT" not in repr(calls)


def test_fallback_does_not_promote_other_chats(monkeypatch):
    message = SimpleNamespace(chat=SimpleNamespace(id=123, type="group"), from_user=SimpleNamespace(id=7))
    tried = []
    async def fail(model, messages, schemas):
        tried.append(model)
        raise RuntimeError("unavailable")
    monkeypatch.setattr(agent_core, "_plan", fail)
    result = asyncio.run(agent_core._execute(message, "погода в Москве", agent_tools.select_tools("погода в Москве", True)))
    assert tried == [LITE]
    assert "недоступен" in result.context


def test_v2_duplicate_ids_are_rejected():
    call = {"function_call": {"id": "same", "name": "get_weather", "arguments": {"city": "Москва"}}}
    with pytest.raises(ValueError):
        decode_response(ULTRA, {"messages": [{"role": "assistant", "content": [call, call]}]})


def test_agent_default_all_chats_without_lab(monkeypatch):
    monkeypatch.setattr(agent_core, "GIGACHAT_API_KEY", "test")
    monkeypatch.delenv("UPUPA_AGENT_ENABLED", raising=False)
    assert agent_core.enabled(12345)
    assert agent_core.enabled(agent_core.SPECIAL_CHAT_ID)
    monkeypatch.setenv("UPUPA_AGENT_ENABLED", "0")
    assert not agent_core.enabled(12345)


def test_diplomacy_shortlist_and_3d_availability(monkeypatch):
    selected = agent_tools.select_tools("Упупа, объяви войну государству №7", True)
    assert [t.name for t in selected] == ["world_war"]
    assert not agent_tools.select_tools("объяви войну государству №7", False)
    assert all(not t.direct for t in agent_tools.select_tools("Какие союзы у нашего государства?", True))
    monkeypatch.setattr(agent_tools, "model3d_available", lambda: True)
    assert [t.name for t in agent_tools.select_tools("Упупа, создай 3D-модель жабы", True)] == ["generate_3d_model"]
    monkeypatch.setattr(agent_tools, "model3d_available", lambda: False)
    assert not any(t.name == "generate_3d_model" for t in agent_tools.select_tools("создай 3D-модель жабы", True))


@pytest.mark.parametrize("text", [
    "упупа а можешь нарисовать комикс по чату",
    "упупа рисуй комикс",
    "Упупа, нарисуй комикс по истории чата!",
    "сделай комикс про нас",
    "Упупа, нарисуй комикс за последние 12 часов",
])
def test_comic_shortlist(text):
    assert [t.name for t in agent_tools.select_tools(text, True)] == ["generate_chat_comic"]
    assert not agent_tools.select_tools(text, True, media=False)
    assert not agent_tools.select_tools(text, False)


@pytest.mark.parametrize("text", [
    "упупа не рисуй комикс",
    "упупа зачем ты рисуешь комикс?",
    "упупа нарисуй комикс за прошлый год",
    "упупа нарисуй комикс про жабу",
    "упупа рисуй комикс и отправь всем",
])
def test_comic_local_route_is_narrow(text):
    assert not agent_tools.is_chat_comic_request(text)
    assert not any(t.name == "generate_chat_comic" for t in agent_tools.select_tools(text, True))


def test_comic_dispatch_without_planner(monkeypatch):
    from unittest.mock import AsyncMock
    message = SimpleNamespace(chat=SimpleNamespace(id=123, type="group"), from_user=SimpleNamespace(id=7))
    text = "упупа а можешь нарисовать комикс по чату"
    planner = AsyncMock(side_effect=AssertionError("planner must not run"))
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    result = asyncio.run(agent_core._execute(message, text, agent_tools.select_tools(text, True)))
    assert result.delivered
    planner.assert_not_awaited()
    execute.assert_awaited_once_with("generate_chat_comic", {}, message)


def test_comic_calls_native_service(monkeypatch):
    from unittest.mock import AsyncMock
    from AI import comic
    service = AsyncMock()
    monkeypatch.setattr(comic, "process_comic_command", service)
    message = SimpleNamespace(chat=SimpleNamespace(id=123, type="group"), from_user=SimpleNamespace(id=7))
    asyncio.run(agent_tools.execute_direct("generate_chat_comic", {}, message))
    service.assert_awaited_once_with(message)


def test_media_no_call_returns_honest_status(monkeypatch):
    from unittest.mock import AsyncMock
    message = SimpleNamespace(chat=SimpleNamespace(id=123, type="group"), from_user=SimpleNamespace(id=7), reply=AsyncMock())
    plan = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text only"}}]})
    monkeypatch.setattr(agent_core, "_plan", AsyncMock(return_value=plan))
    text = "нарисуй жабу"
    result = asyncio.run(agent_core._execute(message, text, agent_tools.select_tools(text, True)))
    assert result.delivered
    message.reply.assert_awaited_once()
