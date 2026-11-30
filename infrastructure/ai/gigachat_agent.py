"""Raw GigaChat agent contracts, independent of the legacy SDK's text adapter.

The pinned gigachat SDK predates native V2 calls. Keep the existing SDK and
dialogue adapter untouched. Wire formats follow the official REST docs and
ai-forever/gigachat examples/tools/parallel_function_calling_roundtrip.py.
"""
from __future__ import annotations

import asyncio
import os
import time
import uuid
from dataclasses import dataclass
from typing import Any

import requests

from core.settings import GIGACHAT_API_KEY
from infrastructure.ai.execution import run_ai_provider_call

LITE = "GigaChat-2"
PRO = "GigaChat-2-Pro"
MAX = "GigaChat-2-Max"
ULTRA = "GigaChat-3-Ultra"
API_URL = "https://api.giga.chat"
OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
BLOCKED_REASONS = {"blacklist", "error", "length", "content_filter", "censored"}
INTENT_TIMEOUT_SECONDS = 2.5
INTENT_QUEUE_TIMEOUT_SECONDS = 0.25


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: Any
    call_id: str | None = None


@dataclass(frozen=True)
class PlanResponse:
    model: str
    usage: dict
    calls: tuple[ToolCall, ...]
    assistant_messages: tuple[dict, ...]
    finish_reason: str | None = None


def build_payload(model: str, messages: list[dict], tools: list[dict], force_function: str | None = None) -> tuple[str, dict]:
    """V1 for GigaChat 2; V2 for Ultra, with native parallel calls."""
    if model == ULTRA:
        if force_function is not None:
            raise ValueError("Forced function selection uses REST V1")
        return "/v2/chat/completions", {
            "model": model,
            "messages": messages,
            "tools": [{"functions": {"specifications": tools}}],
            "tool_config": {"mode": "auto"},
            "model_options": {"parallel_tool_calls": True, "temperature": 0.1, "max_tokens": 768},
        }
    return "/v1/chat/completions", {
        "model": model, "messages": messages, "functions": tools,
        "function_call": {"name": force_function} if force_function else "auto", "temperature": 0.1, "max_tokens": 768,
    }


def initial_messages(model: str, system: str, user: str) -> list[dict]:
    def message(role: str, text: str) -> dict:
        return {"role": role, "content": [{"text": text}] if model == ULTRA else text}
    return [message("system", system), message("user", user)]


def decode_response(model: str, body: dict) -> PlanResponse:
    if model == ULTRA:
        messages = tuple(m for m in body.get("messages", []) if m.get("role") == "assistant")
        reasons = [body.get("finish_reason"), *(m.get("finish_reason") for m in messages)]
        reason = next((r for r in reasons if r in BLOCKED_REASONS), body.get("finish_reason"))
        calls = tuple(
            ToolCall(call["name"], call.get("arguments"), call.get("id"))
            for msg in messages for part in msg.get("content") or []
            if isinstance(call := part.get("function_call"), dict)
        )
        ids = [call.call_id for call in calls]
        if len(calls) > 1 and (any(not i for i in ids) or len(set(ids)) != len(ids)):
            raise ValueError("Invalid V2 parallel call correlation IDs")
    else:
        choice = body["choices"][0]
        msg = choice["message"]
        reason = choice.get("finish_reason")
        call = msg.get("function_call")
        calls = (ToolCall(call["name"], call.get("arguments")),) if isinstance(call, dict) else ()
        messages = ({k: msg[k] for k in ("role", "content", "functions_state_id", "function_call") if k in msg},)
    return PlanResponse(
        model=str(body.get("model") or model), usage=body.get("usage") or {},
        calls=() if reason in BLOCKED_REASONS else calls,
        assistant_messages=messages, finish_reason=reason,
    )


def append_receipts(model: str, messages: list[dict], response: PlanResponse, receipts: list[dict]) -> list[dict]:
    """Correlate results, but expose only execution receipts, never generated text/chat logs."""
    import json
    if len(receipts) != len(response.calls):
        raise ValueError("Receipt count does not match calls")
    if model != ULTRA:
        return messages + list(response.assistant_messages) + [
            {"role": "function", "name": call.name, "content": json.dumps(receipt, ensure_ascii=False)}
            for call, receipt in zip(response.calls, receipts)
        ]
    result = messages + list(response.assistant_messages)
    offset = 0
    for msg in response.assistant_messages:
        calls = [part["function_call"] for part in msg.get("content") or [] if isinstance(part.get("function_call"), dict)]
        if not calls:
            continue
        parts = []
        for call in calls:
            payload = {"name": call["name"], "result": receipts[offset]}
            if call.get("id"):
                payload["id"] = call["id"]
            parts.append({"function_result": payload})
            offset += 1
        tool_message = {"role": "tool", "content": parts}
        if msg.get("tools_state_id"):
            tool_message["tools_state_id"] = msg["tools_state_id"]
        result.append(tool_message)
    return result


_token: str | None = None
_token_until = 0.0


def _verify() -> str | bool:
    # Never disable TLS verification in the new transport. Use the installed
    # Russian trusted CA bundle, or the requests/system CA configuration.
    return os.environ.get("UPUPA_GIGACHAT_CA_BUNDLE") or True


def _http_timeout(default: tuple[int, int], deadline: float | None) -> tuple[float, float]:
    if deadline is None:
        return default
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("GigaChat intent deadline expired")
    # The caller can time out before the synchronous worker finishes. Bound
    # connect/read in that worker too, since it keeps the shared slot.
    return min(default[0], remaining / 2), min(default[1], remaining / 2)


def _access_token(deadline: float | None = None) -> str:
    global _token, _token_until
    if _token and time.monotonic() < _token_until:
        return _token
    if not GIGACHAT_API_KEY:
        raise RuntimeError("GIGACHAT_API_KEY is not configured")
    key = GIGACHAT_API_KEY.strip()
    authorization = key if key.lower().startswith("basic ") else "Basic " + key
    result = requests.post(
        OAUTH_URL,
        headers={"Authorization": authorization, "RqUID": str(uuid.uuid4()), "Accept": "application/json"},
        data={"scope": "GIGACHAT_API_PERS"}, timeout=_http_timeout((5, 15), deadline), verify=_verify(),
    )
    result.raise_for_status()
    _token = str(result.json()["access_token"])
    _token_until = time.monotonic() + 25 * 60
    return _token


def _request(
    model: str, messages: list[dict], tools: list[dict], force_function: str | None = None,
    *, deadline: float | None = None,
) -> PlanResponse:
    global _token_until
    path, payload = build_payload(model, messages, tools, force_function)
    for attempt in range(2):
        token = _access_token(deadline)
        response = requests.post(
            API_URL + path, json=payload,
            headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
            timeout=_http_timeout((5, 35), deadline), verify=_verify(),
        )
        if response.status_code == 401 and attempt == 0:
            _token_until = 0.0
            continue
        response.raise_for_status()
        return decode_response(model, response.json())
    raise RuntimeError("GigaChat authorization failed")


def request_plan(model: str, messages: list[dict], tools: list[dict], force_function: str | None = None) -> PlanResponse:
    # Same process-wide governor as dialogue/media, also records token usage.
    return run_ai_provider_call(
        "gigachat.agent.plan", _request, model, messages, tools, force_function,
        requested_model=model, timeout_seconds=65, queue_timeout_seconds=20,
    )


async def request_intent(messages: list[dict], schema: dict) -> PlanResponse:
    deadline = time.monotonic() + INTENT_TIMEOUT_SECONDS

    def classify() -> PlanResponse:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("GigaChat intent deadline expired")
        return run_ai_provider_call(
            "gigachat.agent.intent", _request, LITE, messages, [schema], schema["name"],
            requested_model=LITE, timeout_seconds=remaining,
            queue_timeout_seconds=min(INTENT_QUEUE_TIMEOUT_SECONDS, remaining),
            provider_deadline=deadline, deadline=deadline,
        )

    return await asyncio.wait_for(asyncio.to_thread(classify), timeout=INTENT_TIMEOUT_SECONDS)
