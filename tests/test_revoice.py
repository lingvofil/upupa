import asyncio
import json
from types import SimpleNamespace

import httpx
import pytest

from services.elevenlabs import (
    ElevenLabsAuthenticationError,
    ElevenLabsAuthorizationError,
    ElevenLabsClient,
    ElevenLabsInvalidResponseError,
    ElevenLabsNoVoicesError,
    ElevenLabsQuotaError,
    ElevenLabsTemporaryError,
    ElevenLabsTimeoutError,
    ElevenLabsVoice,
)
import services.revoice as revoice


@pytest.fixture(autouse=True)
def reset_revoice_update_guards():
    revoice._inflight_updates.clear()
    revoice._recent_updates.clear()
    revoice._recent_update_order.clear()
    revoice.chat_settings.pop("-100123", None)
    yield
    revoice._inflight_updates.clear()
    revoice._recent_updates.clear()
    revoice._recent_update_order.clear()
    revoice.chat_settings.pop("-100123", None)


class FakeMessage:
    def __init__(self, text="переозвучь", *, reply_to_message=None, message_id=500):
        self.text = text
        self.reply_to_message = reply_to_message
        self.message_id = message_id
        self.chat = SimpleNamespace(id=-100123)
        self.from_user = SimpleNamespace(id=42)
        self.replies = []

    async def reply(self, text):
        self.replies.append(text)


class FakeBot:
    def __init__(self):
        self.sent_voices = []

    async def send_voice(self, **kwargs):
        self.sent_voices.append(kwargs)


class FakeElevenLabsClient:
    def __init__(self):
        self.cleanup_calls = 0
        self.random_calls = 0
        self.design_calls = []
        self.create_calls = []
        self.change_calls = []
        self.delete_calls = []
        self.raise_on_change = None

    async def ensure_stale_temporary_voice_cleanup(self):
        self.cleanup_calls += 1

    async def choose_random_voice(self):
        self.random_calls += 1
        return ElevenLabsVoice("random-voice", "Random")

    async def design_voice(self, description):
        self.design_calls.append(description)
        return ["generated-a", "generated-b"]

    async def create_temporary_voice(self, **kwargs):
        self.create_calls.append(kwargs)
        return "tmp-voice"

    async def voice_change(self, voice_id, audio_bytes):
        self.change_calls.append((voice_id, audio_bytes))
        if self.raise_on_change is not None:
            raise self.raise_on_change
        return b"changed-audio"

    async def delete_voice(self, voice_id):
        self.delete_calls.append(voice_id)


def voice_reply(*, duration=10, message_id=400):
    return SimpleNamespace(
        voice=SimpleNamespace(file_id="voice-file", duration=duration),
        message_id=message_id,
    )


def non_voice_reply():
    return SimpleNamespace(
        voice=None,
        audio=SimpleNamespace(file_id="audio-file"),
        message_id=401,
    )


def test_recognizes_revoice_command():
    assert revoice.parse_revoice_command("переозвучь") == ""
    assert revoice.parse_revoice_command(" ПЕРЕОЗВУЧЬ ") == ""
    assert revoice.parse_revoice_command("переозвучься") is None
    assert revoice.parse_revoice_command("тут переозвучь") is None


def test_revoice_without_parameters_is_random_mode():
    assert revoice.parse_revoice_command("переозвучь") == ""


def test_extracts_custom_prompt():
    assert (
        revoice.parse_revoice_command("переозвучь голосом старой ведьмы")
        == "голосом старой ведьмы"
    )


def test_command_without_reply_gets_short_hint():
    message = FakeMessage(reply_to_message=None)
    asyncio.run(revoice.handle_revoice_command(message, FakeBot(), client=FakeElevenLabsClient()))
    assert message.replies == [
        "Ответь командой «переозвучь» на голосовое сообщение."
    ]


def test_reply_to_non_voice_is_rejected():
    message = FakeMessage(reply_to_message=non_voice_reply())
    asyncio.run(revoice.handle_revoice_command(message, FakeBot(), client=FakeElevenLabsClient()))
    assert message.replies == [
        "Переозвучивать пока умею только голосовые сообщения."
    ]


def test_reply_to_voice_returns_voice_reply_to_original(monkeypatch):
    async def fake_download(_bot, _file_id):
        return b"source-audio"

    monkeypatch.setattr(revoice, "download_telegram_bytes", fake_download)
    client = FakeElevenLabsClient()
    bot = FakeBot()
    message = FakeMessage(reply_to_message=voice_reply(duration=10, message_id=321))

    asyncio.run(revoice.handle_revoice_command(message, bot, client=client))

    assert not message.replies
    assert len(bot.sent_voices) == 1
    assert bot.sent_voices[0]["reply_to_message_id"] == 321


def test_voice_at_most_30_seconds_is_not_trimmed(monkeypatch):
    async def fake_download(_bot, _file_id):
        return b"source-audio"

    async def fail_trim(*_args, **_kwargs):
        raise AssertionError("trim should not run")

    monkeypatch.setattr(revoice, "download_telegram_bytes", fake_download)
    monkeypatch.setattr(revoice, "trim_voice_to_seconds", fail_trim)

    client = FakeElevenLabsClient()
    message = FakeMessage(reply_to_message=voice_reply(duration=30))
    asyncio.run(revoice.handle_revoice_command(message, FakeBot(), client=client))

    assert client.change_calls == [("random-voice", b"source-audio")]


def test_voice_over_30_seconds_is_trimmed_before_api(monkeypatch):
    events = []

    async def fake_download(_bot, _file_id):
        events.append("download")
        return b"source-audio"

    async def fake_trim(audio_bytes, *, max_seconds):
        events.append(("trim", audio_bytes, max_seconds))
        return b"trimmed-audio"

    monkeypatch.setattr(revoice, "download_telegram_bytes", fake_download)
    monkeypatch.setattr(revoice, "trim_voice_to_seconds", fake_trim)

    client = FakeElevenLabsClient()
    message = FakeMessage(reply_to_message=voice_reply(duration=75))
    asyncio.run(revoice.handle_revoice_command(message, FakeBot(), client=client))

    assert events == [
        "download",
        ("trim", b"source-audio", 30),
    ]
    assert client.change_calls == [("random-voice", b"trimmed-audio")]


def test_random_voice_flow_never_designs_voice(monkeypatch):
    async def fake_download(_bot, _file_id):
        return b"source-audio"

    monkeypatch.setattr(revoice, "download_telegram_bytes", fake_download)
    client = FakeElevenLabsClient()

    asyncio.run(
        revoice.handle_revoice_command(
            FakeMessage(reply_to_message=voice_reply()),
            FakeBot(),
            client=client,
        )
    )

    assert client.cleanup_calls == 0
    assert client.random_calls == 1
    assert client.design_calls == []
    assert client.create_calls == []
    assert client.change_calls == [("random-voice", b"source-audio")]
    assert client.delete_calls == []


def test_custom_prompt_points_to_settings_without_api_call(monkeypatch):
    async def fail_download(*_args, **_kwargs):
        raise AssertionError("custom prompt must not download or call ElevenLabs")

    monkeypatch.setattr(revoice, "download_telegram_bytes", fail_download)
    client = FakeElevenLabsClient()
    message = FakeMessage(
        text="переозвучь голосом пьяного гоблина",
        reply_to_message=voice_reply(),
    )

    asyncio.run(revoice.handle_revoice_command(message, FakeBot(), client=client))

    assert message.replies == [
        "Голос по описанию через API недоступен на бесплатном ElevenLabs. "
        "Выбери голос: «упупа настройки» → «🎙 Переозвучка»."
    ]
    assert client.random_calls == 0
    assert client.change_calls == []


def test_fixed_voice_from_chat_settings_is_used(monkeypatch):
    async def fake_download(_bot, _file_id):
        return b"source-audio"

    monkeypatch.setattr(revoice, "download_telegram_bytes", fake_download)
    revoice.chat_settings["-100123"] = {
        "revoice_voice_id": "fixed-voice",
        "revoice_voice_name": "Bella",
    }
    client = FakeElevenLabsClient()

    asyncio.run(
        revoice.handle_revoice_command(
            FakeMessage(reply_to_message=voice_reply()),
            FakeBot(),
            client=client,
        )
    )

    assert client.random_calls == 0
    assert client.change_calls == [("fixed-voice", b"source-audio")]


def test_missing_api_key_does_not_crash_bot(monkeypatch):
    monkeypatch.setattr(revoice, "ELEVENLABS_API_KEY", None)
    message = FakeMessage(reply_to_message=voice_reply())

    asyncio.run(revoice.handle_revoice_command(message, FakeBot()))

    assert message.replies == ["Переозвучка сейчас недоступна."]


@pytest.mark.parametrize(
    ("status_code", "expected_error"),
    [
        (401, ElevenLabsAuthenticationError),
        (402, ElevenLabsQuotaError),
        (403, ElevenLabsAuthorizationError),
        (429, ElevenLabsQuotaError),
        (503, ElevenLabsTemporaryError),
    ],
)
def test_http_status_errors_are_mapped(status_code, expected_error):
    def handler(request):
        return httpx.Response(status_code, request=request, json={"detail": "error"})

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = ElevenLabsClient("fake-key", http_client=http_client)
            with pytest.raises(expected_error):
                await client.get_available_voices(force_refresh=True)

    asyncio.run(scenario())


@pytest.mark.parametrize("content_type", ["audio/pcm", "application/json"])
def test_elevenlabs_text_to_speech_requests_pcm_and_rejects_json(content_type):
    def handler(request):
        assert request.method == "POST"
        assert request.url.path == "/v1/text-to-speech/voice-one"
        assert request.url.params["output_format"] == "pcm_24000"
        assert json.loads(request.content) == {
            "text": "Проверка голоса", "model_id": "eleven_multilingual_v2",
        }
        return httpx.Response(200, content=b"\x01\x00", headers={"content-type": content_type})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = ElevenLabsClient("fake-key", http_client=http)
            if content_type == "audio/pcm":
                assert await client.text_to_speech("voice-one", "Проверка голоса") == b"\x01\x00"
            else:
                with pytest.raises(ElevenLabsInvalidResponseError):
                    await client.text_to_speech("voice-one", "Проверка голоса")

    asyncio.run(run())


def test_http_403_preserves_safe_provider_metadata(caplog):
    def handler(request):
        return httpx.Response(
            403,
            request=request,
            json={
                "detail": {
                    "type": "authorization_error",
                    "code": "insufficient_permissions",
                    "status": "missing_permissions",
                    "message": "sensitive-provider-message",
                    "request_id": "req_test_403",
                }
            },
        )

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = ElevenLabsClient("fake-key", http_client=http_client)
            with pytest.raises(ElevenLabsAuthorizationError) as error:
                await client.get_available_voices(force_refresh=True)

            assert error.value.status_code == 403
            assert error.value.provider_code == "insufficient_permissions"
            assert error.value.provider_status == "missing_permissions"
            assert error.value.request_id == "req_test_403"

    asyncio.run(scenario())

    assert "provider_code=insufficient_permissions" in caplog.text
    assert "sensitive-provider-message" not in caplog.text


def test_http_timeout_is_mapped():
    def handler(request):
        raise httpx.ReadTimeout("timeout", request=request)

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = ElevenLabsClient("fake-key", http_client=http_client)
            with pytest.raises(ElevenLabsTimeoutError):
                await client.get_available_voices(force_refresh=True)

    asyncio.run(scenario())


def test_no_available_random_voices_is_reported():
    def handler(request):
        return httpx.Response(
            200,
            request=request,
            json={"voices": [], "has_more": False, "next_page_token": None},
        )

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = ElevenLabsClient("fake-key", http_client=http_client)
            with pytest.raises(ElevenLabsNoVoicesError):
                await client.choose_random_voice()

    asyncio.run(scenario())


def test_random_voice_avoids_immediate_repeat_when_possible():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(
            200,
            request=request,
            json={
                "voices": [
                    {"voice_id": "a", "name": "A"},
                    {"voice_id": "b", "name": "B"},
                ],
                "has_more": False,
                "next_page_token": None,
            },
        )

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler),
        ) as http_client:
            client = ElevenLabsClient("fake-key", http_client=http_client)
            first = await client.choose_random_voice()
            second = await client.choose_random_voice()
            assert first.voice_id != second.voice_id
            assert len(calls) == 1

    asyncio.run(scenario())


def test_available_voices_only_personal_and_skip_premade():
    import httpx

    seen_params = []

    def handler(request):
        seen_params.append(dict(request.url.params))
        return httpx.Response(200, json={"has_more": False, "voices": [
            {"voice_id": "mine", "name": "Шиз", "category": "generated"},
            {"voice_id": "stock", "name": "Bella", "category": "premade"},
        ]})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = ElevenLabsClient("key", http_client=http)
            return await client.get_available_voices()

    voices = asyncio.run(run())
    assert [v.voice_id for v in voices] == ["mine"]
    assert seen_params[0]["voice_type"] == "personal"


@pytest.mark.parametrize("status, content_type, body", [
    (302, "text/html", b"<html>" + b"x"*229),
    (200, "text/html; charset=UTF-8", b"<html>not audio</html>"),
    (200, "audio/mpeg", b"ID3" + bytes(900)),
    (200, "application/octet-stream", b""),
    (206, "audio/mpeg", b"short"),
])
def test_voice_change_rejects_redirects_and_invalid_audio(status, content_type, body):
    from services.elevenlabs import ElevenLabsRegionError

    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(status, content=body, headers={
            "content-type": content_type, "location": "https://geo-restriction.elevenlabs.io/",
        })

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=True) as http:
            client = ElevenLabsClient("fake-key", http_client=http)
            with pytest.raises(ElevenLabsRegionError if status == 302 else ElevenLabsInvalidResponseError):
                await client.voice_change("voice", b"source")
        assert len(requests) == 1

    asyncio.run(run())


def test_voice_change_returns_valid_mp3():
    frame = bytes.fromhex("fffb9064") + bytes(413)
    audio = b"ID3" + bytes(7) + frame * 2

    async def run():
        transport = httpx.MockTransport(lambda req: httpx.Response(
            200, content=audio, headers={"content-type": "audio/mpeg; charset=binary"}
        ))
        async with httpx.AsyncClient(transport=transport) as http:
            client = ElevenLabsClient("fake-key", http_client=http)
            assert await client.voice_change("voice", b"source") == audio

    asyncio.run(run())


@pytest.mark.parametrize("selection", ["random", "fixed-voice"])
def test_geo_redirect_sends_one_piper_voice_without_notice(monkeypatch, selection):
    from unittest.mock import AsyncMock, Mock
    from infrastructure.ai import media_routes
    from services import russian_speech

    bot = FakeBot()
    message = FakeMessage(reply_to_message=voice_reply())
    config = {"revoice_voice_id": selection}
    revoice.chat_settings["-100123"] = config.copy()
    monkeypatch.setattr(revoice, "download_telegram_bytes", AsyncMock(return_value=b"source"))
    transcript = Mock(return_value="Добрый день")
    synth = AsyncMock(return_value=SimpleNamespace(data=b"piper mp3"))
    monkeypatch.setattr(media_routes, "transcribe", transcript)
    monkeypatch.setattr(russian_speech, "synthesize", synth)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(302, content=b"<html>" + b"x"*229,
                              headers={"location": "https://geo-restriction.elevenlabs.io/"})

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            client = ElevenLabsClient("fake-key", http_client=http)
            await revoice.handle_revoice_command(message, bot, client=client)
            with pytest.raises(revoice.ElevenLabsRegionError):
                await client.voice_change("voice", b"test")
    asyncio.run(run())
    assert len(paths) == 1
    assert message.replies == []
    assert len(bot.sent_voices) == 1
    assert bot.sent_voices[0]["reply_to_message_id"] == 400
    assert bot.sent_voices[0]["voice"].data == b"piper mp3"
    transcript.assert_called_once_with(b"source", feature="revoice")
    assert synth.await_args.args[0][0][0] == "Добрый день"
    assert synth.await_args.kwargs["local_only"]
    assert revoice.chat_settings["-100123"] == config


def test_empty_transcript_is_not_sent(monkeypatch):
    from unittest.mock import AsyncMock
    from infrastructure.ai import media_routes
    client = FakeElevenLabsClient()
    client.raise_on_change = revoice.ElevenLabsRegionError("blocked")
    monkeypatch.setattr(revoice, "download_telegram_bytes", AsyncMock(return_value=b"source"))
    monkeypatch.setattr(media_routes, "transcribe", lambda *a, **k: "...")
    message = FakeMessage(reply_to_message=voice_reply())
    bot = FakeBot()
    asyncio.run(revoice.handle_revoice_command(message, bot, client=client))
    assert not bot.sent_voices
    assert len(message.replies) == 1
