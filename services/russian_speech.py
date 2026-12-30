"""Russian speech with whole-script failover. No automatic account creation."""

import asyncio
import logging
import os
import re
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

import requests

from infrastructure.ai import budget
from services import speech

ROOT = Path("/opt/upupa-piper")
VOICES = ("ru-RU-SvetlanaNeural", "ru-RU-DmitryNeural")
LOCAL = ("denis", "dmitri")
_LOCAL_SLOT = asyncio.Semaphore(1)


def azure(text, index):
    region = os.environ["AZURE_SPEECH_REGION"]
    if not re.fullmatch("[a-z0-9]+", region):
        raise ValueError("invalid speech region")
    ssml = f'<speak version="1.0" xml:lang="ru-RU"><voice name="{VOICES[index]}">{escape(text)}</voice></speak>'
    response = requests.post(
        f"https://{region}.tts.speech.microsoft.com/cognitiveservices/v1",
        headers={
            "Ocp-Apim-Subscription-Key": os.environ["AZURE_SPEECH_KEY"],
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-24khz-16bit-mono-pcm",
            "User-Agent": "Upupa",
        },
        data=ssml.encode(),
        timeout=(4, 25),
    )
    response.raise_for_status()
    return response.content


def piper(text, index):
    cli = os.getenv("PIPER_BIN", str(ROOT / "venv/bin/piper"))
    model = os.getenv(
        ("PIPER_VOICE_HOST", "PIPER_VOICE_EXPERT")[index],
        str(ROOT / f"ru_RU-{LOCAL[index]}-medium.onnx"),
    )
    if not Path(model).is_file():
        raise FileNotFoundError("Piper voice unavailable")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "speech.wav"
        subprocess.run(
            [cli, "-m", model, "-f", str(path)],
            input=text.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=60,
            check=True,
        )
        return path.read_bytes()


async def utterances(turns, *, local_only=False):
    providers = [("piper", piper)]
    if not local_only and os.getenv("AZURE_SPEECH_REGION") and os.getenv("AZURE_SPEECH_KEY"):
        providers.insert(0, ("azure", azure))
    for provider, fn in providers:
        try:
            audio = []
            for text, index in turns:
                async with _LOCAL_SLOT:
                    data = await asyncio.to_thread(
                        budget.call,
                        provider,
                        "speech",
                        lambda: fn(text, index),
                        reserve=len(text) if provider == "azure" else 0,
                        cap=500000,
                    )
                if data[:4] != b"RIFF" or len(data) <= 44:
                    raise ValueError("invalid WAV")
                audio.append(data)
            return provider, audio
        except Exception as exc:
            logging.warning(
                "Russian TTS provider=%s reason=%s", provider, type(exc).__name__
            )
    raise speech.SpeechSynthesisError("Russian voices unavailable")


async def synthesize(turns, *, local_only=False):
    chunks = [
        (chunk, voice)
        for text, voice in turns
        for chunk in speech.split_text_for_tts(text, 1800)
    ]
    provider, wavs = await utterances(chunks, local_only=local_only)
    mp3 = await asyncio.to_thread(speech._merge_wav_chunks_to_mp3, wavs)
    return speech.SpeechAudio(
        data=mp3, format="mp3", provider=provider, chunks=len(wavs)
    )
