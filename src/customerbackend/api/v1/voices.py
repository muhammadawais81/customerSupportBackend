import logging
from typing import List

from fastapi import APIRouter, Depends, HTTPException

from ...core.security import get_current_user
from ...models import User
from ...schemas import ElevenLabsVoiceResponse
from ...voice.elevenlabs_service import ElevenLabsService
from ...voice.exceptions import VoiceError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["voices"])


def get_elevenlabs_service() -> ElevenLabsService:
    return ElevenLabsService()


@router.get("/voices", response_model=List[ElevenLabsVoiceResponse])
async def list_voices(
    current_user: User = Depends(get_current_user),
    elevenlabs_service: ElevenLabsService = Depends(get_elevenlabs_service),
):
    try:
        voices = await elevenlabs_service.get_available_voices()
        logger.info("Listed %d ElevenLabs voices for user_id=%d", len(voices), current_user.id)
        return [ElevenLabsVoiceResponse(**voice.to_dict()) for voice in voices]
    except VoiceError as exc:
        logger.warning("Failed to list voices: %s", exc.message)
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
