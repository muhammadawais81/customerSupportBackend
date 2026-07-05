import asyncio
from typing import List
from fastapi import UploadFile
from sqlalchemy.orm import Session
from ..models import Document, DocumentStatus
from ..repositories import DocumentRepository
from .storage_service import StorageService
from .parser_service import ParserService
from .chunk_service import ChunkService
from .embedding_service import EmbeddingService
from .pinecone_service import PineconeService
from ..core.config import settings
from ..db.session import SessionLocal
import logging

logger = logging.getLogger(__name__)

class DocumentService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = DocumentRepository(db)
        self.storage_service = StorageService()
        self.parser_service = ParserService()
        self.chunk_service = ChunkService()
        self.embedding_service = EmbeddingService()
        self.pinecone_service = PineconeService()

    async def upload_documents(self, files: List[UploadFile], company_id: int) -> List[Document]:
        documents = []
        for file in files:
            # Validate file
            if not file.filename:
                raise ValueError("Filename is required")
            file_extension = file.filename.split(".")[-1].lower()
            if file_extension not in settings.SUPPORTED_FILE_TYPES:
                raise ValueError(f"Unsupported file type: {file_extension}")
            
            # Check file size
            file.file.seek(0, 2)  # Seek to end
            file_size = file.file.tell()
            file.file.seek(0)  # Seek back to start
            
            if file_size > settings.MAX_FILE_SIZE:
                raise ValueError(f"File too large: {file.filename}. Max size is {settings.MAX_FILE_SIZE} bytes")
            
            # Save file
            stored_filename, storage_path, file_type = self.storage_service.save_file(file, company_id)
            
            # Create document record
            document = Document(
                company_id=company_id,
                original_filename=file.filename,
                stored_filename=stored_filename,
                file_size=file_size,
                file_type=file_type,
                storage_path=storage_path,
                status=DocumentStatus.UPLOADED
            )
            document = self.repository.create(document)
            documents.append(document)
            
            # Start processing in background
            asyncio.create_task(self._process_document(document.id))
        
        return documents

    async def _process_document(self, document_id: int):
        """Process document asynchronously"""
        db = SessionLocal()
        try:
            repository = DocumentRepository(db)
            document = repository.get_by_id(document_id)
            if not document:
                logger.error(f"Document {document_id} not found")
                return
            
            # Update status to processing
            repository.update_status(document_id, DocumentStatus.PROCESSING)
            
            # Extract text
            text = self.parser_service.extract_text(document.storage_path, document.file_type)
            
            # Split into chunks
            chunks = self.chunk_service.split_text(text, document_id, document.company_id)
            
            # Get embeddings
            chunk_texts = [chunk.text for chunk in chunks]
            embeddings = await self.embedding_service.get_embeddings(chunk_texts)
            
            # Upsert to Pinecone
            document_metadata = {
                "original_filename": document.original_filename,
                "file_type": document.file_type,
                "created_at": document.created_at
            }
            await self.pinecone_service.upsert_chunks(chunks, embeddings, document_metadata)
            
            # Update status to completed
            repository.update_status(document_id, DocumentStatus.COMPLETED)
            logger.info(f"Document {document_id} processed successfully")
        
        except Exception as e:
            logger.error(f"Error processing document {document_id}: {str(e)}")
            # Create new repository for update in case db is closed
            new_db = SessionLocal()
            try:
                new_repository = DocumentRepository(new_db)
                new_repository.update_status(document_id, DocumentStatus.FAILED)
            finally:
                new_db.close()
        finally:
            db.close()

    async def get_all_documents(self, company_id: int) -> List[Document]:
        return self.repository.get_all(company_id)

    async def get_document(self, document_id: int, company_id: int) -> Document:
        document = self.repository.get_by_id(document_id, company_id)
        if not document:
            raise ValueError("Document not found")
        return document

    async def delete_document(self, document_id: int, company_id: int) -> bool:
        document = self.repository.get_by_id(document_id, company_id)
        if not document:
            raise ValueError("Document not found")
        
        # Delete from Pinecone
        await self.pinecone_service.delete_document_chunks(document_id, company_id)
        
        # Delete file from storage
        self.storage_service.delete_file(document.storage_path)
        
        # Delete from database
        return self.repository.delete(document_id)

    async def reprocess_document(self, document_id: int, company_id: int) -> Document:
        document = await self.get_document(document_id, company_id)
        
        # Delete old chunks from Pinecone
        await self.pinecone_service.delete_document_chunks(document_id, company_id)
        
        # Reprocess
        asyncio.create_task(self._process_document(document_id))
        
        return document
