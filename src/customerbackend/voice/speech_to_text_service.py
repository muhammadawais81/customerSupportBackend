import asyncio
import logging
import time
from dataclasses import dataclass
from io import BytesIO
from typing import Optional

from openai import AsyncOpenAI

from ..core.config import settings
from .exceptions import (
    EmptyAudioError,
    InvalidAudioError,
    AudioTooLargeError,
    SpeechToTextError,
    VoiceTimeoutError,
)

logger = logging.getLogger(__name__)

SUPPORTED_LANGUAGES = {
    "en": "English",
    "ur": "Urdu",
    "hi": "Hindi",
    "ar": "Arabic",
    "fr": "French",
    "es": "Spanish",
    "de": "German",
}


@dataclass
class TranscriptionResult:
    text: str
    language: Optional[str] = None


class SpeechToTextService:
    """OpenAI Speech-to-Text with automatic language detection."""

    def __init__(self, client: Optional[AsyncOpenAI] = None):
        self._client = client or AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    def validate_audio(
        self,
        audio_bytes: bytes,
        filename: Optional[str],
        content_type: Optional[str],
    ) -> str:
        if not audio_bytes:
            raise EmptyAudioError()

        if len(audio_bytes) > settings.MAX_VOICE_AUDIO_SIZE:
            raise AudioTooLargeError(
                f"Audio file exceeds maximum size of "
                f"{settings.MAX_VOICE_AUDIO_SIZE // (1024 * 1024)} MB"
            )

        extension = self._resolve_extension(filename, content_type)
        if extension not in settings.SUPPORTED_AUDIO_TYPES:
            raise InvalidAudioError(
                f"Unsupported audio format '{extension}'. "
                f"Supported: {', '.join(settings.SUPPORTED_AUDIO_TYPES)}"
            )

        return extension

    async def transcribe(
        self,
        audio_bytes: bytes,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ) -> TranscriptionResult:
        extension = self.validate_audio(audio_bytes, filename, content_type)
        display_name = filename or f"audio.{extension}"

        buffer = BytesIO(audio_bytes)
        buffer.name = display_name

        start = time.perf_counter()
        logger.info("Starting speech recognition for file=%s size=%d", display_name, len(audio_bytes))

        try:
            response = await asyncio.wait_for(
                self._client.audio.transcriptions.create(
                    model=settings.OPENAI_STT_MODEL,
                    file=buffer,
                    response_format="verbose_json",
                ),
                timeout=settings.VOICE_STT_TIMEOUT,
            )
        except asyncio.TimeoutError as exc:
            logger.error("Speech recognition timed out after %ss", settings.VOICE_STT_TIMEOUT)
            raise VoiceTimeoutError("Speech recognition timed out") from exc
        except Exception as exc:
            logger.exception("OpenAI speech recognition failed")
            raise SpeechToTextError(f"Speech recognition failed: {exc}") from exc

        transcript = (response.text or "").strip()
        if not transcript:
            raise EmptyAudioError("No speech detected in audio")

        detected_language = getattr(response, "language", None)
        latency_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "Speech recognition completed language=%s latency_ms=%.1f transcript_len=%d",
            detected_language,
            latency_ms,
            len(transcript),
        )

        return TranscriptionResult(text=transcript, language=detected_language)

    @staticmethod
    def _resolve_extension(filename: Optional[str], content_type: Optional[str]) -> str:
        if filename and "." in filename:
            return filename.rsplit(".", 1)[-1].lower()

        content_type_map = {
            "audio/webm": "webm",
            "audio/mpeg": "mp3",
            "audio/mp3": "mp3",
            "audio/mp4": "mp4",
            "audio/wav": "wav",
            "audio/x-wav": "wav",
            "audio/ogg": "ogg",
            "audio/m4a": "m4a",
            "audio/x-m4a": "m4a",
        }
        if content_type:
            normalized = content_type.split(";")[0].strip().lower()
            if normalized in content_type_map:
                return content_type_map[normalized]

        raise InvalidAudioError("Could not determine audio format")
