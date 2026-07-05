import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx

from ..core.config import settings
from .exceptions import (
    ElevenLabsPermissionError,
    InvalidElevenLabsApiKeyError,
    NoUsableVoicesError,
    TextToSpeechError,
    VoiceNotAvailableError,
    VoiceTimeoutError,
)

logger = logging.getLogger(__name__)

ELEVENLABS_VOICES_URL = "https://api.elevenlabs.io/v1/voices"
ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream"


@dataclass
class ElevenLabsVoice:
    voice_id: str
    name: str
    category: str
    labels: dict[str, Any] = field(default_factory=dict)
    preview_url: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "voice_id": self.voice_id,
            "name": self.name,
            "category": self.category,
            "labels": self.labels,
            "preview_url": self.preview_url,
        }


class ElevenLabsService:
    """Dynamic ElevenLabs voice discovery and text-to-speech."""

    def __init__(self, api_key: Optional[str] = None, model_id: Optional[str] = None):
        self._api_key = api_key or settings.ELEVENLABS_API_KEY
        self._model_id = model_id or settings.ELEVENLABS_MODEL_ID

    def _headers(self) -> dict[str, str]:
        return {"xi-api-key": self._api_key}

    @staticmethod
    def _map_voice(raw: dict[str, Any]) -> ElevenLabsVoice:
        return ElevenLabsVoice(
            voice_id=raw["voice_id"],
            name=raw.get("name", ""),
            category=raw.get("category", ""),
            labels=raw.get("labels") or {},
            preview_url=raw.get("preview_url"),
        )

    def _parse_error_detail(self, response: httpx.Response) -> tuple[str, str]:
        try:
            detail = response.json().get("detail", {})
            if isinstance(detail, dict):
                return (
                    detail.get("status", ""),
                    detail.get("message", response.text),
                )
        except Exception:
            pass
        return ("", response.text or f"ElevenLabs request failed ({response.status_code})")

    def _handle_api_error(self, response: httpx.Response, context: str) -> None:
        status, message = self._parse_error_detail(response)

        if response.status_code == 401:
            if status == "missing_permissions":
                logger.error(
                    "ElevenLabs API key missing permission during %s: %s",
                    context,
                    message,
                )
                raise ElevenLabsPermissionError(
                    "ElevenLabs API key is missing the voices_read permission. "
                    "Go to elevenlabs.io → Profile → API Keys, create a key with "
                    "'voices_read' enabled, update ELEVENLABS_API_KEY in .env, "
                    "and restart the server."
                )
            logger.error("ElevenLabs authentication failed during %s: %s", context, message)
            raise InvalidElevenLabsApiKeyError()

        if response.status_code == 402:
            logger.warning(
                "ElevenLabs voice not available on current subscription during %s",
                context,
            )
            raise VoiceNotAvailableError()

        logger.error("ElevenLabs error during %s: %s", context, message)
        raise TextToSpeechError(message)

    async def get_available_voices(self) -> list[ElevenLabsVoice]:
        async with httpx.AsyncClient(timeout=settings.VOICE_TTS_TIMEOUT) as client:
            response = await client.get(ELEVENLABS_VOICES_URL, headers=self._headers())

        if response.status_code != 200:
            self._handle_api_error(response, "list voices")

        voices = [
            self._map_voice(v)
            for v in response.json().get("voices", [])
            if v.get("voice_id")
        ]
        logger.info("Fetched %d ElevenLabs voices", len(voices))
        return voices

    async def get_voice_by_name(self, name: str) -> Optional[ElevenLabsVoice]:
        normalized = name.strip().lower()
        for voice in await self.get_available_voices():
            if voice.name.strip().lower() == normalized:
                return voice
        return None

    async def get_default_voice(self) -> ElevenLabsVoice:
        voices = await self.get_available_voices()
        if not voices:
            raise NoUsableVoicesError(
                "No voices are available on your ElevenLabs account."
            )
        default_voice = voices[0]
        logger.info(
            "Default voice selected name=%s voice_id=%s",
            default_voice.name,
            default_voice.voice_id,
        )
        return default_voice

    async def text_to_speech(self, text: str, voice_id: str) -> bytes:
        if not text.strip():
            raise TextToSpeechError("Cannot synthesize empty text")

        url = ELEVENLABS_TTS_URL.format(voice_id=voice_id)
        headers = {
            **self._headers(),
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {"text": text, "model_id": self._model_id}

        start = time.perf_counter()
        logger.info("TTS started voice_id=%s text_len=%d", voice_id, len(text))

        try:
            async with httpx.AsyncClient(timeout=settings.VOICE_TTS_TIMEOUT) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as response:
                    if response.status_code != 200:
                        error_body = await response.aread()
                        error_response = httpx.Response(
                            response.status_code,
                            content=error_body,
                            request=response.request,
                        )
                        self._handle_api_error(error_response, f"TTS voice_id={voice_id}")

                    audio_chunks: list[bytes] = []
                    async for chunk in response.aiter_bytes():
                        audio_chunks.append(chunk)
        except asyncio.TimeoutError as exc:
            logger.error("TTS timed out voice_id=%s", voice_id)
            raise VoiceTimeoutError("Voice generation timed out") from exc
        except (InvalidElevenLabsApiKeyError, ElevenLabsPermissionError, VoiceNotAvailableError, TextToSpeechError):
            raise
        except Exception as exc:
            logger.exception("TTS failed voice_id=%s", voice_id)
            raise TextToSpeechError(f"Voice generation failed: {exc}") from exc

        audio_bytes = b"".join(audio_chunks)
        if not audio_bytes:
            raise TextToSpeechError("Voice generation produced empty audio")

        latency_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "TTS completed voice_id=%s generation_ms=%.1f audio_bytes=%d",
            voice_id,
            latency_ms,
            len(audio_bytes),
        )
        return audio_bytes

    async def text_to_speech_with_fallback(
        self,
        text: str,
        voice_id: Optional[str] = None,
    ) -> tuple[bytes, ElevenLabsVoice]:
        if voice_id:
            return await self._synthesize_with_provided_voice(text, voice_id)

        try:
            voices = await self.get_available_voices()
        except ElevenLabsPermissionError:
            raise ElevenLabsPermissionError(
                "Cannot auto-select a voice: API key is missing voices_read permission. "
                "Either enable voices_read on your ElevenLabs API key, or pass voice_id "
                "in the POST /api/chat/voice request."
            )

        if not voices:
            raise NoUsableVoicesError(
                "No voices are available on your ElevenLabs account."
            )

        candidates = self._build_voice_candidates(voices, voice_id)
        tried: set[str] = set()
        last_subscription_error: Optional[VoiceNotAvailableError] = None

        for voice in candidates:
            if voice.voice_id in tried:
                continue
            tried.add(voice.voice_id)

            try:
                audio = await self.text_to_speech(text, voice.voice_id)
                logger.info(
                    "TTS succeeded voice_name=%s voice_id=%s",
                    voice.name,
                    voice.voice_id,
                )
                return audio, voice
            except VoiceNotAvailableError as exc:
                last_subscription_error = exc
                logger.warning(
                    "Voice not available on subscription, trying next voice_name=%s voice_id=%s",
                    voice.name,
                    voice.voice_id,
                )
                continue

        if last_subscription_error:
            raise NoUsableVoicesError(
                "No voices are available on your current ElevenLabs subscription. "
                "Create a voice with Voice Design or upgrade your plan."
            ) from last_subscription_error

        raise NoUsableVoicesError("Unable to generate speech with any available voice.")

    async def _synthesize_with_provided_voice(
        self,
        text: str,
        voice_id: str,
    ) -> tuple[bytes, ElevenLabsVoice]:
        """Synthesize using a caller-supplied voice_id without listing voices."""
        try:
            audio = await self.text_to_speech(text, voice_id)
            return audio, ElevenLabsVoice(
                voice_id=voice_id,
                name=voice_id,
                category="provided",
            )
        except VoiceNotAvailableError as exc:
            raise NoUsableVoicesError(
                f'Voice ID "{voice_id}" is not available on your current subscription. '
                "Use a voice you created with Voice Design, or call GET /api/voices "
                "after enabling voices_read on your API key."
            ) from exc

    @staticmethod
    def _build_voice_candidates(
        voices: list[ElevenLabsVoice],
        voice_id: Optional[str],
    ) -> list[ElevenLabsVoice]:
        if voice_id:
            requested = next((v for v in voices if v.voice_id == voice_id), None)
            if requested:
                return [requested] + [v for v in voices if v.voice_id != voice_id]
            logger.warning("Requested voice_id=%s not found, using account voices", voice_id)

        return voices
