"""Routing policy. Provider calls are synchronous, run via asyncio.to_thread."""

import logging
import math
import os
import re

import requests

from core import settings
from infrastructure.ai import budget
from infrastructure.ai.execution import (
    TokenTrackedText,
    ai_execution_lane,
    ai_feature_context,
    run_ai_provider_call,
)

QWEN = "@cf/qwen/qwen3.8-27b"
BGE = "@cf/baai/bge-m3"
GEMMA = "google/gemma-4-26b-a4b-it:free"
LARGE, SMALL, CLOUD, ROUTER = "groq/120b", "groq/20b", "cf/text", "openrouter"
BACKGROUND = {"chronicle", "channel", "world", "summary", "proactive", "auxiliary"}
ROUTES = {
    "chronicle": (CLOUD,),
    "channel": (CLOUD, SMALL),
    "world": (CLOUD, SMALL),
    "summary": (CLOUD, SMALL),
    "auxiliary": (CLOUD,),
    "proactive": (CLOUD,),
    "short": (SMALL, CLOUD),
    "game": (LARGE, ROUTER, CLOUD),
    "radio": (LARGE, CLOUD),
    "chat": (LARGE, ROUTER, CLOUD),
    "profile": (LARGE, ROUTER, CLOUD),
    "voice": (SMALL, CLOUD),
}


def enabled():
    return (
        os.getenv(
            "UPUPA_AI_ROUTING",
            "1"
            if settings.CLOUDFLARE_ACCOUNT_ID and settings.CLOUDFLARE_API_TOKEN
            else "0",
        )
        == "1"
    )


def cloud(model, payload, *, binary=False):
    if not settings.CLOUDFLARE_ACCOUNT_ID or not settings.CLOUDFLARE_API_TOKEN:
        raise budget.Unavailable("Cloudflare unconfigured")
    url = f"https://api.cloudflare.com/client/v4/accounts/{settings.CLOUDFLARE_ACCOUNT_ID}/ai/run/{model}"
    args = {"data": payload} if binary else {"json": payload}
    response = requests.post(
        url,
        headers={"Authorization": f"Bearer {settings.CLOUDFLARE_API_TOKEN}"},
        timeout=(4, 25),
        **args,
    )
    response.raise_for_status()
    data = response.json()
    if not data.get("success"):
        raise ValueError("Cloudflare rejected request")
    return data["result"]


def cloud_text(prompt, max_tokens, temperature):
    result = cloud(
        QWEN,
        {
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    answer = result.get("response") or (result.get("choices") or [{}])[0].get(
        "message", {}
    ).get("content")
    return TokenTrackedText(
        re.sub(r"(?s)^\s*<think>.*?</think>", "", answer or "").strip(),
        model_name=QWEN,
        usage=result.get("usage"),
    )


def embeddings(texts):
    cost = max(1, math.ceil(sum(len(t.encode()) for t in texts) * 1075 / 1e6))

    def fetch():
        vectors = cloud(BGE, {"text": texts})["data"]
        if len(vectors) != len(texts) or any(len(v) != 1024 for v in vectors):
            raise ValueError("invalid BGE-M3 shape")
        return vectors

    return budget.call(
        "cf/search",
        "memory",
        lambda: run_ai_provider_call("cloudflare.embed", fetch),
        reserve=cost,
        cap=9000,
    )


def route(feature, preferred=None):
    order = ROUTES[feature]
    if settings.GIGACHAT_API_KEY and feature in (
        "chat",
        "profile",
        "short",
        "voice",
        "radio",
        "summary",
    ):
        order += ("gigachat",)
    if feature in BACKGROUND or feature in ("game", "radio"):
        return order
    if preferred in ("gigachat", "siliconflow", "gemini", ROUTER):
        return tuple(dict.fromkeys((preferred, *order)))
    return order


def cloud_budget(prompt, max_tokens, feature):
    estimate = math.ceil((len(prompt.encode()) * 40909 + max_tokens * 290909) / 1e6)

    def cost(result):
        usage = getattr(result, "_upupa_usage", None) or {}
        if not usage.get("prompt_tokens"):
            return estimate
        return math.ceil(
            (
                usage["prompt_tokens"] * 40909
                + usage.get("completion_tokens", max_tokens) * 290909
            )
            / 1e6
        )

    return dict(
        reserve=estimate, cap=7500 if feature == "chronicle" else 9000, meter=cost
    )


def generate(
    prompt,
    *,
    feature="chat",
    preferred=None,
    chat_id=None,
    max_tokens=1024,
    temperature=0.7,
    presence_penalty=0.0,
    with_provider=False,
):
    from infrastructure.ai import clients

    background = feature in BACKGROUND
    lane = "background" if background else "interactive"
    options = dict(
        max_tokens=max_tokens,
        temperature=temperature,
        presence_penalty=presence_penalty,
    )
    with ai_execution_lane(lane), ai_feature_context(feature):
        for name in route(feature, preferred):
            try:
                if name in (LARGE, SMALL):
                    if len(prompt) // 2 + max_tokens > 8000:
                        continue
                    pool = (
                        "game"
                        if feature == "game"
                        else "reserve"
                        if background
                        else "chat"
                    )
                    model = (
                        "openai/gpt-oss-20b"
                        if name == SMALL
                        else settings.GROQ_TEXT_MODEL
                    )
                    text = budget.call(
                        name,
                        feature,
                        lambda: clients.groq_ai.generate_text(
                            prompt,
                            model_name=model,
                            max_retries=0,
                            request_timeout_seconds=25,
                            reject_truncated=feature in ("game", "summary"),
                            **options,
                        ),
                        pool=pool,
                        reserve=math.ceil(len(prompt) / 2) + max_tokens,
                        cap=200000,
                        calls=100,
                    )
                elif name == CLOUD:
                    text = budget.call(
                        name,
                        feature,
                        lambda: run_ai_provider_call(
                            "cloudflare.generate_text",
                            cloud_text,
                            prompt,
                            max_tokens,
                            temperature,
                        ),
                        **cloud_budget(prompt, max_tokens, feature),
                    )
                elif name == ROUTER:
                    text = budget.call(
                        name,
                        feature,
                        lambda: clients.openrouter_ai.generate_text(prompt, **options),
                        calls=50,
                    )
                elif name == "siliconflow":
                    text = budget.call(
                        name,
                        feature,
                        lambda: clients.siliconflow_ai.generate_text(prompt, **options),
                    )
                elif name == "gigachat":
                    text = budget.call(
                        name,
                        feature,
                        lambda: clients.gigachat_model.generate_content(
                            prompt,
                            chat_id=int(chat_id) if chat_id else None,
                            max_tokens=max_tokens,
                            temperature=temperature,
                        ),
                    ).text
                else:
                    client = clients.model
                    text = budget.call(
                        name,
                        feature,
                        lambda: client.generate_content(
                            prompt, chat_id=int(chat_id) if chat_id else None
                        ).text,
                    )
                return (text, name) if with_provider else text
            except budget.Deferred:
                if feature == "chronicle":
                    raise
                continue
            except Exception as exc:
                logging.warning(
                    "AI routing feature=%s model=%s reason=%s",
                    feature,
                    name,
                    type(exc).__name__,
                )
    raise budget.Unavailable(feature)


def probe_gemini():
    """Probe only one key and one model, never replay a user's failed prompt."""
    from infrastructure.ai.clients import gemini_client

    def request():
        return gemini_client.models.generate_content(
            model=settings.TEXT_GENERATION_MODEL_LIGHT,
            contents="Reply OK",
            config={"max_output_tokens": 8, "thinking_config": {"thinking_budget": 0}},
        )

    try:
        budget.call("gemini", "probe", request)
    except Exception as exc:
        logging.info("Gemini status probe: %s", type(exc).__name__)


async def health_loop():
    import asyncio

    while True:
        await asyncio.to_thread(probe_gemini)
        await asyncio.sleep(6 * 3600 + 5)
