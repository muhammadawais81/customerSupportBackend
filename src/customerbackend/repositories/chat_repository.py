from typing import List, Optional
from sqlalchemy.orm import Session
from ..models import Chat, Message, MessageRole
from datetime import datetime
import json

class ChatRepository:
    def __init__(self, db: Session):
        self.db = db

    def create_chat(self, user_id: int, company_id: int, title: str = "New Conversation") -> Chat:
        new_chat = Chat(
            user_id=user_id,
            company_id=company_id,
            title=title
        )
        self.db.add(new_chat)
        self.db.commit()
        self.db.refresh(new_chat)
        return new_chat

    def get_user_chats(self, user_id: int, company_id: int) -> List[Chat]:
        return self.db.query(Chat).filter(Chat.user_id == user_id, Chat.company_id == company_id).order_by(Chat.updated_at.desc()).all()

    def get_chat_by_id(self, chat_id: int, user_id: int, company_id: int) -> Optional[Chat]:
        return self.db.query(Chat).filter(Chat.id == chat_id, Chat.user_id == user_id, Chat.company_id == company_id).first()

    def add_message(self, chat_id: int, role: MessageRole, content: str, sources: Optional[List[dict]] = None) -> Message:
        sources_json = json.dumps(sources) if sources else None
        new_message = Message(
            chat_id=chat_id,
            role=role,
            content=content,
            sources=sources_json
        )
        self.db.add(new_message)
        self.db.commit()
        self.db.refresh(new_message)
        
        # Update chat's updated_at
        chat = self.db.query(Chat).filter(Chat.id == chat_id).first()
        if chat:
            chat.updated_at = datetime.utcnow()
            self.db.commit()
            
        return new_message

    def get_chat_messages(self, chat_id: int, user_id: int, company_id: int) -> List[Message]:
        chat = self.get_chat_by_id(chat_id, user_id, company_id)
        if not chat:
            return []
        return chat.messages