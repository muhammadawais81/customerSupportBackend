import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Optional

from ..core.config import settings
from ..services.chat_service import ChatService
from .exceptions import VoiceError, VoiceTimeoutError
from .speech_to_text_service import SpeechToTextService
from .text_to_speech_service import TextToSpeechService

logger = logging.getLogger(__name__)


@dataclass
class VoiceResponse:
    transcript: str
    answer: str
    audio_url: str
    voice_name: str
    voice_id: str


class VoiceService:
    """
    Orchestrates voice conversations by wrapping the existing chat service.

    Pipeline stages are isolated for future WebSocket streaming migration:
      1. transcribe  -> SpeechToTextService
      2. chat        -> ChatService.send_message
      3. synthesize  -> TextToSpeechService
    """

    def __init__(
        self,
        chat_service: ChatService,
        speech_to_text: SpeechToTextService,
        text_to_speech: TextToSpeechService,
    ):
        self._chat_service = chat_service
        self._speech_to_text = speech_to_text
        self._text_to_speech = text_to_speech

    async def process_voice_message(
        self,
        audio_bytes: bytes,
        chat_session_id: int,
        user_id: int,
        company_id: int,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
        voice_id: Optional[str] = None,
    ) -> VoiceResponse:
        total_start = time.perf_counter()

        self._validate_chat_ownership(chat_session_id, user_id, company_id)

        transcription = await self._speech_to_text.transcribe(
            audio_bytes,
            filename=filename,
            content_type=content_type,
        )

        answer = await self._get_ai_response(
            chat_session_id,
            user_id,
            company_id,
            transcription.text,
        )

        synthesis = await self._text_to_speech.synthesize(
            answer,
            company_id,
            voice_id=voice_id,
        )

        total_latency_ms = (time.perf_counter() - total_start) * 1000
        logger.info(
            "Voice pipeline completed chat_session_id=%d company_id=%d voice_name=%s "
            "voice_id=%s total_latency_ms=%.1f",
            chat_session_id,
            company_id,
            synthesis.voice_name,
            synthesis.voice_id,
            total_latency_ms,
        )

        return VoiceResponse(
            transcript=transcription.text,
            answer=answer,
            audio_url=synthesis.audio_url,
            voice_name=synthesis.voice_name,
            voice_id=synthesis.voice_id,
        )

    def _validate_chat_ownership(
        self,
        chat_session_id: int,
        user_id: int,
        company_id: int,
    ) -> None:
        chat = self._chat_service.get_chat_by_id(chat_session_id, user_id, company_id)
        if not chat:
            raise VoiceError("Chat not found or access denied", status_code=404)

    async def _get_ai_response(
        self,
        chat_session_id: int,
        user_id: int,
        company_id: int,
        message: str,
    ) -> str:
        start = time.perf_counter()
        logger.info(
            "Starting AI processing chat_session_id=%d company_id=%d",
            chat_session_id,
            company_id,
        )

        try:
            answer = await asyncio.wait_for(
                self._collect_ai_response(chat_session_id, user_id, company_id, message),
                timeout=settings.VOICE_AI_TIMEOUT,
            )
        except asyncio.TimeoutError as exc:
            logger.error("AI processing timed out after %ss", settings.VOICE_AI_TIMEOUT)
            raise VoiceTimeoutError("AI response generation timed out") from exc
        except ValueError as exc:
            raise VoiceError(str(exc), status_code=404) from exc
        except VoiceError:
            raise
        except Exception as exc:
            logger.exception("AI processing failed")
            raise VoiceError(f"AI processing failed: {exc}", status_code=502) from exc

        if not answer:
            raise VoiceError("AI returned an empty response", status_code=502)

        latency_ms = (time.perf_counter() - start) * 1000
        logger.info(
            "AI processing completed chat_session_id=%d latency_ms=%.1f answer_len=%d",
            chat_session_id,
            latency_ms,
            len(answer),
        )
        return answer

    async def _collect_ai_response(
        self,
        chat_session_id: int,
        user_id: int,
        company_id: int,
        message: str,
    ) -> str:
        answer_parts: list[str] = []
        async for token in self._chat_service.send_message(
            chat_session_id,
            user_id,
            company_id,
            message,
        ):
            answer_parts.append(token)
        return "".join(answer_parts).strip()

    # --- Future WebSocket streaming hooks ---

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: Optional[str] = None,
        content_type: Optional[str] = None,
    ):
        return await self._speech_to_text.transcribe(
            audio_bytes,
            filename=filename,
            content_type=content_type,
        )

    async def stream_ai_response(
        self,
        chat_session_id: int,
        user_id: int,
        company_id: int,
        message: str,
    ):
        self._validate_chat_ownership(chat_session_id, user_id, company_id)
        async for token in self._chat_service.send_message(
            chat_session_id,
            user_id,
            company_id,
            message,
        ):
            yield token

    async def synthesize_speech(
        self,
        text: str,
        company_id: int,
        voice_id: Optional[str] = None,
    ):
        return await self._text_to_speech.synthesize(text, company_id, voice_id=voice_id)
