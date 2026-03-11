"""Deepgram real-time speech-to-text streaming.

Uses Deepgram's WebSocket live transcription API directly via the
`websockets` library, compatible with all Deepgram SDK versions.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import AsyncIterator, Callable, Optional

import websockets
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from websockets import ClientConnection as WebSocketClientProtocol
else:
    WebSocketClientProtocol = object

from ai_receptionist.config import get_settings

logger = logging.getLogger(__name__)

DEEPGRAM_WS_URL = "wss://api.deepgram.com/v1/listen"


class TranscriptSegment:
    """A single transcribed segment from the caller."""

    def __init__(self, text: str, is_final: bool, confidence: float = 0.0):
        self.text = text
        self.is_final = is_final
        self.confidence = confidence

    def __repr__(self) -> str:
        return f"<Segment final={self.is_final} text={self.text!r}>"


class DeepgramSTT:
    """
    Real-time speech-to-text using Deepgram's WebSocket API.

    Streams mu-law audio from Twilio → Deepgram and yields
    final transcripts for processing by the agent.

    Usage:
        stt = DeepgramSTT()
        await stt.connect()
        await stt.send_base64_audio(b64_chunk)
        async for segment in stt.transcripts():
            if segment.is_final:
                process(segment.text)
        await stt.disconnect()
    """

    def __init__(self):
        settings = get_settings()
        self._api_key = settings.deepgram_api_key
        self._model = settings.deepgram_model
        self._language = settings.deepgram_language
        self._ws: Optional[WebSocketClientProtocol] = None
        self._transcript_queue: asyncio.Queue[TranscriptSegment] = asyncio.Queue()
        self._running = False
        self._receiver_task: Optional[asyncio.Task] = None

    async def __aenter__(self) -> "DeepgramSTT":
        await self.connect()
        return self

    async def __aexit__(self, *_) -> None:
        await self.disconnect()

    async def connect(self) -> None:
        """Open WebSocket connection to Deepgram live transcription."""
        params = {
            "model": self._model,
            "language": self._language,
            "encoding": "mulaw",
            "sample_rate": "8000",
            "channels": "1",
            "smart_format": "true",
            "endpointing": "500",
            "utterance_end_ms": "1500",
            "interim_results": "true",
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        url = f"{DEEPGRAM_WS_URL}?{query}"

        headers = {"Authorization": f"Token {self._api_key}"}

        self._ws = await websockets.connect(url, extra_headers=headers)
        self._running = True

        # Start background receiver
        self._receiver_task = asyncio.create_task(self._receive_loop())
        logger.info(
            "Deepgram STT connected (model=%s, lang=%s)", self._model, self._language
        )

    async def send_audio(self, audio_bytes: bytes) -> None:
        """Send raw mu-law audio bytes to Deepgram."""
        if self._ws and self._running:
            await self._ws.send(audio_bytes)

    async def send_base64_audio(self, b64_audio: str) -> None:
        """Decode base64 audio (from Twilio) and send to Deepgram."""
        audio_bytes = base64.b64decode(b64_audio)
        await self.send_audio(audio_bytes)

    async def transcripts(self) -> AsyncIterator[TranscriptSegment]:
        """Async iterator yielding transcript segments as they arrive."""
        while self._running or not self._transcript_queue.empty():
            try:
                segment = await asyncio.wait_for(
                    self._transcript_queue.get(), timeout=0.1
                )
                yield segment
            except asyncio.TimeoutError:
                continue

    async def disconnect(self) -> None:
        """Close the Deepgram WebSocket connection."""
        self._running = False
        if self._receiver_task:
            self._receiver_task.cancel()
            try:
                await self._receiver_task
            except asyncio.CancelledError:
                pass
        if self._ws:
            # Send CloseStream message
            try:
                await self._ws.send(json.dumps({"type": "CloseStream"}))
            except Exception:
                pass
            await self._ws.close()
            self._ws = None
        logger.info("Deepgram STT disconnected")

    async def _receive_loop(self) -> None:
        """Background task that receives and parses Deepgram WebSocket messages."""
        try:
            async for raw_message in self._ws:
                if not self._running:
                    break
                await self._parse_message(raw_message)
        except websockets.exceptions.ConnectionClosedOK:
            logger.debug("Deepgram WebSocket closed normally")
        except websockets.exceptions.ConnectionClosedError as e:
            logger.error("Deepgram WebSocket error: %s", e)
        except asyncio.CancelledError:
            pass
        finally:
            self._running = False

    async def _parse_message(self, raw: str | bytes) -> None:
        """Parse a Deepgram WebSocket message and enqueue transcript segments."""
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return

        msg_type = data.get("type", "")

        if msg_type == "Results":
            channel = data.get("channel", {})
            alternatives = channel.get("alternatives", [])
            if not alternatives:
                return

            transcript = alternatives[0].get("transcript", "").strip()
            if not transcript:
                return

            is_final = data.get("is_final", False)
            confidence = alternatives[0].get("confidence", 0.0)

            segment = TranscriptSegment(
                text=transcript, is_final=is_final, confidence=confidence
            )
            await self._transcript_queue.put(segment)
            logger.debug(
                "STT: final=%s text=%r confidence=%.2f", is_final, transcript, confidence
            )

        elif msg_type == "SpeechStarted":
            logger.debug("Deepgram: speech started")

        elif msg_type == "UtteranceEnd":
            logger.debug("Deepgram: utterance end")

        elif msg_type == "Metadata":
            logger.debug("Deepgram metadata: %s", data)

        elif msg_type == "Error":
            logger.error("Deepgram error: %s", data.get("message", "unknown"))


class UtteranceBuffer:
    """
    Accumulates interim transcripts and yields complete utterances.

    Deepgram fires interim transcripts continuously; this buffer waits
    for a final transcript before forwarding to the agent.
    """

    def __init__(self, on_utterance: Callable[[str], None]):
        self._on_utterance = on_utterance
        self._buffer: list[str] = []

    def process(self, segment: TranscriptSegment) -> None:
        if segment.is_final:
            self._buffer.append(segment.text)
            full_text = " ".join(self._buffer).strip()
            if full_text:
                logger.info("Utterance complete: %r", full_text)
                self._on_utterance(full_text)
            self._buffer = []
        # For interim results, we just wait for the final
