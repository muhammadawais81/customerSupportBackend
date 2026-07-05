from typing import List, Optional, AsyncGenerator
from sqlalchemy.orm import Session
from ..models import Chat, Message, MessageRole
from ..repositories.chat_repository import ChatRepository
from .rag_service import RAGService
import json

class ChatService:
    def __init__(self, db: Session):
        self.db = db
        self.chat_repo = ChatRepository(db)
        self.rag_service = RAGService()

    async def create_chat(self, user_id: int, company_id: int, title: str = "New Conversation") -> Chat:
        return self.chat_repo.create_chat(user_id, company_id, title)

    def get_user_chats(self, user_id: int, company_id: int) -> List[Chat]:
        return self.chat_repo.get_user_chats(user_id, company_id)

    def get_chat_by_id(self, chat_id: int, user_id: int, company_id: int) -> Optional[Chat]:
        return self.chat_repo.get_chat_by_id(chat_id, user_id, company_id)

    async def send_message(
        self,
        chat_id: int,
        user_id: int,
        company_id: int,
        message: str
    ) -> AsyncGenerator[str, None]:
        # 1. Add user message to DB
        self.chat_repo.add_message(chat_id, MessageRole.USER, message)
        
        # 2. Get chat history
        chat = self.get_chat_by_id(chat_id, user_id, company_id)
        if not chat:
            raise ValueError("Chat not found")
        
        # 3. Prepare chat history for RAG
        chat_history = []
        for msg in chat.messages:
            chat_history.append({"role": msg.role.value, "content": msg.content})
        
        # 4. Stream RAG response
        stream_generator, sources = await self.rag_service.stream_chat_completion(
            message,
            chat_history,
            company_id
        )
        
        # 5. Collect full response to save to DB
        full_response = ""
        async for token in stream_generator:
            full_response += token
            yield token
        
        # 6. Save assistant message with sources
        self.chat_repo.add_message(chat_id, MessageRole.ASSISTANT, full_response, sources)
    
    async def get_message_stream(
        self,
        chat_id: int,
        user_id: int,
        company_id: int,
        message: str
    ):
        # Wrapper to get the async generator
        return self.send_message(chat_id, user_id, company_id, message)