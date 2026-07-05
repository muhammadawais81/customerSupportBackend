"""OpenAI Realtime API WebSocket client (GA interface)."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Optional

import websockets
from websockets.asyncio.client import ClientConnection

from ...core.config import settings

logger = logging.getLogger(__name__)

RealtimeEventHandler = Callable[[dict[str, Any]], Awaitable[None]]

FATAL_REALTIME_ERROR_CODES = {
    "beta_api_shape_disabled",
    "missing_required_parameter",
    "model_not_found",
}

IGNORED_REALTIME_ERROR_CODES = {
    "response_cancel_not_active",
    "input_audio_buffer_commit_empty",
    "input_audio_buffer_commit_already_committed",
}

REALTIME_MODEL_FALLBACKS = (
    "gpt-realtime",
    "gpt-realtime-2025-08-28",
    "gpt-realtime-mini",
    "gpt-4o-realtime-preview-2024-12-17",
)


class RealtimeClient:
    """Maintains a persistent OpenAI Realtime GA session per voice connection."""

    def __init__(
        self,
        on_event: RealtimeEventHandler,
        language: str = "auto",
        voice: str | None = None,
        model: str | None = None,
    ):
        self._on_event = on_event
        self._language = language
        self._voice = voice or settings.OPENAI_REALTIME_VOICE
        self._model = model or settings.OPENAI_REALTIME_MODEL
        self._ws: Optional[ClientConnection] = None
        self._listener_task: Optional[asyncio.Task] = None
        self._connected = asyncio.Event()
        self._session_ready = asyncio.Event()
        self._closed = False
        self._speaking = False
        self._current_response_id: Optional[str] = None
        self._fatal_error: Optional[str] = None
        self._fatal_error_code: Optional[str] = None
        self._response_done = asyncio.Event()

    @property
    def is_connected(self) -> bool:
        return self._ws is not None and self._connected.is_set()

    @property
    def is_speaking(self) -> bool:
        return self._speaking

    @property
    def fatal_error(self) -> Optional[str]:
        return self._fatal_error

    async def connect(self) -> None:
        if self.is_connected:
            return
        if self._fatal_error:
            raise ConnectionError(self._fatal_error)

        candidates = self._get_model_candidates()
        last_error: Optional[Exception] = None

        for model in candidates:
            try:
                await self._connect_with_model(model)
                return
            except ConnectionError as exc:
                last_error = exc
                fatal_code = self._fatal_error_code
                await self.close()
                self._fatal_error = None
                self._fatal_error_code = None
                if fatal_code and fatal_code != "model_not_found":
                    break
                logger.warning("Realtime model %s failed, trying next candidate", model)

        raise ConnectionError(
            last_error.args[0] if last_error and last_error.args
            else "Failed to connect to OpenAI Realtime API"
        )

    def _get_model_candidates(self) -> list[str]:
        configured = self._model.strip()
        candidates: list[str] = []
        if configured:
            candidates.append(configured)
        for model in REALTIME_MODEL_FALLBACKS:
            if model not in candidates:
                candidates.append(model)
        return candidates

    async def _connect_with_model(self, model: str) -> None:
        self._model = model
        self._fatal_error = None
        self._fatal_error_code = None
        url = f"{settings.OPENAI_REALTIME_URL}?model={model}"
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
        }

        self._closed = False
        self._session_ready.clear()
        self._ws = await websockets.connect(
            url,
            additional_headers=headers,
            ping_interval=20,
            ping_timeout=20,
            max_size=16 * 1024 * 1024,
        )
        self._connected.set()
        self._listener_task = asyncio.create_task(self._listen())
        await self._configure_session()
        try:
            await asyncio.wait_for(
                self._session_ready.wait(),
                timeout=settings.VOICE_STT_TIMEOUT,
            )
        except asyncio.TimeoutError as exc:
            await self.close()
            raise ConnectionError("OpenAI Realtime session configuration timed out") from exc
        if self._fatal_error:
            await self.close()
            raise ConnectionError(self._fatal_error)
        logger.info("OpenAI Realtime connected model=%s", self._model)

    async def reconnect(self) -> None:
        if self._fatal_error:
            raise ConnectionError(self._fatal_error)
        await self.close()
        for attempt in range(1, settings.REALTIME_RECONNECT_MAX_ATTEMPTS + 1):
            try:
                await asyncio.sleep(settings.REALTIME_RECONNECT_DELAY_SECONDS * attempt)
                await self.connect()
                logger.info("OpenAI Realtime reconnected attempt=%d", attempt)
                return
            except Exception as exc:
                logger.warning(
                    "OpenAI Realtime reconnect failed attempt=%d error=%s",
                    attempt,
                    exc,
                )
        raise ConnectionError("Failed to reconnect to OpenAI Realtime API")

    async def close(self) -> None:
        self._closed = True
        self._connected.clear()
        self._session_ready.clear()
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except (asyncio.CancelledError, Exception):
                pass
            self._listener_task = None
        if self._ws:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None
        self._speaking = False
        self._current_response_id = None
        self._response_done.set()

    async def send(self, payload: dict[str, Any]) -> None:
        if not self._ws:
            raise ConnectionError("Realtime client is not connected")
        await self._ws.send(json.dumps(payload))

    async def append_audio(self, encoded_audio: str) -> None:
        await self.send(
            {
                "type": "input_audio_buffer.append",
                "audio": encoded_audio,
            }
        )

    async def clear_audio_buffer(self) -> None:
        await self.send({"type": "input_audio_buffer.clear"})

    async def commit_audio_buffer(self) -> None:
        """Best-effort commit; ignored when server VAD already committed the buffer."""
        try:
            await self.send({"type": "input_audio_buffer.commit"})
        except Exception as exc:
            logger.debug("input_audio_buffer.commit skipped: %s", exc)

    async def cancel_response(self) -> None:
        if not self._speaking and not self._current_response_id:
            return
        await self.send({"type": "response.cancel"})
        self._speaking = False
        self._current_response_id = None
        self._response_done.set()

    async def speak_text(self, text: str, language: str = "auto") -> None:
        if not text.strip():
            return

        language_instruction = (
            "Detect the language automatically and speak in the same language as the text."
            if language == "auto"
            else f"Speak in {language}."
        )

        await self.send(
            {
                "type": "response.create",
                "response": {
                    "output_modalities": ["audio"],
                    "instructions": (
                        "You are a text-to-speech engine for a customer support agent. "
                        "Speak the user message aloud exactly without adding or removing words. "
                        f"{language_instruction}"
                    ),
                    "input": [
                        {
                            "type": "message",
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_text",
                                    "text": text,
                                }
                            ],
                        }
                    ],
                },
            }
        )
        self._speaking = True
        self._response_done.clear()
        try:
            await asyncio.wait_for(
                self._response_done.wait(),
                timeout=settings.VOICE_TTS_TIMEOUT,
            )
        except asyncio.TimeoutError:
            logger.warning("Realtime TTS response timed out after %ss", settings.VOICE_TTS_TIMEOUT)
            self._speaking = False
            self._current_response_id = None

    async def _configure_session(self) -> None:
        transcription_config: dict[str, Any] = {
            "model": settings.OPENAI_REALTIME_TRANSCRIPTION_MODEL,
        }
        if self._language != "auto":
            transcription_config["language"] = self._language

        await self.send(
            {
                "type": "session.update",
                "session": {
                    "type": "realtime",
                    "instructions": (
                        "You are the audio interface for a customer support voice assistant. "
                        "Transcribe user speech accurately. Support English, Urdu, Hindi, Arabic, "
                        "Spanish, French, and German. Do not answer questions yourself."
                    ),
                    "output_modalities": ["audio"],
                    "audio": {
                        "input": {
                            "format": {
                                "type": "audio/pcm",
                                "rate": settings.REALTIME_SAMPLE_RATE,
                            },
                            "transcription": transcription_config,
                            "turn_detection": {
                                "type": "server_vad",
                                "threshold": settings.REALTIME_VAD_THRESHOLD,
                                "prefix_padding_ms": settings.REALTIME_VAD_PREFIX_PADDING_MS,
                                "silence_duration_ms": settings.REALTIME_VAD_SILENCE_DURATION_MS,
                                "create_response": False,
                                "interrupt_response": False,
                            },
                        },
                        "output": {
                            "format": {
                                "type": "audio/pcm",
                                "rate": settings.REALTIME_SAMPLE_RATE,
                            },
                            "voice": self._voice,
                        },
                    },
                },
            }
        )

    async def _listen(self) -> None:
        assert self._ws is not None
        try:
            async for raw_message in self._ws:
                if self._closed:
                    break
                try:
                    event = json.loads(raw_message)
                except json.JSONDecodeError:
                    logger.warning("Invalid JSON from OpenAI Realtime")
                    continue
                await self._handle_event(event)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            if not self._closed:
                logger.exception("OpenAI Realtime listener error: %s", exc)
                await self._on_event(
                    {
                        "type": "realtime.error",
                        "error": {"message": str(exc)},
                        "recoverable": True,
                    }
                )
        finally:
            self._connected.clear()

    def _mark_fatal_error(self, message: str, code: Optional[str] = None) -> None:
        self._fatal_error = message
        self._fatal_error_code = code
        logger.error("OpenAI Realtime fatal error code=%s message=%s", code, message)

    async def _handle_event(self, event: dict[str, Any]) -> None:
        event_type = event.get("type", "")

        if event_type in {"session.created", "session.updated"}:
            self._session_ready.set()
        elif event_type == "response.created":
            response = event.get("response", {})
            self._current_response_id = response.get("id")
            self._speaking = True
        elif event_type in {"response.done", "response.cancelled"}:
            self._speaking = False
            self._current_response_id = None
            self._response_done.set()
        elif event_type == "error":
            error = event.get("error", {})
            code = error.get("code")
            message = error.get("message", "Realtime API error")
            if code in IGNORED_REALTIME_ERROR_CODES:
                logger.debug("OpenAI Realtime ignored error: %s", event)
                return
            logger.error("OpenAI Realtime error event: %s", event)
            if code in FATAL_REALTIME_ERROR_CODES:
                self._mark_fatal_error(message, code)
                self._session_ready.set()
                await self._on_event(
                    {
                        "type": "realtime.error",
                        "error": error,
                        "recoverable": False,
                    }
                )
                return

        await self._on_event(event)
