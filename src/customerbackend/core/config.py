from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    DATABASE_URL: str
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    
    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str
    SMTP_PASSWORD: str
    SMTP_FROM_EMAIL: str
    
    # Document Management Settings
    UPLOAD_DIR: str = "uploads"
    MAX_FILE_SIZE: int = 25 * 1024 * 1024  # 25 MB
    SUPPORTED_FILE_TYPES: list[str] = ["pdf", "docx", "txt", "csv", "md"]
    CHUNK_SIZE: int = 1000
    CHUNK_OVERLAP: int = 200
    
    # OpenAI Settings
    OPENAI_API_KEY: str
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_EMBEDDING_DIMENSIONS: int = 1024
    
    # Pinecone Settings
    PINECONE_API_KEY: str
    PINECONE_ENVIRONMENT: str
    PINECONE_INDEX_NAME: str = "company-documents"

    # Voice AI Settings
    ELEVENLABS_API_KEY: str
    ELEVENLABS_MODEL_ID: str = "eleven_flash_v2_5"
    VOICE_AUDIO_DIR: str = "uploads/voice"
    MAX_VOICE_AUDIO_SIZE: int = 25 * 1024 * 1024  # 25 MB
    SUPPORTED_AUDIO_TYPES: list[str] = [
        "webm", "mp3", "mp4", "mpeg", "mpga", "m4a", "wav", "ogg", "oga",
    ]
    OPENAI_STT_MODEL: str = "whisper-1"
    VOICE_STT_TIMEOUT: int = 60
    VOICE_TTS_TIMEOUT: int = 60
    VOICE_AI_TIMEOUT: int = 120

    # OpenAI Realtime Voice Settings
    OPENAI_REALTIME_MODEL: str = "gpt-realtime"
    OPENAI_REALTIME_VOICE: str = "alloy"
    OPENAI_REALTIME_TRANSCRIPTION_MODEL: str = "gpt-4o-mini-transcribe"
    OPENAI_REALTIME_URL: str = "wss://api.openai.com/v1/realtime"
    REALTIME_SAMPLE_RATE: int = 24000
    REALTIME_AUDIO_CHANNELS: int = 1
    REALTIME_VAD_THRESHOLD: float = 0.5
    REALTIME_VAD_PREFIX_PADDING_MS: int = 300
    REALTIME_VAD_SILENCE_DURATION_MS: int = 400
    REALTIME_SPEECH_CHUNK_CHARS: int = 12
    REALTIME_SPEECH_FLUSH_MS: int = 400
    REALTIME_RECONNECT_MAX_ATTEMPTS: int = 3
    REALTIME_RECONNECT_DELAY_SECONDS: float = 1.0

settings = Settings()
