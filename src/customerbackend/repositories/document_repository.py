from typing import List, Optional
from sqlalchemy.orm import Session
from ..models import Document, DocumentStatus
from datetime import datetime

class DocumentRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, document: Document) -> Document:
        self.db.add(document)
        self.db.commit()
        self.db.refresh(document)
        return document

    def get_by_id(self, document_id: int, company_id: Optional[int] = None) -> Optional[Document]:
        query = self.db.query(Document).filter(Document.id == document_id)
        if company_id:
            query = query.filter(Document.company_id == company_id)
        return query.first()

    def get_all(self, company_id: int) -> List[Document]:
        return self.db.query(Document).filter(Document.company_id == company_id).all()

    def update_status(self, document_id: int, status: DocumentStatus) -> Optional[Document]:
        document = self.get_by_id(document_id)
        if document:
            document.status = status
            document.updated_at = datetime.utcnow()
            self.db.commit()
            self.db.refresh(document)
        return document

    def delete(self, document_id: int) -> bool:
        document = self.get_by_id(document_id)
        if document:
            self.db.delete(document)
            self.db.commit()
            return True
        return False
