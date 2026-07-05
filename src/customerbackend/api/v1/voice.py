import logging
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...core.security import get_current_user
from ...db.session import get_db
from ...models import User
from ...schemas import VoiceChatResponse
from ...services.chat_service import ChatService
from ...voice.elevenlabs_service import ElevenLabsService
from ...voice.exceptions import VoiceError
from ...voice.speech_to_text_service import SpeechToTextService
from ...voice.text_to_speech_service import TextToSpeechService
from ...voice.voice_service import VoiceService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["voice"])


def get_chat_service(db: Session = Depends(get_db)) -> ChatService:
    return ChatService(db)


def get_elevenlabs_service() -> ElevenLabsService:
    return ElevenLabsService()


def get_speech_to_text_service() -> SpeechToTextService:
    return SpeechToTextService()


def get_text_to_speech_service(
    elevenlabs_service: ElevenLabsService = Depends(get_elevenlabs_service),
) -> TextToSpeechService:
    return TextToSpeechService(elevenlabs_service)


def get_voice_service(
    chat_service: ChatService = Depends(get_chat_service),
    speech_to_text: SpeechToTextService = Depends(get_speech_to_text_service),
    text_to_speech: TextToSpeechService = Depends(get_text_to_speech_service),
) -> VoiceService:
    return VoiceService(chat_service, speech_to_text, text_to_speech)


@router.post("/voice", response_model=VoiceChatResponse)
async def process_voice_message(
    audio_file: UploadFile = File(...),
    chat_session_id: int = Form(...),
    company_id: int = Form(...),
    voice_id: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    voice_service: VoiceService = Depends(get_voice_service),
):
    if company_id != current_user.company_id:
        raise HTTPException(
            status_code=403,
            detail="company_id does not match authenticated user",
        )

    audio_bytes = await audio_file.read()
    logger.info(
        "Voice request received user_id=%d company_id=%d chat_session_id=%d "
        "voice_id=%s filename=%s size=%d",
        current_user.id,
        company_id,
        chat_session_id,
        voice_id or "auto",
        audio_file.filename,
        len(audio_bytes),
    )

    try:
        return await voice_service.process_voice_message(
            audio_bytes=audio_bytes,
            chat_session_id=chat_session_id,
            user_id=current_user.id,
            company_id=company_id,
            filename=audio_file.filename,
            content_type=audio_file.content_type,
            voice_id=voice_id,
        )
    except VoiceError as exc:
        logger.warning("Voice request failed: %s", exc.message)
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/voice/audio/{company_id}/{filename}")
async def get_voice_audio(
    company_id: int,
    filename: str,
    current_user: User = Depends(get_current_user),
    text_to_speech: TextToSpeechService = Depends(get_text_to_speech_service),
):
    if company_id != current_user.company_id:
        raise HTTPException(
            status_code=403,
            detail="company_id does not match authenticated user",
        )

    file_path = text_to_speech.get_audio_file_path(company_id, filename)
    if not file_path:
        raise HTTPException(status_code=404, detail="Audio file not found")

    return FileResponse(
        file_path,
        media_type="audio/mpeg",
        filename=filename,
    )
