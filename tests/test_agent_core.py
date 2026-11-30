"""Offline contract/regression tests: no provider credentials or real network."""
import asyncio
from collections import OrderedDict
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from features import agent_core, agent_tools
from infrastructure.ai import gigachat_agent
from infrastructure.ai.gigachat_agent import (
    LITE, PRO, MAX, ULTRA, append_receipts, build_payload, decode_response, initial_messages,
)


def test_catalog_is_availability_only(monkeypatch):
    monkeypatch.setattr(agent_tools, "model3d_available", lambda: True)
    names = {t.name for t in agent_tools.available_tools(True)}
    assert {"generate_image", "generate_chat_comic", "generate_3d_model", "world_war", "respond_in_dialogue"} <= names
    assert "escalate_planning" not in names
    assert "escalate_planning" in {t.name for t in agent_tools.available_tools(True, expert=True)}
    assert all(not t.group_only for t in agent_tools.available_tools(False))
    assert all(not t.direct for t in agent_tools.available_tools(True, media=False))
    monkeypatch.setattr(agent_tools, "model3d_available", lambda: False)
    assert "generate_3d_model" not in {t.name for t in agent_tools.available_tools(True)}


def test_model_budget():
    expert = agent_core.SPECIAL_CHAT_ID
    assert agent_core.model_chain(123, "ultra") == (LITE,)
    assert agent_core.model_chain(expert, "ultra")[0] == ULTRA
    assert agent_core.model_chain(expert, "ultra", {ULTRA: 2_000_000})[0] == MAX
    assert agent_core.model_chain(expert, "ultra", {ULTRA: 2_000_000, MAX: 2_000_000, PRO: 2_000_000}) == (LITE,)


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


def _v1_call(name, args):
    return decode_response(LITE, {"choices": [{"finish_reason": "function_call", "message": {
        "role": "assistant", "content": "", "functions_state_id": "state",
        "function_call": {"name": name, "arguments": args},
    }}]})


def _message(chat_id=123):
    from unittest.mock import AsyncMock
    return SimpleNamespace(chat=SimpleNamespace(id=chat_id, type="group"),
                           from_user=SimpleNamespace(id=7), reply=AsyncMock())


def test_parallel_results_not_returned_to_planner(monkeypatch):
    message = _message(agent_core.SPECIAL_CHAT_ID)
    calls = []
    async def usage():
        return {}
    async def plan(model, messages, schemas):
        calls.append((model, messages))
        if model == LITE:
            return _v1_call("escalate_planning", {"level": "ultra"})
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
    result = asyncio.run(agent_core._execute(message, "Сопоставь данные", agent_tools.available_tools(True, expert=True)))
    assert "RAW_PRIVATE_TOOL_RESULT" in result.context
    assert [model for model, _ in calls] == [LITE, ULTRA]
    assert "RAW_PRIVATE_TOOL_RESULT" not in repr(calls)


def test_fallback_does_not_promote_other_chats(monkeypatch):
    message = _message()
    tried = []
    async def fail(model, messages, schemas):
        tried.append(model)
        raise RuntimeError("unavailable")
    monkeypatch.setattr(agent_core, "_plan", fail)
    result = asyncio.run(agent_core._execute(message, "погода в Москве", agent_tools.available_tools(True)))
    assert tried == [LITE]
    assert not result.delivered and not result.context
    message.reply.assert_not_awaited()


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




@pytest.mark.parametrize("text,tool,args", [
    ("упупа а можешь нарисовать комикс по чату", "generate_chat_comic", {}),
    ("упупа рисуй комикс", "generate_chat_comic", {}),
    ("Хочу увидеть удода в доспехах", "generate_image", {"prompt": "удод в доспехах"}),
    ("Представь это в объёме", "generate_3d_model", {"prompt": "удод"}),
    ("Предложи союз государству №7", "world_alliance", {"target": "№7"}),
])
def test_model_decides_not_local_regex(monkeypatch, text, tool, args):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(agent_tools, "model3d_available", lambda: True)
    message = _message()
    planner = AsyncMock(return_value=_v1_call(tool, args))
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    result = asyncio.run(agent_core._execute(message, text, agent_tools.available_tools(True)))
    assert result.delivered
    planner.assert_awaited_once()
    schemas = planner.call_args.args[2]
    assert {"generate_image", "generate_chat_comic", "respond_in_dialogue"} <= {s["name"] for s in schemas}
    execute.assert_awaited_once_with(tool, args, message)


def test_dialogue_requires_semantic_decision(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    monkeypatch.setattr(agent_core, "_plan", AsyncMock(return_value=_v1_call("respond_in_dialogue", {})))
    outcome = asyncio.run(agent_core._execute(message, "Привет", agent_tools.available_tools(True)))
    assert not outcome.delivered and not outcome.context
    execute.assert_not_awaited()
    message.reply.assert_not_awaited()


@pytest.mark.parametrize("text,tool,arg", [
    ("Привет, как дела?", "respond_in_dialogue", ""),
    ("Хочу рисунок", "generate_image", "жаба"),
    ("Сделай комикс по чату", "generate_chat_comic", ""),
    ("Не надо рисовать", "respond_in_dialogue", ""),
])
def test_no_call_recovers_semantic_decision(monkeypatch, text, tool, arg):
    from unittest.mock import AsyncMock
    message = _message()
    plan = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text only"}}]})
    planner = AsyncMock(side_effect=[plan, _v1_call("choose_action", {"tool": tool, "argument": arg})])
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    result = asyncio.run(agent_core._execute(message, text, agent_tools.available_tools(True)))
    assert planner.await_count == 2
    assert planner.call_args.kwargs["force_function"] == "choose_action"
    if tool == "respond_in_dialogue":
        assert not result.delivered
        execute.assert_not_awaited()
    else:
        assert result.delivered
        args = {"prompt": arg} if arg else {}
        execute.assert_awaited_once_with(tool, args, message)
    message.reply.assert_not_awaited()


def test_recovery_failure_is_not_user_error(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    plan = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text only"}}]})
    planner = AsyncMock(return_value=plan)
    monkeypatch.setattr(agent_core, "_plan", planner)
    assert asyncio.run(agent_core._execute(message, "рисунок", agent_tools.available_tools(True))).delivered
    assert planner.await_count == 2
    assert "уточнить" not in message.reply.call_args.args[0]


def test_filtered_response_never_recovered(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    plan = decode_response(LITE, {"choices": [{"finish_reason": "blacklist", "message": {"content": ""}}]})
    planner = AsyncMock(return_value=plan)
    monkeypatch.setattr(agent_core, "_plan", planner)
    assert asyncio.run(agent_core._execute(message, "рисунок", agent_tools.available_tools(True))).delivered
    planner.assert_awaited_once()


def test_forced_semantic_classifier_wire_contract():
    schema = agent_core._route_schema({t.name: t for t in agent_tools.available_tools(False)})
    path, payload = build_payload(LITE, initial_messages(LITE, "system", "test"), [schema], "choose_action")
    assert path == "/v1/chat/completions"
    assert payload["function_call"] == {"name": "choose_action"}
    assert "generate_image" in schema["parameters"]["properties"]["tool"]["enum"]
    assert "generate_chat_comic" not in schema["parameters"]["properties"]["tool"]["enum"]
    assert "escalate_planning" not in schema["parameters"]["properties"]["tool"]["enum"]


def test_recovered_read_does_not_send_synthetic_receipt(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    plan = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text"}}]})
    planner = AsyncMock(side_effect=[plan, _v1_call("choose_action", {"tool": "get_weather", "argument": "Москва"})])
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_read", AsyncMock(return_value="actual weather"))
    result = asyncio.run(agent_core._execute(message, "погода", agent_tools.available_tools(True)))
    assert "actual weather" in result.context
    assert planner.await_count == 2


def test_recovery_cannot_invoke_disabled_tool(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    plan = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text"}}]})
    planner = AsyncMock(side_effect=[plan, _v1_call("choose_action", {"tool": "generate_image", "argument": "жаба"})])
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    result = asyncio.run(agent_core._execute(message, "рисунок", agent_tools.available_tools(True, media=False)))
    assert result.delivered
    execute.assert_not_awaited()


def test_unavailable_tool_cannot_execute(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    monkeypatch.setattr(agent_core, "_plan", AsyncMock(return_value=_v1_call("generate_image", {"prompt": "жаба"})))
    outcome = asyncio.run(agent_core._execute(message, "Хочу рисунок", agent_tools.available_tools(True, media=False)))
    assert outcome.delivered
    execute.assert_not_awaited()


def test_comic_calls_native_service(monkeypatch):
    from unittest.mock import AsyncMock
    from AI import comic
    service = AsyncMock()
    monkeypatch.setattr(comic, "process_comic_command", service)
    message = _message()
    asyncio.run(agent_tools.execute_direct("generate_chat_comic", {}, message))
    service.assert_awaited_once_with(message)


def test_no_escalation_outside_expert(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    planner = AsyncMock(return_value=_v1_call("escalate_planning", {"level": "ultra"}))
    monkeypatch.setattr(agent_core, "_plan", planner)
    assert asyncio.run(agent_core._execute(message, "сложная задача", agent_tools.available_tools(True))).delivered
    planner.assert_awaited_once()


def test_recovery_transport_failure_falls_back_to_dialogue(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    stop = decode_response(LITE, {"choices": [{"finish_reason": "stop", "message": {"content": "text only"}}]})
    planner = AsyncMock(side_effect=[stop, RuntimeError("provider unavailable")])
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "execute_direct", execute)
    outcome = asyncio.run(agent_core._execute(message, "обычный запрос", agent_tools.available_tools(True)))
    assert not outcome.delivered and not outcome.context
    assert planner.await_count == 2
    execute.assert_not_awaited()
    message.reply.assert_not_awaited()


def test_escalation_transport_failure_falls_back_to_dialogue(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message(agent_core.SPECIAL_CHAT_ID)
    planner = AsyncMock(side_effect=[
        _v1_call("escalate_planning", {"level": "pro"}),
        RuntimeError("Pro unavailable"), RuntimeError("Lite unavailable"),
    ])
    monkeypatch.setattr(agent_core, "_plan", planner)
    monkeypatch.setattr(agent_core, "_recent_usage", AsyncMock(return_value={}))
    monkeypatch.setattr(agent_core, "model_chain", lambda *_args: (PRO, LITE))
    outcome = asyncio.run(agent_core._execute(message, "сложный запрос", agent_tools.available_tools(True, expert=True)))
    assert not outcome.delivered and not outcome.context
    assert [call.args[0] for call in planner.call_args_list] == [LITE, PRO, LITE]
    message.reply.assert_not_awaited()


def test_failed_terminal_action_is_not_replayed_as_dialogue(monkeypatch):
    from unittest.mock import AsyncMock
    message = _message()
    monkeypatch.setattr(agent_core, "_plan", AsyncMock(return_value=_v1_call("generate_image", {"prompt": "жаба"})))
    action = AsyncMock(side_effect=RuntimeError("delivery failed"))
    monkeypatch.setattr(agent_core, "execute_direct", action)
    outcome = asyncio.run(agent_core._execute(message, "нарисуй жабу", agent_tools.available_tools(True)))
    assert outcome.delivered
    action.assert_awaited_once()
    message.reply.assert_awaited_once()


@pytest.fixture
def agent_message(monkeypatch):
    monkeypatch.setattr(agent_core, "enabled", lambda _: True)
    monkeypatch.setattr(agent_core, "BLOCKED_USERS", set())
    monkeypatch.setattr(agent_core, "_seen", OrderedDict())
    monkeypatch.setattr(agent_core, "_active", set())
    message = _message()
    message.from_user.is_bot = False
    message.message_id = 42
    message.text = "Упупа, расскажи историю"
    return message


def test_fast_dialogue_skips_catalog_even_during_an_active_action(monkeypatch, agent_message):
    monkeypatch.setattr(agent_core, "_active", {(agent_message.chat.id, agent_message.from_user.id)})
    intent = AsyncMock(return_value=_v1_call("choose_intent", {"intent": "dialogue"}))
    monkeypatch.setattr(agent_core, "request_intent", intent)

    def unexpected_catalog(*args, **kwargs):
        pytest.fail("Ordinary dialogue loaded the full tool catalog")

    monkeypatch.setattr(agent_core, "available_tools", unexpected_catalog)
    assert asyncio.run(agent_core.maybe_run_agent(agent_message)) == agent_core.AgentOutcome()
    assert asyncio.run(agent_core.maybe_run_agent(agent_message)).delivered
    intent.assert_awaited_once()
    agent_message.reply.assert_not_awaited()


def test_fast_action_keeps_attachment_context_and_full_planner(monkeypatch, agent_message):
    agent_message.text = "Почему это смешно?"
    agent_message.reply_to_message = SimpleNamespace(photo=[SimpleNamespace(file_id="private-media-id")])
    intent = AsyncMock(return_value=_v1_call("choose_intent", {"intent": "action"}))
    monkeypatch.setattr(agent_core, "request_intent", intent)
    execute = AsyncMock(return_value=agent_core.AgentOutcome(context="Результат анализа"))
    monkeypatch.setattr(agent_core, "_execute", execute)

    outcome = asyncio.run(agent_core.maybe_run_agent(agent_message))
    assert outcome.context == "Результат анализа"
    messages, schema = intent.call_args.args
    assert schema["name"] == "choose_intent"
    assert '"source": "reply"' in messages[-1]["content"]
    assert "private-media-id" not in repr(messages)
    execute.assert_awaited_once()
    message, text, tools = execute.call_args.args
    assert message is agent_message and text == agent_message.text
    assert {"analyze_attachment", "get_weather"} <= {tool.name for tool in tools}


@pytest.mark.parametrize("finish_reason,delivered", [("stop", False), ("blacklist", True)])
def test_invalid_or_filtered_intent_never_runs_full_planner(monkeypatch, agent_message, finish_reason, delivered):
    response = decode_response(LITE, {"choices": [{"finish_reason": finish_reason, "message": {"content": ""}}]})
    monkeypatch.setattr(agent_core, "request_intent", AsyncMock(return_value=response))
    execute = AsyncMock()
    monkeypatch.setattr(agent_core, "_execute", execute)

    assert asyncio.run(agent_core.maybe_run_agent(agent_message)).delivered is delivered
    assert agent_message.reply.await_count == int(delivered)
    execute.assert_not_awaited()


def test_fast_intent_shares_gigachat_slot_with_media(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from infrastructure.ai.execution import AIExecutionGovernor, AIQueueTimeoutError

    governor = AIExecutionGovernor(
        max_concurrency=2, background_max_concurrency=1,
        queue_timeout_seconds=20, request_timeout_seconds=5,
    )
    monkeypatch.setattr(gigachat_agent, "run_ai_provider_call", governor.run)
    monkeypatch.setattr(gigachat_agent, "_request", lambda *args, **kwargs: pytest.fail("GigaChat slot is occupied"))
    entered, release = Event(), Event()

    def image():
        entered.set()
        release.wait(timeout=4)

    with ThreadPoolExecutor(max_workers=1) as callers:
        media = callers.submit(governor.run_media, "gigachat-image.generate", image)
        try:
            assert entered.wait(timeout=2)
            with pytest.raises(AIQueueTimeoutError):
                asyncio.run(gigachat_agent.request_intent([], agent_core.INTENT_SCHEMA))
            assert not media.done()
        finally:
            release.set()
            governor.shutdown()


def test_fast_intent_sends_one_forced_schema_with_short_http_timeout(monkeypatch):
    from time import monotonic
    from unittest.mock import Mock

    monkeypatch.setattr(gigachat_agent, "_token", "test-token")
    monkeypatch.setattr(gigachat_agent, "_token_until", monotonic() + 30)
    response = Mock(status_code=200)
    response.json.return_value = {"choices": [{"finish_reason": "function_call", "message": {
        "function_call": {"name": "choose_intent", "arguments": {"intent": "dialogue"}},
    }}]}
    post = Mock(return_value=response)
    monkeypatch.setattr(gigachat_agent.requests, "post", post)
    monkeypatch.setattr(
        gigachat_agent, "run_ai_provider_call",
        lambda operation, fn, *args, deadline, **kwargs: fn(*args, deadline=deadline),
    )

    result = asyncio.run(gigachat_agent.request_intent([], agent_core.INTENT_SCHEMA))
    assert result.calls[0].arguments == {"intent": "dialogue"}
    post.assert_called_once()
    request = post.call_args.kwargs
    assert request["json"]["functions"] == [agent_core.INTENT_SCHEMA]
    assert request["json"]["function_call"] == {"name": "choose_intent"}
    assert sum(request["timeout"]) <= gigachat_agent.INTENT_TIMEOUT_SECONDS
