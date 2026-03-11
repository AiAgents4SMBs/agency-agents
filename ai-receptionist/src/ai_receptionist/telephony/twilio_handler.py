"""Twilio webhook handler and WebSocket media stream processor."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import TYPE_CHECKING

from fastapi import WebSocket, WebSocketDisconnect

from ai_receptionist.config import get_settings

if TYPE_CHECKING:
    from ai_receptionist.agent.receptionist import ReceptionistAgent

logger = logging.getLogger(__name__)


def build_incoming_call_twiml(call_sid: str) -> str:
    """
    Return TwiML that connects the caller to our WebSocket media stream.
    Twilio will stream audio to our WebSocket URL and play back whatever
    audio we send in return.
    """
    settings = get_settings()
    ws_url = f"{settings.websocket_url}/{call_sid}"

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Connect>
        <Stream url="{ws_url}">
            <Parameter name="call_sid" value="{call_sid}"/>
        </Stream>
    </Connect>
</Response>"""


def build_transfer_twiml(to_number: str, call_sid: str) -> str:
    """TwiML to transfer a call to a human operator."""
    settings = get_settings()
    caller_id = settings.twilio_phone_number

    extension_dial = ""
    if settings.operator_extension:
        extension_dial = f'<Parameter name="sendDigits" value="{settings.operator_extension}"/>'

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">
        Please hold while I connect you with a team member. One moment.
    </Say>
    <Dial callerId="{caller_id}">
        <Number>{to_number}</Number>
    </Dial>
</Response>"""


def build_voicemail_twiml() -> str:
    """TwiML for when no one is available and caller wants to leave a message."""
    return """<?xml version="1.0" encoding="UTF-8"?>
<Response>
    <Say voice="Polly.Joanna">
        I'm sorry, no one is available right now. Please leave your message after the tone.
    </Say>
    <Record maxLength="120" transcribe="true"/>
</Response>"""


# ── WebSocket Media Stream Handler ────────────────────────────────────────────

class TwilioMediaStreamHandler:
    """
    Manages a single Twilio Media Stream WebSocket connection.

    Twilio sends JSON messages over WebSocket:
      - connected: stream started
      - start: contains stream metadata (call SID, etc.)
      - media: base64-encoded mu-law audio chunk
      - stop: call ended

    We send back:
      - media messages with base64-encoded audio to play to the caller
      - mark messages to track playback position
    """

    def __init__(self, websocket: WebSocket, agent: "ReceptionistAgent"):
        self.websocket = websocket
        self.agent = agent
        self.stream_sid: str | None = None
        self.call_sid: str | None = None
        self._send_queue: asyncio.Queue[dict] = asyncio.Queue()
        self._active = False

    async def run(self) -> None:
        """Main loop — receives Twilio messages and drives the agent."""
        await self.websocket.accept()
        self._active = True

        # Start the sender task (sends audio back to Twilio)
        sender_task = asyncio.create_task(self._sender_loop())

        try:
            async for raw_message in self._receive_messages():
                await self._handle_message(raw_message)
        except WebSocketDisconnect:
            logger.info("WebSocket disconnected (call_sid=%s)", self.call_sid)
        except Exception as e:
            logger.error("Media stream error: %s", e, exc_info=True)
        finally:
            self._active = False
            sender_task.cancel()
            await self.agent.on_call_ended(self.call_sid)

    async def _receive_messages(self):
        """Receive raw WebSocket messages."""
        while self._active:
            try:
                data = await self.websocket.receive_text()
                yield json.loads(data)
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error("Receive error: %s", e)
                break

    async def _handle_message(self, message: dict) -> None:
        """Dispatch incoming Twilio messages."""
        event = message.get("event")

        if event == "connected":
            logger.debug("Media stream connected: protocol=%s", message.get("protocol"))

        elif event == "start":
            self.stream_sid = message["start"]["streamSid"]
            self.call_sid = message["start"]["callSid"]
            custom_params = message["start"].get("customParameters", {})
            logger.info("Media stream started: call_sid=%s stream_sid=%s", self.call_sid, self.stream_sid)
            await self.agent.on_call_started(
                call_sid=self.call_sid,
                stream_sid=self.stream_sid,
                from_number=custom_params.get("from_number", ""),
                send_audio_callback=self.send_audio,
            )

        elif event == "media":
            # Forward audio chunk to the agent (which passes to Deepgram)
            payload = message["media"]["payload"]  # base64 mu-law
            await self.agent.on_audio_received(payload)

        elif event == "stop":
            logger.info("Media stream stopped: call_sid=%s", self.call_sid)
            self._active = False

        elif event == "mark":
            label = message.get("mark", {}).get("name")
            logger.debug("Mark received: %s", label)

    async def send_audio(self, audio_b64: str) -> None:
        """Queue audio to send back to the caller via Twilio."""
        if not self.stream_sid:
            return
        await self._send_queue.put({
            "event": "media",
            "streamSid": self.stream_sid,
            "media": {"payload": audio_b64},
        })

    async def send_mark(self, label: str) -> None:
        """Send a mark event to track playback position."""
        if not self.stream_sid:
            return
        await self._send_queue.put({
            "event": "mark",
            "streamSid": self.stream_sid,
            "mark": {"name": label},
        })

    async def clear_audio(self) -> None:
        """Interrupt currently playing audio (e.g., when caller speaks)."""
        if not self.stream_sid:
            return
        await self._send_queue.put({
            "event": "clear",
            "streamSid": self.stream_sid,
        })

    async def _sender_loop(self) -> None:
        """Background task that sends queued messages to Twilio."""
        while self._active:
            try:
                message = await asyncio.wait_for(self._send_queue.get(), timeout=0.1)
                await self.websocket.send_text(json.dumps(message))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error("Send error: %s", e)
                break
