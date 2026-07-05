from typing import List, Dict, Any
import pinecone
from datetime import datetime
from ..core.config import settings
from .chunk_service import Chunk

class PineconeService:
    def __init__(self):
        self.pc = pinecone.Pinecone(api_key=settings.PINECONE_API_KEY)
        self.index_name = settings.PINECONE_INDEX_NAME
        self.index = self.pc.Index(self.index_name)

    async def upsert_chunks(self, chunks: List[Chunk], embeddings: List[List[float]], document_metadata: Dict[str, Any]):
        """
        Upsert chunks with embeddings into Pinecone index
        """
        vectors = []
        for chunk, embedding in zip(chunks, embeddings):
            metadata = {
                "company_id": chunk.company_id,
                "document_id": chunk.document_id,
                "chunk_id": chunk.chunk_id,
                "chunk_index": chunk.chunk_index,
                "original_filename": document_metadata["original_filename"],
                "text": chunk.text,
                "file_type": document_metadata["file_type"],
                "created_at": document_metadata["created_at"].isoformat() if hasattr(document_metadata["created_at"], "isoformat") else str(document_metadata["created_at"])
            }
            vectors.append({
                "id": chunk.chunk_id,
                "values": embedding,
                "metadata": metadata
            })
        
        # Upsert in batches
        batch_size = 100
        for i in range(0, len(vectors), batch_size):
            batch = vectors[i:i + batch_size]
            self.index.upsert(vectors=batch)

    async def delete_document_chunks(self, document_id: int, company_id: int):
        """
        Delete all chunks for a document
        """
        # Delete by prefix {company_id}_{document_id}_
        self.index.delete(filter={
            "document_id": document_id,
            "company_id": company_id
        })
