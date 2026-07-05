import logging
import os
import time
import uuid
from dataclasses import dataclass
from typing import Optional

from ..core.config import settings
from .elevenlabs_service import ElevenLabsService, ElevenLabsVoice
from .exceptions import TextToSpeechError

logger = logging.getLogger(__name__)


@dataclass
class SynthesisResult:
    file_path: str
    filename: str
    audio_url: str
    voice_id: str
    voice_name: str


class TextToSpeechService:
    """Persists ElevenLabs MP3 output and builds audio URLs."""

    def __init__(self, elevenlabs_service: Optional[ElevenLabsService] = None):
        self._elevenlabs = elevenlabs_service or ElevenLabsService()
        self._audio_dir = settings.VOICE_AUDIO_DIR
        os.makedirs(self._audio_dir, exist_ok=True)

    def _get_company_audio_dir(self, company_id: int) -> str:
        company_dir = os.path.join(self._audio_dir, str(company_id))
        os.makedirs(company_dir, exist_ok=True)
        return company_dir

    def build_audio_url(self, company_id: int, filename: str) -> str:
        return f"/api/chat/voice/audio/{company_id}/{filename}"

    async def synthesize(
        self,
        text: str,
        company_id: int,
        voice_id: Optional[str] = None,
    ) -> SynthesisResult:
        if not text.strip():
            raise TextToSpeechError("Cannot synthesize empty text")

        start = time.perf_counter()
        logger.info(
            "Starting voice generation company_id=%d text_len=%d voice_id=%s",
            company_id,
            len(text),
            voice_id or "auto",
        )

        audio_bytes, voice = await self._elevenlabs.text_to_speech_with_fallback(
            text,
            voice_id=voice_id,
        )

        filename = f"{uuid.uuid4().hex}.mp3"
        file_path = os.path.join(self._get_company_audio_dir(company_id), filename)
        with open(file_path, "wb") as audio_file:
            audio_file.write(audio_bytes)

        latency_ms = (time.perf_counter() - start) * 1000
        audio_url = self.build_audio_url(company_id, filename)
        logger.info(
            "Voice generation completed company_id=%d voice_name=%s voice_id=%s "
            "latency_ms=%.1f audio_url=%s",
            company_id,
            voice.name,
            voice.voice_id,
            latency_ms,
            audio_url,
        )

        return SynthesisResult(
            file_path=file_path,
            filename=filename,
            audio_url=audio_url,
            voice_id=voice.voice_id,
            voice_name=voice.name,
        )

    def get_audio_file_path(self, company_id: int, filename: str) -> Optional[str]:
        safe_name = os.path.basename(filename)
        file_path = os.path.join(self._get_company_audio_dir(company_id), safe_name)
        if os.path.isfile(file_path):
            return file_path
        return None
