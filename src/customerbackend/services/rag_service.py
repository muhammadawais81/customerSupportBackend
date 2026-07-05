from typing import List, Dict, Any, AsyncGenerator
import openai
from ..core.config import settings
from .embedding_service import EmbeddingService
from .pinecone_service import PineconeService

SYSTEM_PROMPT = """You are an AI Customer Support Agent. 

Always answer using company knowledge. 
Never invent information.
If the answer is not available, clearly state that you couldn't find it.
Do not guess.
Be professional.
Be polite.
Do NOT mention or cite any sources or documents in your answer."""

class RAGService:
    def __init__(self):
        self.openai_client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self.embedding_service = EmbeddingService()
        self.pinecone_service = PineconeService()
        self.index = self.pinecone_service.index
        self.top_k = 5

    async def retrieve_context(self, query: str, company_id: int) -> List[Dict[str, Any]]:
        # Generate embedding for query
        [query_embedding] = await self.embedding_service.get_embeddings([query])
        
        # Search Pinecone with company_id filter
        results = self.index.query(
            vector=query_embedding,
            top_k=self.top_k,
            filter={"company_id": company_id},
            include_metadata=True
        )
        
        context_chunks = []
        for match in results["matches"]:
            chunk = {
                "id": match["id"],
                "score": match["score"],
                "text": match["metadata"]["text"],
                "original_filename": match["metadata"]["original_filename"],
                "chunk_index": match["metadata"]["chunk_index"]
            }
            context_chunks.append(chunk)
        
        return context_chunks

    def build_context_string(self, context_chunks: List[Dict[str, Any]]) -> str:
        context_str = "Here are the relevant company documents:\n\n"
        for i, chunk in enumerate(context_chunks, 1):
            context_str += f"Chunk {i} (Document: {chunk['original_filename']}, Chunk Index: {chunk['chunk_index']})\n"
            context_str += f"{chunk['text']}\n\n"
        return context_str

    async def stream_chat_completion(
        self,
        query: str,
        chat_history: List[Dict[str, str]],
        company_id: int
    ) -> tuple[AsyncGenerator[str, None], List[Dict[str, Any]]]:
        # Retrieve context
        context_chunks = await self.retrieve_context(query, company_id)
        context_str = self.build_context_string(context_chunks)
        
        # Build messages
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": context_str}
        ]
        
        # Add chat history
        messages.extend(chat_history)
        
        # Add current user query
        messages.append({"role": "user", "content": query})
        
        async def generate():
            stream = await self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                stream=True
            )
            
            async for chunk in stream:
                if chunk.choices[0].delta.content is not None:
                    yield chunk.choices[0].delta.content
        
        return generate(), context_chunks