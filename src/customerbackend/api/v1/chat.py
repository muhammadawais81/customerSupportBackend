from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import List
from ...db.session import get_db
from ...models import User
from ...core.security import get_current_user
from ...services.chat_service import ChatService
from ...schemas import (
    ChatResponse,
    MessageResponse,
    CreateChatRequest,
    ChatMessageRequest,
    StandardResponse
)
import json

router = APIRouter(prefix="/api/chats", tags=["chats"])

def get_chat_service(db: Session = Depends(get_db)) -> ChatService:
    return ChatService(db)

@router.post("", response_model=StandardResponse)
async def create_chat(
    request: CreateChatRequest,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    chat = await chat_service.create_chat(
        current_user.id,
        current_user.company_id,
        request.title
    )
    # Build chat dict manually
    chat_dict = {
        "id": chat.id,
        "user_id": chat.user_id,
        "company_id": chat.company_id,
        "title": chat.title,
        "created_at": chat.created_at,
        "updated_at": chat.updated_at,
        "messages": None
    }
    return StandardResponse(
        success=True,
        message="Chat created successfully",
        data={"chat": ChatResponse.model_validate(chat_dict)}
    )

@router.get("", response_model=StandardResponse)
async def get_user_chats(
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    chats = chat_service.get_user_chats(current_user.id, current_user.company_id)
    
    # Process each chat without including messages
    processed_chats = []
    for chat in chats:
        chat_dict = {
            "id": chat.id,
            "user_id": chat.user_id,
            "company_id": chat.company_id,
            "title": chat.title,
            "created_at": chat.created_at,
            "updated_at": chat.updated_at,
            "messages": None
        }
        processed_chats.append(ChatResponse.model_validate(chat_dict))
    
    return StandardResponse(
        success=True,
        message="Chats retrieved successfully",
        data={"chats": processed_chats}
    )

@router.get("/{chat_id}", response_model=StandardResponse)
async def get_chat(
    chat_id: int,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    chat = chat_service.get_chat_by_id(chat_id, current_user.id, current_user.company_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    
    # Load messages and parse sources, then build chat data manually
    processed_messages = []
    for msg in chat.messages:
        # Parse sources
        parsed_sources = None
        if msg.sources:
            try:
                parsed_sources = json.loads(msg.sources)
            except:
                pass
        
        # Create message data dict
        msg_dict = {
            "id": msg.id,
            "chat_id": msg.chat_id,
            "role": msg.role,
            "content": msg.content,
            "sources": parsed_sources,
            "created_at": msg.created_at
        }
        processed_messages.append(msg_dict)
    
    # Build chat data manually
    chat_dict = {
        "id": chat.id,
        "user_id": chat.user_id,
        "company_id": chat.company_id,
        "title": chat.title,
        "created_at": chat.created_at,
        "updated_at": chat.updated_at,
        "messages": processed_messages
    }
    
    # Now validate the chat dict
    chat_data = ChatResponse.model_validate(chat_dict)
    
    return StandardResponse(
        success=True,
        message="Chat retrieved successfully",
        data={"chat": chat_data}
    )

@router.post("/{chat_id}/messages")
async def send_message(
    chat_id: int,
    request: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    chat_service: ChatService = Depends(get_chat_service)
):
    try:
        async def generate():
            # Now we can get the async generator and iterate over it
            async for token in chat_service.send_message(
                chat_id,
                current_user.id,
                current_user.company_id,
                request.message
            ):
                yield token
        
        return StreamingResponse(generate(), media_type="text/plain")
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))