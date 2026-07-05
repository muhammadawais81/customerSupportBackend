"""Realtime voice session models and enums."""

from __future__ import annotations

import enum
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional


class ConnectionStatus(str, enum.Enum):
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTED = "disconnected"
    ERROR = "error"


class ConversationState(str, enum.Enum):
    IDLE = "idle"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"


SUPPORTED_LANGUAGES = {
    "en": "English",
    "ur": "Urdu",
    "hi": "Hindi",
    "ar": "Arabic",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "auto": "auto",
}


@dataclass
class VoiceSession:
    session_id: str
    user_id: int
    company_id: int
    chat_session_id: int
    language: str = "auto"
    connection_status: ConnectionStatus = ConnectionStatus.CONNECTING
    conversation_state: ConversationState = ConversationState.IDLE
    detected_language: Optional[str] = None
    created_at: float = field(default_factory=time.time)
    last_activity_at: float = field(default_factory=time.time)
    speech_started_at: Optional[float] = None
    response_started_at: Optional[float] = None
    interruption_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        user_id: int,
        company_id: int,
        chat_session_id: int,
        language: str = "auto",
    ) -> VoiceSession:
        normalized_language = language.lower() if language else "auto"
        if normalized_language not in SUPPORTED_LANGUAGES:
            normalized_language = "auto"
        return cls(
            session_id=str(uuid.uuid4()),
            user_id=user_id,
            company_id=company_id,
            chat_session_id=chat_session_id,
            language=normalized_language,
        )

    def touch(self) -> None:
        self.last_activity_at = time.time()

    def set_state(self, state: ConversationState) -> None:
        self.conversation_state = state
        self.touch()

    def set_connection(self, status: ConnectionStatus) -> None:
        self.connection_status = status
        self.touch()

    def to_client_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "company_id": self.company_id,
            "chat_session_id": self.chat_session_id,
            "language": self.language,
            "detected_language": self.detected_language,
            "connection_status": self.connection_status.value,
            "conversation_state": self.conversation_state.value,
        }
