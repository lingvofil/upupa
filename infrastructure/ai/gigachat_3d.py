"""GigaChat built-in text2model3d, using the documented REST V1 contract."""
from __future__ import annotations

import os
import re
import uuid
from contextlib import contextmanager
from dataclasses import dataclass

import requests

from core.settings import GIGACHAT_API_KEY
from infrastructure.ai.execution import run_ai_media_call

MODEL = "GigaChat-2"
API = "https://api.giga.chat/v1"
OAUTH = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
MAX_FILE_BYTES = 45 * 1024 * 1024  # below the standard Telegram bot upload limit
MODEL_ID = re.compile(r'''data-model-id\s*=\s*["']([0-9a-fA-F-]{36})["']''')
FBX_HEADER = b"Kaydara FBX Binary  \x00\x1a\x00"


class Model3DError(RuntimeError):
    pass


@dataclass(frozen=True)
class Model3D:
    data: bytes
    model: str
    usage: dict


def _verify():
    # requests may default to certifi rather than Ubuntu's updated trust store.
    for key in ("UPUPA_GIGACHAT_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        if os.environ.get(key):
            return os.environ[key]
    system_bundle = "/etc/ssl/certs/ca-certificates.crt"
    return system_bundle if os.path.isfile(system_bundle) else True


@contextmanager
def _stage(name: str):
    """Report a bounded, safe diagnostic without prompts, response bodies or tokens."""
    try:
        yield
    except requests.exceptions.SSLError as exc:
        raise Model3DError(f"{name}: TLS certificate verification failed") from exc
    except requests.exceptions.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else "unknown"
        raise Model3DError(f"{name}: HTTP {status}") from exc
    except requests.exceptions.Timeout as exc:
        raise Model3DError(f"{name}: request timeout") from exc
    except requests.exceptions.RequestException as exc:
        raise Model3DError(f"{name}: {type(exc).__name__}") from exc
    except Model3DError as exc:
        raise Model3DError(f"{name}: {exc}") from exc
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise Model3DError(f"{name}: malformed API response ({type(exc).__name__})") from exc


def parse_model_id(body: dict) -> str:
    choice = body["choices"][0]
    reason = choice.get("finish_reason")
    safe_reason = reason if isinstance(reason, str) and reason in {
        "stop", "function_call", "blacklist", "length", "error", "content_filter"
    } else "unknown"
    if safe_reason in {"blacklist", "length", "error", "content_filter"}:
        raise Model3DError(f"Generation was not completed (finish_reason={safe_reason})")
    message = choice["message"]
    content = message.get("content") or ""
    if not isinstance(content, str):
        raise Model3DError("Unexpected message content type")
    match = MODEL_ID.search(content)
    if not match:
        # Never log raw provider text: it can contain prompts or secrets.
        raise Model3DError(
            f"No model identifier returned (finish_reason={safe_reason}, "
            f"content_chars={len(content)}, "
            f"function_call={bool(message.get('function_call'))}, "
            f"functions_state_id={bool(message.get('functions_state_id'))})"
        )
    return str(uuid.UUID(match.group(1)))


def _token() -> str:
    if not GIGACHAT_API_KEY:
        raise Model3DError("GigaChat is not configured")
    key = GIGACHAT_API_KEY.strip()
    authorization = key if key.lower().startswith("basic ") else "Basic " + key
    with requests.post(
        OAUTH,
        headers={"Authorization": authorization, "RqUID": str(uuid.uuid4()), "Accept": "application/json"},
        data={"scope": "GIGACHAT_API_PERS"},
        timeout=(5, 15), verify=_verify(),
    ) as response:
        response.raise_for_status()
        return response.json()["access_token"]


def _generate_sync(prompt: str) -> Model3D:
    with _stage("oauth"):
        headers = {"Authorization": "Bearer " + _token(), "Accept": "application/json"}
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "Сгенерируй 3D-модель " + prompt}],
        "function_call": "auto",
        "functions": [{"name": "text2model3d"}],
    }
    # Never retry automatically after a generation attempt: it could already
    # have consumed quota. Download only the validated provider UUID.
    with _stage("generation"):
        with requests.post(API + "/chat/completions", json=payload, headers=headers,
                           timeout=(5, 200), verify=_verify()) as response:
            response.raise_for_status()
            body = response.json()
        file_id = parse_model_id(body)
    with _stage("download"):
        with requests.get(
            API + "/files/" + file_id + "/content",
            headers={"Authorization": headers["Authorization"], "Accept": "application/fbx"},
            timeout=(5, 60), verify=_verify(), stream=True, allow_redirects=False,
        ) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise Model3DError("Unexpected model download status")
            data = bytearray()
            for chunk in response.iter_content(chunk_size=65536):
                if len(data) + len(chunk) > MAX_FILE_BYTES:
                    raise Model3DError("Model exceeds Telegram upload limit")
                data.extend(chunk)
        # Accept binary or conventional ASCII FBX; reject HTML/JSON error bodies.
        if not (data.startswith(FBX_HEADER) or bytes(data[:256]).lstrip().startswith(b"; FBX")):
            raise Model3DError("Downloaded file is not an FBX model")
    return Model3D(bytes(data), str(body.get("model") or MODEL), body.get("usage") or {})


async def generate_model(prompt: str) -> Model3D:
    prompt = prompt.strip()
    if not prompt or len(prompt) > 500:
        raise ValueError("Model prompt must contain 1–500 characters")
    return await run_ai_media_call(
        "gigachat.model3d", _generate_sync, prompt, requested_model=MODEL,
        timeout_seconds=300, queue_timeout_seconds=20,
    )
