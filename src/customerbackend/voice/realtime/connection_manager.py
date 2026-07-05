"""Active WebSocket voice session registry."""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from fastapi import WebSocket

from .voice_session import VoiceSession

logger = logging.getLogger(__name__)


class ActiveVoiceConnection:
    def __init__(self, websocket: WebSocket, session: VoiceSession):
        self.websocket = websocket
        self.session = session
        self.lock = asyncio.Lock()
        self.closed = False


class ConnectionManager:
    """Tracks active realtime voice WebSocket connections."""

    def __init__(self) -> None:
        self._connections: dict[str, ActiveVoiceConnection] = {}
        self._user_sessions: dict[int, set[str]] = {}
        self._global_lock = asyncio.Lock()

    async def register(
        self,
        websocket: WebSocket,
        session: VoiceSession,
    ) -> ActiveVoiceConnection:
        async with self._global_lock:
            connection = ActiveVoiceConnection(websocket=websocket, session=session)
            self._connections[session.session_id] = connection
            self._user_sessions.setdefault(session.user_id, set()).add(session.session_id)
            logger.info(
                "Voice connection registered session_id=%s user_id=%d company_id=%d",
                session.session_id,
                session.user_id,
                session.company_id,
            )
            return connection

    async def unregister(self, session_id: str) -> None:
        async with self._global_lock:
            connection = self._connections.pop(session_id, None)
            if not connection:
                return
            connection.closed = True
            user_sessions = self._user_sessions.get(connection.session.user_id)
            if user_sessions:
                user_sessions.discard(session_id)
                if not user_sessions:
                    self._user_sessions.pop(connection.session.user_id, None)
            logger.info(
                "Voice connection unregistered session_id=%s user_id=%d",
                session_id,
                connection.session.user_id,
            )

    def get(self, session_id: str) -> Optional[ActiveVoiceConnection]:
        return self._connections.get(session_id)

    def get_user_connection(self, user_id: int) -> Optional[ActiveVoiceConnection]:
        session_ids = self._user_sessions.get(user_id)
        if not session_ids:
            return None
        latest_session_id = next(iter(session_ids))
        return self._connections.get(latest_session_id)

    async def send_json(self, session_id: str, payload: dict) -> bool:
        connection = self.get(session_id)
        if not connection or connection.closed:
            return False
        try:
            await connection.websocket.send_json(payload)
            return True
        except Exception:
            logger.warning("Failed to send websocket payload session_id=%s", session_id)
            return False

    @property
    def active_count(self) -> int:
        return len(self._connections)


connection_manager = ConnectionManager()
