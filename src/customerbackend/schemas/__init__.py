from pydantic import BaseModel, EmailStr, Field
from typing import Optional, List, Any
from datetime import datetime
from ..models import UserRole, DocumentStatus, MessageRole

class UserCreate(BaseModel):
    first_name: str = Field(..., min_length=1, max_length=100)
    last_name: str = Field(..., min_length=1, max_length=100)
    organization: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    password: str = Field(..., min_length=8)

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    id: int
    first_name: str
    last_name: str
    organization: str
    email: EmailStr
    role: UserRole
    is_verified: bool
    must_reset_password: bool
    created_at: datetime
    
    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    refresh_token: Optional[str] = None

class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

class ResetPasswordRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6)
    new_password: str = Field(..., min_length=8)

class RefreshTokenRequest(BaseModel):
    refresh_token: str

# Document Schemas
class DocumentResponse(BaseModel):
    id: int
    company_id: int
    original_filename: str
    stored_filename: str
    file_size: int
    file_type: str
    storage_path: str
    status: DocumentStatus
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True

class StandardResponse(BaseModel):
    success: bool
    message: str
    data: Optional[dict | list | None] = None

class DocumentUploadResponseData(BaseModel):
    id: int
    filename: str
    status: DocumentStatus

# Chat Schemas
class MessageResponse(BaseModel):
    id: int
    chat_id: int
    role: MessageRole
    content: str
    sources: Optional[List[dict]] = None
    created_at: datetime
    
    class Config:
        from_attributes = True

class ChatResponse(BaseModel):
    id: int
    user_id: int
    company_id: int
    title: str
    created_at: datetime
    updated_at: Optional[datetime] = None
    messages: Optional[List[MessageResponse]] = None
    
    class Config:
        from_attributes = True

class CreateChatRequest(BaseModel):
    title: Optional[str] = "New Conversation"

class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1)

class VoiceChatResponse(BaseModel):
    transcript: str
    answer: str
    audio_url: str
    voice_name: str
    voice_id: str

class ElevenLabsVoiceResponse(BaseModel):
    voice_id: str
    name: str
    category: str
    labels: dict = Field(default_factory=dict)
    preview_url: Optional[str] = None
