"""Bounded multimodal routes. Only inline media, no user-supplied URLs."""

import base64
import io
import logging
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import requests
from PIL import Image, ImageOps

from core import settings
from infrastructure.ai import budget, clients, routing
from infrastructure.ai.execution import TokenTrackedText, run_ai_media_call_sync


def _gemma(data, mime, prompt):
    if not settings.OPENROUTER_API_KEY or len(data) > 16 * 1024 * 1024:
        raise budget.Unavailable("Gemma input")
    kind = "video_url" if mime.startswith("video/") else "image_url"
    uri = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
    payload = {
        "model": routing.GEMMA,
        "max_tokens": 1024,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": kind, kind: {"url": uri}},
                ],
            }
        ],
    }
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={"Authorization": "Bearer " + settings.OPENROUTER_API_KEY},
        json=payload,
        timeout=(4, 35),
    )
    response.raise_for_status()
    result = response.json()
    return TokenTrackedText(
        result["choices"][0]["message"]["content"],
        model_name=routing.GEMMA,
        usage=result.get("usage"),
    )


def _frames(data):
    # Decode at most the first minute. Limit protocols and downscale before tiling.
    with TemporaryDirectory() as folder:
        src = Path(folder) / "input"
        src.write_bytes(data)
        output = Path(folder) / "frames.jpg"
        subprocess.run(
            [
                "ffmpeg",
                "-nostdin",
                "-loglevel",
                "error",
                "-protocol_whitelist",
                "file",
                "-format_whitelist",
                "mov,matroska,webm,gif,avi",
                "-threads",
                "1",
                "-t",
                "60",
                "-i",
                str(src),
                "-vf",
                "fps=2:start_time=0:round=up,scale=400:300:force_original_aspect_ratio=decrease,pad=400:300:(ow-iw)/2:(oh-ih)/2,tile=3x3",
                "-frames:v",
                "1",
                str(output),
            ],
            timeout=15,
            check=True,
            stderr=subprocess.DEVNULL,
        )
        return output.read_bytes()


def _vision(data, prompt, max_tokens=384):
    return budget.call(
        "groq/qwen",
        "vision",
        lambda: clients.groq_ai.analyze_image(data, prompt, max_tokens=max_tokens),
        reserve=3000 + len(prompt),
        cap=200000,
        calls=100,
    )


def _ocr(data):
    key = os.getenv("OCR_SPACE_KEY")
    if not key or len(data) > 1024 * 1024:
        raise budget.Unavailable("OCR")
    response = requests.post(
        "https://api.ocr.space/parse/image",
        headers={"apikey": key},
        files={"file": ("image.jpg", data, "image/jpeg")},
        data={"language": "rus"},
        timeout=(4, 15),
    )
    response.raise_for_status()
    return response.json()["ParsedResults"][0]["ParsedText"]


def transcribe(data, mime="audio/ogg", *, feature="audio"):
    """Return only the transcript, without sending it to a dialogue model."""
    try:
        transcript = budget.call(
            "whisper",
            feature,
            lambda: clients.groq_ai.transcribe_audio(
                data, "audio.mp3" if mime == "audio/mpeg" else "audio.ogg"
            ),
            calls=100,
        )
    except Exception:
        transcript = budget.call(
            "cf/whisper",
            feature,
            lambda: run_ai_media_call_sync(
                "cloudflare.whisper",
                lambda: routing.cloud("@cf/openai/whisper", data, binary=True)["text"],
            ),
            reserve=100,
            cap=9000,
        )
    return transcript.strip()


def _cloud_vision(data, prompt, max_tokens):
    # Reserve for the image without charging its entire base64 transport as text.
    options = routing.cloud_budget(prompt, max_tokens, "vision")
    options["reserve"] += 85
    content = [
        {"type": "text", "text": prompt},
        {
            "type": "image_url",
            "image_url": {
                "url": "data:image/jpeg;base64,"
                + base64.b64encode(data).decode("ascii"),
            },
        },
    ]
    return budget.call(
        "cf/vision",
        "vision",
        lambda: run_ai_media_call_sync(
            "cloudflare.vision", routing.cloud_text, content, max_tokens, 0.7
        ),
        **options,
    )


# The generic caption instruction triggers a refusal from both vision models.
GIGACHAT_CAPTION = (
    "Придумай одну короткую ироничную подпись к этой картинке на русском языке. "
    "Обыграй видимую деталь, без оскорблений. Не больше пяти слов. "
    "Верни только подпись без кавычек."
)


def analyze(data, mime, prompt, *, caption=False):
    mime = mime.lower().split(";")[0]
    if mime.startswith("audio/"):
        transcript = transcribe(data, mime)
        return routing.generate(
            f"{prompt}\nТекст аудио:\n{transcript}", feature="voice"
        )
    if mime.startswith("video/") or mime == "image/gif":
        try:
            return budget.call(
                "openrouter",
                "video",
                lambda: run_ai_media_call_sync(
                    "openrouter.video", _gemma, data, mime, prompt
                ),
                calls=50,
            )
        except Exception:
            return _vision(
                _frames(data),
                "На коллаже кадры начала видео по порядку, без звука. " + prompt,
            )
    if not mime.startswith("image/"):
        raise ValueError("unsupported media type")
    with Image.open(io.BytesIO(data)) as img:
        edge = 640 if caption else 1280
        img.thumbnail((edge, edge))
        buf = io.BytesIO()
        ImageOps.exif_transpose(img).convert("RGB").save(buf, "JPEG", quality=90)
        data = buf.getvalue()
    if os.getenv("OCR_SPACE_KEY") and any(
        word in prompt.lower()
        for word in ("прочитай", "распознай текст", "перепиши текст")
    ):
        try:
            return budget.call(
                "ocr",
                "ocr",
                lambda: run_ai_media_call_sync("ocr.read", _ocr, data),
                calls=500,
            )
        except Exception:
            logging.info("OCR unavailable, trying vision")
    limit = 160 if caption else 384
    try:
        return _vision(data, prompt, limit)
    except Exception as exc:
        logging.warning("Vision Groq failed: %s", type(exc).__name__)
    try:
        return budget.call(
            "openrouter",
            "vision",
            lambda: run_ai_media_call_sync(
                "openrouter.vision", _gemma, data, "image/jpeg", prompt
            ),
            calls=50,
        )
    except Exception as exc:
        logging.warning("Vision OpenRouter failed: %s", type(exc).__name__)
    try:
        return _cloud_vision(data, prompt, limit)
    except Exception:
        if not settings.GIGACHAT_API_KEY:
            raise
    return budget.call(
        "gigachat/vision",
        "vision",
        lambda: clients.gigachat_model.analyze_image(
            data, GIGACHAT_CAPTION if caption else prompt, limit
        ),
    ).text
