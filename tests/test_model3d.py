import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from features import model3d
from infrastructure.ai import gigachat_3d


def test_model_command():
    assert model3d.model_prompt("модель жаба в броне") == "жаба в броне"
    assert model3d.model_prompt("Упупа, модель шар") == "шар"
    assert model3d.model_prompt("модель") == ""
    assert model3d.model_prompt("какая модель") is None
    assert model3d.model_prompt("моделька") is None


def test_parse_provider_result():
    file_id = "e10675c7-4128-4dbf-9f68-b10876ac1951"
    response = {"choices": [{"finish_reason": "stop", "message": {
        "content": f'<div data-model-id="{file_id}" fuse="true"/> Готово',
    }}]}
    assert gigachat_3d.parse_model_id(response) == file_id
    response["choices"][0]["finish_reason"] = "blacklist"
    with pytest.raises(gigachat_3d.Model3DError):
        gigachat_3d.parse_model_id(response)


def test_native_delivery(monkeypatch):
    file = gigachat_3d.Model3D(gigachat_3d.FBX_HEADER + b"example", "GigaChat-2", {})
    monkeypatch.setattr(model3d, "generate_model", AsyncMock(return_value=file))
    status = SimpleNamespace(delete=AsyncMock(), edit_text=AsyncMock())
    message = SimpleNamespace(chat=SimpleNamespace(id=123), from_user=SimpleNamespace(id=1),
                              reply=AsyncMock(return_value=status), reply_document=AsyncMock())
    asyncio.run(model3d.send_model(message, "жаба"))
    message.reply_document.assert_awaited_once()
    assert message.reply_document.call_args.args[0].filename == "upupa-model.fbx"
    status.delete.assert_awaited_once()


def test_download_contract(monkeypatch):
    uid = "e10675c7-4128-4dbf-9f68-b10876ac1951"
    data = gigachat_3d.FBX_HEADER + b"example"
    class Response:
        status_code = 200
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def raise_for_status(self): pass
        def json(self):
            return {"choices": [{"finish_reason": "stop", "message": {
                "content": f'<div data-model-id="{uid}"/>'}}], "usage": {"total_tokens": 10}}
        def iter_content(self, chunk_size): return iter([data])
    monkeypatch.setattr(gigachat_3d, "_token", lambda: "test")
    def post(url, **kwargs):
        assert kwargs["json"]["functions"] == [{"name": "text2model3d"}]
        assert kwargs["json"]["model"] == gigachat_3d.MODEL
        return Response()
    def get(url, **kwargs):
        assert url.endswith(f"/files/{uid}/content")
        assert kwargs["stream"]
        assert kwargs["headers"]["Accept"] == "application/fbx"
        return Response()
    monkeypatch.setattr(gigachat_3d.requests, "post", post)
    monkeypatch.setattr(gigachat_3d.requests, "get", get)
    result = gigachat_3d._generate_sync("шар")
    assert result.data == data
    assert result.usage["total_tokens"] == 10


def test_tls_error_reports_oauth_stage(monkeypatch):
    def fail():
        raise gigachat_3d.requests.exceptions.SSLError("private transport detail")
    monkeypatch.setattr(gigachat_3d, "_token", fail)
    with pytest.raises(gigachat_3d.Model3DError, match="oauth: TLS certificate verification failed") as info:
        gigachat_3d._generate_sync("шар")
    assert "private transport detail" not in str(info.value)


def test_ca_override_and_system_bundle(monkeypatch):
    for key in ("UPUPA_GIGACHAT_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(gigachat_3d.os.path, "isfile", lambda path: True)
    assert gigachat_3d._verify() == "/etc/ssl/certs/ca-certificates.crt"
    monkeypatch.setenv("UPUPA_GIGACHAT_CA_BUNDLE", "/trusted/custom.pem")
    assert gigachat_3d._verify() == "/trusted/custom.pem"


def test_http_error_without_response_body():
    response = gigachat_3d.requests.Response()
    response.status_code = 403
    with pytest.raises(gigachat_3d.Model3DError, match="download: HTTP 403"):
        with gigachat_3d._stage("download"):
            raise gigachat_3d.requests.exceptions.HTTPError("private response", response=response)
