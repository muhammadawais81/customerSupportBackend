"""Realtime voice orchestration service."""

from __future__ import annotations

import asyncio
import logging
import re
import time
from typing import Any, AsyncGenerator, Optional

from fastapi import WebSocket
from sqlalchemy.orm import Session

from ...core.config import settings
from ...db.session import SessionLocal
from ...models import MessageRole
from ...repositories.chat_repository import ChatRepository
from ...services.chat_service import ChatService
from ...services.rag_service import RAGService, SYSTEM_PROMPT
from .audio_stream import AudioStream, AudioStreamError
from .connection_manager import ActiveVoiceConnection, connection_manager
from .realtime_client import RealtimeClient
from .voice_session import ConversationState, ConnectionStatus, VoiceSession

logger = logging.getLogger(__name__)

SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?؟。！？])\s+")
MIN_SPEECH_CHUNK_CHARS = settings.REALTIME_SPEECH_CHUNK_CHARS
SPEECH_FLUSH_MS = settings.REALTIME_SPEECH_FLUSH_MS


class RealtimeVoiceService:
    """Coordinates frontend WebSocket, OpenAI Realtime, RAG, and chat memory."""

    def __init__(self, connection: ActiveVoiceConnection):
        self._connection = connection
        self._session = connection.session
        self._websocket = connection.websocket
        self._audio_stream = AudioStream()
        self._realtime = RealtimeClient(
            on_event=self._handle_realtime_event,
            language=self._session.language,
        )
        self._generation_task: Optional[asyncio.Task] = None
        self._speech_queue: asyncio.Queue[str] = asyncio.Queue()
        self._speech_worker_task: Optional[asyncio.Task] = None
        self._db: Optional[Session] = None
        self._chat_service: Optional[ChatService] = None
        self._running = False
        self._processed_transcript_item_ids: set[str] = set()
        self._speech_buffer_started_at: Optional[float] = None
        self._pending_user_transcript = ""
        self._transcript_watchdog_task: Optional[asyncio.Task] = None

    @property
    def session(self) -> VoiceSession:
        return self._session

    async def start(self) -> None:
        self._db = SessionLocal()
        self._chat_service = ChatService(self._db)
        self._running = True
        self._speech_worker_task = asyncio.create_task(self._speech_worker())
        await self._realtime.connect()
        self._session.set_connection(ConnectionStatus.CONNECTED)
        self._session.set_state(ConversationState.LISTENING)
        await self._emit(
            {
                "type": "session.ready",
                "session": self._session.to_client_dict(),
            }
        )
        logger.info(
            "Realtime voice session started session_id=%s chat_session_id=%d",
            self._session.session_id,
            self._session.chat_session_id,
        )

    async def stop(self) -> None:
        self._running = False
        if self._transcript_watchdog_task and not self._transcript_watchdog_task.done():
            self._transcript_watchdog_task.cancel()
        await self._cancel_generation()
        if self._speech_worker_task:
            self._speech_worker_task.cancel()
            try:
                await self._speech_worker_task
            except asyncio.CancelledError:
                pass
        await self._realtime.close()
        if self._db:
            self._db.close()
            self._db = None
        self._session.set_connection(ConnectionStatus.DISCONNECTED)
        self._session.set_state(ConversationState.IDLE)
        logger.info(
            "Realtime voice session stopped session_id=%s",
            self._session.session_id,
        )

    async def handle_client_message(self, message: dict[str, Any]) -> None:
        message_type = message.get("type")
        if message_type == "audio.append":
            await self._handle_audio_append(message)
        elif message_type == "audio.commit":
            await self._handle_audio_commit()
        elif message_type == "session.ping":
            await self._emit({"type": "session.pong"})
        elif message_type == "session.stop":
            await self.stop()
        else:
            await self._emit_error(f"Unsupported message type: {message_type}")

    async def _handle_audio_append(self, message: dict[str, Any]) -> None:
        encoded_audio = message.get("audio")
        if not encoded_audio:
            await self._emit_error("Missing audio payload")
            return

        try:
            audio_bytes = self._audio_stream.decode_audio_delta(encoded_audio)
            payload = self._audio_stream.encode_append_payload(audio_bytes)
            await self._realtime.append_audio(payload)
            if self._session.conversation_state != ConversationState.SPEAKING:
                self._session.set_state(ConversationState.LISTENING)
        except AudioStreamError as exc:
            await self._emit_error(str(exc))

    async def _handle_realtime_event(self, event: dict[str, Any]) -> None:
        event_type = event.get("type", "")

        if event_type == "input_audio_buffer.speech_started":
            await self._handle_speech_started()
        elif event_type == "input_audio_buffer.speech_stopped":
            await self._handle_speech_stopped()
        elif event_type == "conversation.item.input_audio_transcription.completed":
            await self._handle_user_transcript(event)
        elif event_type == "conversation.item.input_audio_transcription.delta":
            await self._handle_user_transcript_delta(event)
        elif event_type == "conversation.item.done":
            await self._handle_conversation_item_done(event)
        elif event_type in {
            "response.audio.delta",
            "response.output_audio.delta",
        }:
            await self._emit(
                {
                    "type": "assistant.audio.delta",
                    "audio": event.get("delta", ""),
                    "format": "pcm16",
                    "sample_rate": self._audio_stream.sample_rate,
                }
            )
        elif event_type in {
            "response.audio_transcript.delta",
            "response.output_audio_transcript.delta",
        }:
            await self._emit(
                {
                    "type": "assistant.transcript.delta",
                    "text": event.get("delta", ""),
                    "delta": event.get("delta", ""),
                }
            )
        elif event_type == "response.done":
            self._session.set_state(ConversationState.LISTENING)
            await self._emit({"type": "assistant.done"})
        elif event_type == "realtime.error":
            recoverable = bool(event.get("recoverable", True))
            message = str(event.get("error", {}).get("message", "Realtime error"))
            if recoverable:
                await self._recover_realtime(message)
            else:
                await self._emit_error(message)
        elif event_type == "error":
            error = event.get("error", {})
            code = error.get("code", "")
            message = error.get("message", "Realtime API error")
            if code == "response_cancel_not_active":
                return
            if code in {
                "input_audio_buffer_commit_empty",
                "input_audio_buffer_commit_already_committed",
            }:
                return
            if code == "model_not_found":
                await self._emit_error(
                    f"{message} Set OPENAI_REALTIME_MODEL=gpt-realtime in .env and restart."
                )
            else:
                await self._emit_error(message)

    async def _handle_speech_started(self) -> None:
        self._session.speech_started_at = time.perf_counter()
        should_interrupt = (
            self._session.conversation_state == ConversationState.SPEAKING
            or self._realtime.is_speaking
            or (
                self._generation_task is not None
                and not self._generation_task.done()
            )
        )
        if should_interrupt:
            self._session.interruption_count += 1
            logger.info(
                "Voice interruption detected session_id=%s count=%d",
                self._session.session_id,
                self._session.interruption_count,
            )
            await self._interrupt_assistant()
        self._session.set_state(ConversationState.LISTENING)
        await self._emit({"type": "user.speech.started"})

    async def _handle_speech_stopped(self) -> None:
        duration_ms = 0.0
        if self._session.speech_started_at:
            duration_ms = (time.perf_counter() - self._session.speech_started_at) * 1000
        logger.info(
            "User speech stopped session_id=%s duration_ms=%.1f",
            self._session.session_id,
            duration_ms,
        )
        self._session.set_state(ConversationState.PROCESSING)
        await self._emit(
            {
                "type": "user.speech.stopped",
                "duration_ms": round(duration_ms, 1),
            }
        )
        self._schedule_transcript_watchdog()

    async def _handle_audio_commit(self) -> None:
        # Frontend always sends audio.commit after speech_stopped. Server VAD already
        # committed the buffer, so this is best-effort and must not surface errors.
        await self._realtime.commit_audio_buffer()
        self._schedule_transcript_watchdog()

    def _schedule_transcript_watchdog(self) -> None:
        if self._transcript_watchdog_task and not self._transcript_watchdog_task.done():
            self._transcript_watchdog_task.cancel()
        self._transcript_watchdog_task = asyncio.create_task(
            self._transcript_watchdog(),
            name=f"voice-transcript-watchdog-{self._session.session_id}",
        )

    async def _transcript_watchdog(self) -> None:
        await asyncio.sleep(4.0)
        if self._generation_task and not self._generation_task.done():
            return
        pending = self._pending_user_transcript.strip()
        if not pending:
            return
        logger.info(
            "Using partial transcript fallback session_id=%s chars=%d",
            self._session.session_id,
            len(pending),
        )
        await self._handle_user_transcript(
            {
                "transcript": pending,
                "item_id": f"partial-{int(time.time() * 1000)}",
            }
        )

    async def _handle_user_transcript_delta(self, event: dict[str, Any]) -> None:
        delta = event.get("delta") or ""
        if not delta:
            return
        self._pending_user_transcript += delta
        await self._emit(
            {
                "type": "user.transcript.delta",
                "delta": delta,
                "text": delta,
            }
        )

    async def _handle_user_transcript(self, event: dict[str, Any]) -> None:
        item_id = str(event.get("item_id") or "")
        if item_id and item_id in self._processed_transcript_item_ids:
            return

        transcript = (event.get("transcript") or "").strip()
        if not transcript:
            return

        if item_id:
            self._processed_transcript_item_ids.add(item_id)

        self._pending_user_transcript = ""
        if self._transcript_watchdog_task and not self._transcript_watchdog_task.done():
            self._transcript_watchdog_task.cancel()

        self._session.detected_language = event.get("language") or self._session.detected_language
        if self._session.detected_language and self._session.detected_language != "auto":
            await self._emit(
                {
                    "type": "language.detected",
                    "language": self._session.detected_language,
                }
            )
        logger.info(
            "User transcript received session_id=%s chars=%d",
            self._session.session_id,
            len(transcript),
        )
        await self._emit(
            {
                "type": "user.transcript.final",
                "text": transcript,
                "transcript": transcript,
                "language": self._session.detected_language,
            }
        )
        asyncio.create_task(
            self._start_generation(transcript),
            name=f"voice-gen-{self._session.session_id}",
        )

    def _persist_user_message(self, transcript: str) -> list[dict[str, str]]:
        db = SessionLocal()
        try:
            repo = ChatRepository(db)
            repo.add_message(
                self._session.chat_session_id,
                MessageRole.USER,
                transcript,
            )
            chat = repo.get_chat_by_id(
                self._session.chat_session_id,
                self._session.user_id,
                self._session.company_id,
            )
            if not chat:
                return []
            return [
                {"role": msg.role.value, "content": msg.content}
                for msg in chat.messages
            ]
        finally:
            db.close()

    def _persist_assistant_message(
        self,
        content: str,
        sources: list[dict[str, Any]],
    ) -> None:
        db = SessionLocal()
        try:
            repo = ChatRepository(db)
            repo.add_message(
                self._session.chat_session_id,
                MessageRole.ASSISTANT,
                content,
                sources,
            )
        finally:
            db.close()

    async def _stream_voice_chat(self, transcript: str) -> AsyncGenerator[str, None]:
        """Stream RAG tokens without blocking the realtime WebSocket event loop."""
        rag = RAGService()

        chat_history = await asyncio.to_thread(self._persist_user_message, transcript)
        if not chat_history:
            raise ValueError("Chat session not found or access denied")

        [query_embedding] = await rag.embedding_service.get_embeddings([transcript])

        def query_pinecone() -> Any:
            return rag.index.query(
                vector=query_embedding,
                top_k=rag.top_k,
                filter={"company_id": self._session.company_id},
                include_metadata=True,
            )

        results = await asyncio.to_thread(query_pinecone)

        context_chunks: list[dict[str, Any]] = []
        for match in results["matches"]:
            context_chunks.append(
                {
                    "id": match["id"],
                    "score": match["score"],
                    "text": match["metadata"]["text"],
                    "original_filename": match["metadata"]["original_filename"],
                    "chunk_index": match["metadata"]["chunk_index"],
                }
            )

        context_str = rag.build_context_string(context_chunks)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": context_str},
            *chat_history,
        ]

        stream = await rag.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=messages,
            stream=True,
        )

        full_response = ""
        async for chunk in stream:
            token = chunk.choices[0].delta.content
            if token:
                full_response += token
                yield token

        await asyncio.to_thread(
            self._persist_assistant_message,
            full_response,
            context_chunks,
        )

    async def _handle_conversation_item_done(self, event: dict[str, Any]) -> None:
        item = event.get("item") or {}
        if item.get("role") != "user":
            return

        item_id = str(item.get("id") or "")
        if item_id and item_id in self._processed_transcript_item_ids:
            return

        transcript = ""
        for content in item.get("content") or []:
            if content.get("type") == "input_audio":
                transcript = (content.get("transcript") or "").strip()
                if transcript:
                    break

        if not transcript:
            return

        await self._handle_user_transcript(
            {
                "item_id": item_id,
                "transcript": transcript,
                "language": self._session.detected_language,
            }
        )

    async def _start_generation(self, transcript: str) -> None:
        self._cancel_generation_nowait()
        self._session.response_started_at = time.perf_counter()
        self._session.set_state(ConversationState.PROCESSING)
        logger.info(
            "Starting voice generation session_id=%s transcript=%r",
            self._session.session_id,
            transcript[:120],
        )
        self._generation_task = asyncio.create_task(
            self._generate_response(transcript),
            name=f"voice-gen-task-{self._session.session_id}",
        )

    async def _generate_response(self, transcript: str) -> None:
        start = time.perf_counter()
        full_response = ""
        speech_buffer = ""
        self._speech_buffer_started_at = None
        first_token_logged = False

        try:
            async for token in self._stream_voice_chat(transcript):
                if not self._running:
                    return
                if self._session.conversation_state == ConversationState.INTERRUPTED:
                    return

                if not first_token_logged:
                    first_token_logged = True
                    logger.info(
                        "First voice token session_id=%s ttft_ms=%.1f",
                        self._session.session_id,
                        (time.perf_counter() - start) * 1000,
                    )

                full_response += token
                speech_buffer += token
                if self._speech_buffer_started_at is None:
                    self._speech_buffer_started_at = time.perf_counter()
                await self._emit(
                    {
                        "type": "assistant.text.delta",
                        "text": token,
                        "delta": token,
                    }
                )

                if self._should_flush_speech_buffer(speech_buffer):
                    await self._speech_queue.put(speech_buffer.strip())
                    speech_buffer = ""
                    self._speech_buffer_started_at = None

            if speech_buffer.strip():
                await self._speech_queue.put(speech_buffer.strip())

            if not full_response.strip():
                await self._emit_error("AI returned an empty response. Please try again.")
                return

            latency_ms = (time.perf_counter() - start) * 1000
            logger.info(
                "Voice response generated session_id=%s latency_ms=%.1f chars=%d",
                self._session.session_id,
                latency_ms,
                len(full_response),
            )
            await self._emit(
                {
                    "type": "assistant.text.done",
                    "text": full_response,
                    "transcript": full_response,
                    "latency_ms": round(latency_ms, 1),
                }
            )
            await self._emit(
                {
                    "type": "assistant.response",
                    "text": full_response,
                    "response": full_response,
                }
            )
        except asyncio.CancelledError:
            logger.info("Voice generation cancelled session_id=%s", self._session.session_id)
            raise
        except Exception as exc:
            logger.exception("Voice generation failed session_id=%s", self._session.session_id)
            await self._emit_error(f"AI processing failed: {exc}")

    async def _speech_worker(self) -> None:
        while self._running:
            try:
                text = await asyncio.wait_for(self._speech_queue.get(), timeout=0.25)
            except asyncio.TimeoutError:
                continue
            try:
                if not text or not self._running:
                    continue
                if self._session.conversation_state == ConversationState.INTERRUPTED:
                    continue

                self._session.set_state(ConversationState.SPEAKING)
                await self._emit({"type": "assistant.speech.started"})
                language = self._session.detected_language or self._session.language
                await self._realtime.speak_text(text, language=language)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Speech worker error session_id=%s", self._session.session_id)
                await self._emit_error(f"Voice playback failed: {exc}")

    def _should_flush_speech_buffer(self, buffer: str) -> bool:
        if not buffer.strip():
            return False
        if len(buffer) >= MIN_SPEECH_CHUNK_CHARS:
            return (
                bool(SENTENCE_SPLIT_PATTERN.search(buffer))
                or buffer.endswith(("\n",))
                or len(buffer.split()) >= 4
            )
        if self._speech_buffer_started_at is None:
            return False
        elapsed_ms = (time.perf_counter() - self._speech_buffer_started_at) * 1000
        return elapsed_ms >= SPEECH_FLUSH_MS and len(buffer.split()) >= 2

    async def _interrupt_assistant(self) -> None:
        self._session.set_state(ConversationState.INTERRUPTED)
        await self._realtime.cancel_response()
        await self._cancel_generation()
        await self._drain_speech_queue()
        await self._realtime.clear_audio_buffer()
        self._session.set_state(ConversationState.LISTENING)
        await self._emit({"type": "interrupted"})

    def _cancel_generation_nowait(self) -> None:
        if self._generation_task and not self._generation_task.done():
            self._generation_task.cancel()
        self._generation_task = None

    async def _cancel_generation(self) -> None:
        if self._generation_task and not self._generation_task.done():
            self._generation_task.cancel()
            try:
                await asyncio.wait_for(self._generation_task, timeout=1.0)
            except (asyncio.CancelledError, asyncio.TimeoutError):
                pass
        self._generation_task = None

    async def _drain_speech_queue(self) -> None:
        while not self._speech_queue.empty():
            try:
                self._speech_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    async def _recover_realtime(self, reason: str) -> None:
        self._session.set_connection(ConnectionStatus.RECONNECTING)
        await self._emit(
            {
                "type": "connection.reconnecting",
                "message": reason,
            }
        )
        try:
            await self._realtime.reconnect()
            self._session.set_connection(ConnectionStatus.CONNECTED)
            await self._emit({"type": "connection.reconnected"})
        except Exception as exc:
            self._session.set_connection(ConnectionStatus.ERROR)
            await self._emit_error(f"Realtime recovery failed: {exc}")

    async def _emit(self, payload: dict[str, Any]) -> None:
        if self._connection.closed or not self._running:
            return
        payload.setdefault("session_id", self._session.session_id)
        payload.setdefault("state", self._session.conversation_state.value)
        try:
            await self._websocket.send_json(payload)
        except Exception:
            logger.debug(
                "Skipped websocket emit because client disconnected session_id=%s",
                self._session.session_id,
            )

    async def emit_error(self, message: str) -> None:
        await self._emit_error(message)

    async def _emit_error(self, message: str) -> None:
        logger.error("Voice session error session_id=%s: %s", self._session.session_id, message)
        await self._emit({"type": "error", "message": message})


async def create_voice_service(connection: ActiveVoiceConnection) -> RealtimeVoiceService:
    return RealtimeVoiceService(connection)
