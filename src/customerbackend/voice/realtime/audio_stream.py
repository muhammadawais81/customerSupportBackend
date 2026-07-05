"""PCM audio stream validation and encoding helpers."""

from __future__ import annotations

import base64
import logging
import struct
from typing import Optional

from ...core.config import settings

logger = logging.getLogger(__name__)

BYTES_PER_SAMPLE = 2  # pcm16
MAX_CHUNK_BYTES = 480_000  # ~10s at 24kHz mono pcm16


class AudioStreamError(ValueError):
    pass


class AudioStream:
    """Validates and encodes streaming PCM16 audio for OpenAI Realtime."""

    def __init__(
        self,
        sample_rate: int | None = None,
        channels: int | None = None,
    ):
        self.sample_rate = sample_rate or settings.REALTIME_SAMPLE_RATE
        self.channels = channels or settings.REALTIME_AUDIO_CHANNELS
        self._bytes_received = 0
        self._chunks_received = 0

    @property
    def bytes_received(self) -> int:
        return self._bytes_received

    @property
    def chunks_received(self) -> int:
        return self._chunks_received

    def validate_pcm_chunk(self, audio_bytes: bytes) -> None:
        if not audio_bytes:
            raise AudioStreamError("Empty audio chunk")
        if len(audio_bytes) > MAX_CHUNK_BYTES:
            raise AudioStreamError(
                f"Audio chunk exceeds maximum size of {MAX_CHUNK_BYTES} bytes"
            )
        if len(audio_bytes) % BYTES_PER_SAMPLE != 0:
            raise AudioStreamError("PCM16 audio must have an even number of bytes")

    def encode_append_payload(self, audio_bytes: bytes) -> str:
        self.validate_pcm_chunk(audio_bytes)
        self._bytes_received += len(audio_bytes)
        self._chunks_received += 1
        return base64.b64encode(audio_bytes).decode("ascii")

    def decode_audio_delta(self, encoded_audio: str) -> bytes:
        if not encoded_audio:
            return b""
        try:
            return base64.b64decode(encoded_audio)
        except Exception as exc:
            raise AudioStreamError("Invalid base64 audio payload") from exc

    def estimate_duration_ms(self, audio_bytes: Optional[bytes] = None) -> float:
        size = len(audio_bytes) if audio_bytes is not None else self._bytes_received
        bytes_per_second = self.sample_rate * self.channels * BYTES_PER_SAMPLE
        if bytes_per_second == 0:
            return 0.0
        return (size / bytes_per_second) * 1000

    def reset_counters(self) -> None:
        self._bytes_received = 0
        self._chunks_received = 0

    @staticmethod
    def is_silence(audio_bytes: bytes, threshold: int = 200) -> bool:
        if not audio_bytes or len(audio_bytes) < BYTES_PER_SAMPLE:
            return True
        samples = struct.unpack(f"<{len(audio_bytes) // BYTES_PER_SAMPLE}h", audio_bytes)
        peak = max(abs(sample) for sample in samples)
        return peak < threshold
