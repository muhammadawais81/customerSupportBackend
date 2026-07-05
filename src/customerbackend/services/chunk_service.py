from typing import List, Dict
from ..core.config import settings

class Chunk:
    def __init__(self, chunk_id: str, document_id: int, company_id: int, chunk_index: int, text: str):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.company_id = company_id
        self.chunk_index = chunk_index
        self.text = text

class ChunkService:
    def __init__(self):
        self.chunk_size = settings.CHUNK_SIZE
        self.chunk_overlap = settings.CHUNK_OVERLAP

    def split_text(self, text: str, document_id: int, company_id: int) -> List[Chunk]:
        chunks = []
        start = 0
        index = 0
        text_length = len(text)

        while start < text_length:
            end = start + self.chunk_size
            chunk_text = text[start:end]
            
            chunk = Chunk(
                chunk_id=f"{company_id}_{document_id}_{index}",
                document_id=document_id,
                company_id=company_id,
                chunk_index=index,
                text=chunk_text
            )
            chunks.append(chunk)
            
            start = end - self.chunk_overlap
            index += 1

        return chunks
