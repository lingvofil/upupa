"""Reusable text-to-speech pipeline.

This module deliberately does *not* know about Upupa's distortion effect.  It
turns plain text into clean speech and can therefore be reused by features
that need normal audio (Radio Upupa) and by callers that apply their own
post-processing afterwards (``упупа скажи``).
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import wave
from dataclasses import dataclass
from io import BytesIO

from pydub import AudioSegment

from core.settings import GEMINI_KEYS_POOL, GROQ_TTS_MODEL, TTS_MODELS_QUEUE
from infrastructure.ai.clients import LazyResource, gemini_client, groq_ai
from infrastructure.ai.gemini import GeminiModel, ModelFallbackWrapper


AVAILABLE_GEMINI_VOICES = [
    "Zephyr", "Puck", "Charon", "Kore", "Fenrir", "Leda", "Orus", "Aoede",
    "Callirrhoe", "Autonoe", "Enceladus", "Iapetus", "Umbriel", "Algieba",
    "Despina", "Erinome", "Algenib", "Rasalgethi", "Laomedeia", "Achernar",
    "Alnilam", "Schedar", "Gacrux", "Pulcherrima", "Achird", "Zubenelgenubi",
    "Vindemiatrix", "Sadachbia", "Sadaltager", "Sulafat",
]

GROQ_TTS_VOICES = ["autumn", "diana", "hannah", "austin", "daniel", "troy"]

# Gemini 2.5 Flash/Pro TTS currently accept 8192 input tokens.  We use a much
# smaller character cap so long Russian scripts are split well before either
# the input or generated-audio token limit becomes relevant.
GEMINI_SAFE_CHUNK_CHARS = 3000

# Groq documents a hard 200-character limit for Orpheus input.  Keep a little
# room for punctuation/normalization changes.
GROQ_SAFE_CHUNK_CHARS = 190


@dataclass(frozen=True)
class SpeechAudio:
    data: bytes
    format: str
    provider: str
    chunks: int


class SpeechSynthesisError(RuntimeError):
    pass


def _build_gemini_tts_pool() -> ModelFallbackWrapper:
    return ModelFallbackWrapper(
        list(TTS_MODELS_QUEUE), list(TTS_MODELS_QUEUE), keys_pool=GEMINI_KEYS_POOL,
    )


gemini_tts_pool = LazyResource("gemini_tts_pool", _build_gemini_tts_pool)


def _extract_gemini_wav(response) -> bytes:
    candidates = getattr(response, "candidates", None)
    if not candidates:
        raise SpeechSynthesisError("Gemini TTS returned no candidates")
    content = getattr(candidates[0], "content", None)
    for part in getattr(content, "parts", None) or ():
        inline_data = getattr(part, "inline_data", None)
        if inline_data and getattr(inline_data, "data", None):
            return _pcm_to_wav_bytes(inline_data.data)
    raise SpeechSynthesisError("Gemini TTS returned no inline audio")


def generate_pooled_gemini_wav(text: str, speech_config: dict) -> bytes:
    """Generate one audio chunk with the common pool used by radio and video."""
    response = gemini_tts_pool.generate_content(
        text,
        generation_config={"response_modalities": ["AUDIO"], "speech_config": speech_config},
        require_text=False,
    )
    return _extract_gemini_wav(response)


async def synthesize_pooled_gemini_wav(text: str, *, voice_name: str) -> bytes:
    speech_config = {"voice_config": {"prebuilt_voice_config": {"voice_name": voice_name}}}
    try:
        return await asyncio.to_thread(generate_pooled_gemini_wav, text, speech_config)
    except Exception as exc:
        raise SpeechSynthesisError("Pooled Gemini TTS failed") from exc


def split_text_for_tts(text: str, max_chars: int) -> list[str]:
    """Split text on sentence/word boundaries without exceeding ``max_chars``."""
    normalized = re.sub(r"\s+", " ", text or "").strip()
    if not normalized:
        return []
    if max_chars < 20:
        raise ValueError("max_chars is too small for TTS chunking")

    sentences = re.split(r"(?<=[.!?…])\s+", normalized)
    chunks: list[str] = []
    current = ""

    def flush_current() -> None:
        nonlocal current
        if current:
            chunks.append(current.strip())
            current = ""

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        if len(sentence) <= max_chars:
            candidate = f"{current} {sentence}".strip()
            if len(candidate) <= max_chars:
                current = candidate
            else:
                flush_current()
                current = sentence
            continue

        flush_current()
        words = sentence.split()
        part = ""
        for word in words:
            if len(word) > max_chars:
                if part:
                    chunks.append(part)
                    part = ""
                for start in range(0, len(word), max_chars):
                    chunks.append(word[start:start + max_chars])
                continue

            candidate = f"{part} {word}".strip()
            if len(candidate) <= max_chars:
                part = candidate
            else:
                if part:
                    chunks.append(part)
                part = word
        if part:
            current = part

    flush_current()
    return chunks


def _contains_cyrillic(text: str) -> bool:
    return bool(re.search(r"[А-Яа-яЁё]", text or ""))


def _pcm_to_wav_bytes(pcm: bytes, sample_rate: int = 24000) -> bytes:
    buffer = BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm)
    return buffer.getvalue()


def _merge_wav_chunks_to_mp3(wav_chunks: list[bytes]) -> bytes:
    if not wav_chunks:
        raise SpeechSynthesisError("TTS returned no audio chunks")

    combined = AudioSegment.empty()
    for chunk in wav_chunks:
        combined += AudioSegment.from_file(BytesIO(chunk), format="wav")

    logging.info(
        "[speech][merge] chunks=%s actual_duration_seconds=%.1f",
        len(wav_chunks),
        len(combined) / 1000,
    )
    output = BytesIO()
    combined.export(output, format="mp3", bitrate="128k")
    return output.getvalue()


def _gemini_tts_sync(text: str, voice_name: str, *, attempts: int = 3) -> tuple[bytes, str]:
    generation_config = {
        "response_modalities": ["AUDIO"],
        "speech_config": {
            "voice_config": {
                "prebuilt_voice_config": {"voice_name": voice_name}
            }
        },
    }

    last_error: Exception | None = None
    for model_name in TTS_MODELS_QUEUE:
        tts_model = GeminiModel(gemini_client, model_name)
        for attempt in range(attempts):
            try:
                logging.info(
                    "[speech][tts] Gemini model=%s voice=%s attempt=%s",
                    model_name,
                    voice_name,
                    attempt + 1,
                )
                response = tts_model.generate_content(text, generation_config=generation_config)
                return _extract_gemini_wav(response), model_name
            except Exception as exc:  # provider errors vary by google SDK version
                last_error = exc
                text_error = str(exc)
                code = getattr(exc, "code", None)
                is_quota = code == 429 or "429" in text_error or "RESOURCE_EXHAUSTED" in text_error.upper()
                is_missing = code == 404 or "404" in text_error

                if is_missing:
                    logging.warning("[speech][tts] Gemini model %s is unavailable: %s", model_name, exc)
                    break
                if is_quota and attempt < attempts - 1:
                    delay = 15 * (attempt + 1) + random.uniform(1, 5)
                    logging.warning(
                        "[speech][tts] Gemini quota for %s; retrying after %.1fs",
                        model_name,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                if attempt < attempts - 1 and not is_quota:
                    time.sleep(5)
                    continue
                logging.warning("[speech][tts] Gemini model %s failed: %s", model_name, exc)
                break

    raise SpeechSynthesisError(f"Gemini TTS failed: {last_error}")


async def synthesize_gemini_wav(text: str, *, voice_name: str, attempts: int = 3) -> bytes:
    """Use the bot's standard Gemini TTS queue with an explicit voice."""
    wav_bytes, _model_name = await asyncio.to_thread(_gemini_tts_sync, text, voice_name, attempts=attempts)
    return wav_bytes


async def _synthesize_gemini_chunk(text: str, voice_name: str) -> bytes:
    return await synthesize_gemini_wav(text, voice_name=voice_name)


def _groq_tts_sync(text: str, voice_name: str) -> bytes:
    client = groq_ai.client
    if not client:
        raise SpeechSynthesisError("Groq client is not initialized")

    response = client.audio.speech.create(
        model=GROQ_TTS_MODEL,
        input=text,
        voice=voice_name,
        response_format="wav",
    )
    data = response.read()
    if not data:
        raise SpeechSynthesisError("Groq TTS returned empty audio")
    return data


async def _synthesize_groq_chunk(text: str, voice_name: str) -> bytes:
    return await asyncio.to_thread(_groq_tts_sync, text, voice_name)


async def synthesize_speech(
    text: str,
    *,
    provider_order: tuple[str, ...] = ("gemini", "groq"),
    allow_groq_for_cyrillic: bool = False,
) -> SpeechAudio:
    """Synthesize clean speech and return one MP3 suitable for Telegram voice.

    A provider is retried as a whole: if any chunk fails, partial audio is
    discarded and the next provider starts from the full script.  Groq's
    currently configured Orpheus model is English-only; callers must opt in to
    using it for Cyrillic text (the legacy ``упупа скажи`` path does so to keep
    its historical behavior, Radio Upupa does not).
    """
    if not (text or "").strip():
        raise SpeechSynthesisError("Cannot synthesize empty text")

    from infrastructure.ai.routing import enabled
    if enabled() and _contains_cyrillic(text):
        from services.russian_speech import synthesize
        return await synthesize([(text, 0)])

    errors: list[str] = []
    gemini_voice = random.choice(AVAILABLE_GEMINI_VOICES)
    groq_voice = random.choice(GROQ_TTS_VOICES)

    for provider in provider_order:
        try:
            if provider == "gemini":
                chunks = split_text_for_tts(text, GEMINI_SAFE_CHUNK_CHARS)
                wav_chunks = []
                for index, chunk in enumerate(chunks, 1):
                    logging.info("[speech][tts] provider=gemini chunk=%s/%s chars=%s", index, len(chunks), len(chunk))
                    wav_chunks.append(await _synthesize_gemini_chunk(chunk, gemini_voice))
            elif provider == "groq":
                if _contains_cyrillic(text) and not allow_groq_for_cyrillic:
                    raise SpeechSynthesisError("Groq Orpheus is English-only for the configured model")
                chunks = split_text_for_tts(text, GROQ_SAFE_CHUNK_CHARS)
                wav_chunks = []
                for index, chunk in enumerate(chunks, 1):
                    logging.info("[speech][tts] provider=groq chunk=%s/%s chars=%s", index, len(chunks), len(chunk))
                    wav_chunks.append(await _synthesize_groq_chunk(chunk, groq_voice))
            else:
                raise SpeechSynthesisError(f"Unknown TTS provider: {provider}")

            logging.info("[speech][merge] provider=%s chunks=%s", provider, len(wav_chunks))
            mp3 = await asyncio.to_thread(_merge_wav_chunks_to_mp3, wav_chunks)
            if not mp3:
                raise SpeechSynthesisError("Merged speech is empty")
            return SpeechAudio(data=mp3, format="mp3", provider=provider, chunks=len(wav_chunks))
        except Exception as exc:
            logging.warning("[speech][tts] provider=%s failed: %s", provider, exc, exc_info=True)
            errors.append(f"{provider}: {exc}")

    raise SpeechSynthesisError("; ".join(errors) or "No TTS providers configured")
