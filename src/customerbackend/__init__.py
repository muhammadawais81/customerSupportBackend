from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer
from .api.v1 import users, forgot_password, admin_documents, chat, voice, voices
from .voice.realtime.voice_router import router as realtime_voice_router
from .db.session import engine
from .models import Base

Base.metadata.create_all(bind=engine)

security_scheme = HTTPBearer()

app = FastAPI(
    title="Customer Support Backend",
    version="0.1.0",
    openapi_tags=[
        {"name": "admin-documents", "description": "Admin-only document management endpoints"},
        {"name": "chats", "description": "Chat with AI support agent endpoints"},
        {"name": "voice", "description": "Voice conversation with AI support agent endpoints"},
        {"name": "voices", "description": "ElevenLabs voice discovery endpoints"},
        {"name": "realtime-voice", "description": "Realtime WebSocket voice assistant"},
    ],
    swagger_ui_parameters={"persistAuthorization": True}
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins (adjust for production!)
    allow_credentials=True,
    allow_methods=["*"],  # Allow all HTTP methods
    allow_headers=["*"],  # Allow all headers
)

app.include_router(users.router)
app.include_router(forgot_password.router)
app.include_router(admin_documents.router)
app.include_router(chat.router)
app.include_router(voice.router)
app.include_router(voices.router)
app.include_router(realtime_voice_router)

@app.get("/")
def root():
    return {"message": "Customer Support Backend API"}

def main() -> None:
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
