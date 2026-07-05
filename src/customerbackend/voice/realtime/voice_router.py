"""WebSocket router for realtime voice conversations."""

from __future__ import annotations

import json
import logging
from typing import Optional

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from ...core.config import settings
from ...db.session import SessionLocal
from ...models import User
from ...services.chat_service import ChatService
from .connection_manager import connection_manager
from .voice_service import RealtimeVoiceService
from .voice_session import VoiceSession

logger = logging.getLogger(__name__)

router = APIRouter(tags=["realtime-voice"])


def _decode_user_id(token: str) -> Optional[int]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("user_id")
        return int(user_id) if user_id is not None else None
    except (JWTError, TypeError, ValueError):
        return None


def _get_user(db: Session, user_id: int) -> Optional[User]:
    return db.query(User).filter(User.id == user_id).first()


def _validate_chat_session(
    db: Session,
    chat_session_id: int,
    user_id: int,
    company_id: int,
) -> bool:
    chat_service = ChatService(db)
    chat = chat_service.get_chat_by_id(chat_session_id, user_id, company_id)
    return chat is not None


@router.websocket("/ws/voice")
async def voice_websocket(websocket: WebSocket) -> None:
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Missing token")
        return

    user_id = _decode_user_id(token)
    if user_id is None:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
        return

    db = SessionLocal()
    voice_service: Optional[RealtimeVoiceService] = None

    try:
        user = _get_user(db, user_id)
        if not user:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid user")
            return

        await websocket.accept()

        init_message = await websocket.receive_text()
        try:
            init_payload = json.loads(init_message)
        except json.JSONDecodeError:
            await websocket.send_json({"type": "error", "message": "Invalid session.start payload"})
            await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
            return

        if init_payload.get("type") != "session.start":
            await websocket.send_json({"type": "error", "message": "First message must be session.start"})
            await websocket.close(code=status.WS_1003_UNSUPPORTED_DATA)
            return

        chat_session_id = int(init_payload.get("chat_session_id", 0))
        company_id = int(init_payload.get("company_id", user.company_id))
        language = str(init_payload.get("language", "auto"))

        if company_id != user.company_id:
            await websocket.send_json(
                {"type": "error", "message": "company_id does not match authenticated user"}
            )
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        if not _validate_chat_session(db, chat_session_id, user.id, company_id):
            await websocket.send_json({"type": "error", "message": "Chat session not found"})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

        session = VoiceSession.create(
            user_id=user.id,
            company_id=company_id,
            chat_session_id=chat_session_id,
            language=language,
        )
        connection = await connection_manager.register(websocket, session)
        voice_service = RealtimeVoiceService(connection)

        logger.info(
            "WebSocket voice connection accepted user_id=%d session_id=%s chat_session_id=%d",
            user.id,
            session.session_id,
            chat_session_id,
        )

        await voice_service.start()

        while True:
            raw = await websocket.receive_text()
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                await voice_service.emit_error("Invalid JSON payload")
                continue
            await voice_service.handle_client_message(payload)

    except WebSocketDisconnect:
        logger.info("WebSocket voice disconnected user_id=%s", user_id)
    except Exception as exc:
        logger.exception("WebSocket voice error user_id=%s: %s", user_id, exc)
        try:
            await websocket.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass
    finally:
        if voice_service:
            voice_service._connection.closed = True
            await voice_service.stop()
            await connection_manager.unregister(voice_service.session.session_id)
        db.close()
