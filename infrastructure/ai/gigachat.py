"""GigaChat provider adapters."""

import logging
import ssl
import time
from functools import lru_cache
from pathlib import Path
import threading
from typing import List, Optional

from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole


GIGACHAT_BASE_URL = "https://api.giga.chat/v1"


@lru_cache(maxsize=1)
def gigachat_ssl_context():
    context = ssl.create_default_context()
    context.load_verify_locations(
        cafile=str(Path(__file__).with_name("gigachat_root.pem"))
    )
    return context


def _answer(response):
    choice = response.choices[0]
    content = (choice.message.content or "").strip()
    if not content or getattr(choice, "finish_reason", None) in (
        "blacklist",
        "length",
        "content_filter",
    ):
        logging.warning("GigaChat incomplete finish=%s empty=%s",
                        getattr(choice, "finish_reason", None), not content)
        raise ValueError("Incomplete GigaChat answer")
    return GigaChatResponse(
        content,
        model_name=getattr(response, "model", None),
        usage=getattr(response, "usage", None),
    )


class GigaChatResponse:
    """Compatibility response exposing the `.text` attribute used by Upupa."""

    def __init__(self, text: str, *, model_name: str | None = None, usage=None):
        self.text = text
        self._upupa_model_name = model_name
        self._upupa_usage = usage


class GigaChatConversationWrapper:
    """Text GigaChat client with per-chat fallback and diagnostics."""

    def __init__(
        self, api_key: str, default_queue: List[str], special_queue: List[str]
    ):
        self.api_key = api_key
        self.default_queue = list(default_queue)
        self.special_queue = list(special_queue)
        self.last_used_model_name: Optional[str] = None
        self.last_used_model_by_chat: dict[str, str] = {}
        self._state_lock = threading.Lock()

    def _get_queue(self, chat_id: Optional[int]) -> List[str]:
        from core.settings import SPECIAL_CHAT_ID

        if chat_id is not None and str(chat_id) == str(SPECIAL_CHAT_ID):
            return self.special_queue
        return self.default_queue

    @staticmethod
    def _chat_key(chat_id: Optional[int]) -> Optional[str]:
        return str(chat_id) if chat_id is not None else None

    def get_last_used_model(self, chat_id: Optional[int] = None) -> Optional[str]:
        key = self._chat_key(chat_id)
        with self._state_lock:
            if key is not None and key in self.last_used_model_by_chat:
                return self.last_used_model_by_chat[key]
            if chat_id is None and self.last_used_model_name:
                return self.last_used_model_name

        queue = self._get_queue(chat_id)
        return queue[0] if queue else None

    def _remember_success(self, chat_id: Optional[int], model_name: str) -> None:
        key = self._chat_key(chat_id)
        with self._state_lock:
            self.last_used_model_name = model_name
            if key is not None:
                self.last_used_model_by_chat[key] = model_name

    def generate_content(
        self,
        prompt: str,
        *,
        chat_id=None,
        temperature: float = 0.7,
        **kwargs,
    ) -> GigaChatResponse:
        if not isinstance(prompt, str):
            raise TypeError(
                "GigaChat conversation wrapper currently accepts text prompts only"
            )

        queue = self._get_queue(chat_id)
        max_tokens = kwargs.get("max_tokens", 500)

        deadline = time.monotonic() + 30
        for model_name in queue:
            if time.monotonic() >= deadline:
                break
            try:
                payload = Chat(
                    model=model_name,
                    messages=[
                        Messages(
                            role=MessagesRole.USER,
                            content=prompt,
                        )
                    ],
                    temperature=temperature,
                    max_tokens=max_tokens,
                )

                with GigaChat(
                    credentials=self.api_key,
                    base_url=GIGACHAT_BASE_URL,
                    ssl_context=gigachat_ssl_context(),
                    max_retries=0,
                    timeout=15,
                ) as giga:
                    response = giga.chat(payload)

                answer = _answer(response)
                self._remember_success(chat_id, model_name)
                logging.info(
                    "GigaChat success chat_id=%s requested_model=%s response_model=%s",
                    chat_id,
                    model_name,
                    getattr(response, "model", None),
                )
                answer._upupa_model_name = answer._upupa_model_name or model_name
                return answer
            except Exception as exc:
                logging.warning(
                    "GigaChat model=%s reason=%s", model_name, type(exc).__name__
                )

        raise RuntimeError("All GigaChat models failed")

    def analyze_image(self, data: bytes, prompt: str, max_tokens: int):
        with GigaChat(
            credentials=self.api_key,
            base_url=GIGACHAT_BASE_URL,
            ssl_context=gigachat_ssl_context(),
            max_retries=0,
            timeout=15,
        ) as giga:
            file = giga.upload_file(
                ("image.jpg", data, "image/jpeg"), purpose="general"
            )
            try:
                for model in ("GigaChat-2-Pro", "GigaChat-2-Max"):
                    try:
                        message = Messages(
                            role=MessagesRole.USER,
                            content=prompt,
                            attachments=[file.id_],
                        )
                        return _answer(
                            giga.chat(
                                Chat(
                                    model=model,
                                    messages=[message],
                                    max_tokens=max_tokens,
                                )
                            )
                        )
                    except Exception as exc:
                        logging.warning(
                            "GigaChat vision model=%s reason=%s",
                            model,
                            type(exc).__name__,
                        )
                raise RuntimeError("All GigaChat vision models failed")
            finally:
                try:
                    giga.delete_file(file.id_)
                except Exception as exc:
                    logging.error(
                        "GigaChat image deletion failed: %s", type(exc).__name__
                    )


class GigaChatWrapper:
    """Legacy text-only wrapper retained for compatibility."""

    def __init__(
        self, api_key: str, default_queue: List[str], special_queue: List[str]
    ):
        self.api_key = api_key
        self.default_queue = default_queue
        self.special_queue = special_queue
        self.last_used_model_name: Optional[str] = None

    def _get_queue(self, chat_id: Optional[int]):
        from core.settings import SPECIAL_CHAT_ID

        if chat_id and str(chat_id) == str(SPECIAL_CHAT_ID):
            return self.special_queue
        return self.default_queue

    def generate_content(
        self,
        prompt: str,
        *,
        chat_id=None,
        temperature: float = 0.7,
        **kwargs,
    ):
        queue = self._get_queue(chat_id)

        for model_name in queue:
            try:
                with GigaChat(
                    credentials=self.api_key,
                    ssl_context=gigachat_ssl_context(),
                    max_retries=0,
                    temperature=temperature,
                    max_tokens=kwargs.get("max_tokens", 500),
                    model=model_name,
                ) as giga:
                    response = giga.chat(prompt)
                    self.last_used_model_name = model_name
                    return GigaChatResponse(
                        response.choices[0].message.content,
                        model_name=getattr(response, "model", None) or model_name,
                        usage=getattr(response, "usage", None),
                    )
            except Exception as exc:
                logging.error("GigaChat error [%s]: %s", model_name, type(exc).__name__)
                continue

        raise RuntimeError("All GigaChat models failed")
