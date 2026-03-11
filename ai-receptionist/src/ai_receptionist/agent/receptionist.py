"""
ReceptionistAgent — the core Claude-powered conversational agent.

Manages the conversation state for a single call, driving the
speech recognition → LLM → speech synthesis pipeline.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Callable, Optional

import anthropic
from sqlalchemy.ext.asyncio import AsyncSession

from ai_receptionist.agent.prompts import build_system_prompt
from ai_receptionist.agent.tool_executor import ToolExecutor
from ai_receptionist.agent.tools import TOOL_DEFINITIONS
from ai_receptionist.audio.deepgram_stt import DeepgramSTT, TranscriptSegment
from ai_receptionist.audio.elevenlabs_tts import ElevenLabsTTS
from ai_receptionist.config import get_settings
from ai_receptionist.db.models import CallStatus
from ai_receptionist.db.repository import CallLogRepository
from ai_receptionist.integrations.base import CalendarIntegration

logger = logging.getLogger(__name__)

# Type alias for the send-audio callback
SendAudioCallback = Callable[[str], None]  # sends base64 audio to Twilio


class ConversationTurn:
    """A single turn in the conversation (user + assistant)."""

    def __init__(self, role: str, content: str):
        self.role = role
        self.content = content

    def to_api_message(self) -> dict:
        return {"role": self.role, "content": self.content}


class ReceptionistAgent:
    """
    The AI receptionist.

    One instance is created per inbound call. It manages:
    1. Receiving audio from Twilio → sending to Deepgram STT
    2. Collecting full utterances
    3. Running Claude with tool use
    4. Converting responses to speech via ElevenLabs
    5. Sending audio back to the caller
    """

    def __init__(
        self,
        session: AsyncSession,
        calendar: Optional[CalendarIntegration] = None,
    ):
        self.session = session
        self.calendar = calendar
        self.settings = get_settings()

        self._client = anthropic.AsyncAnthropic(api_key=self.settings.anthropic_api_key)
        self._tts = ElevenLabsTTS()
        self._stt: Optional[DeepgramSTT] = None

        # Call metadata
        self.call_sid: Optional[str] = None
        self.stream_sid: Optional[str] = None
        self.caller_phone: str = ""
        self.call_id: Optional[str] = None

        # Conversation history (for multi-turn context)
        self._history: list[ConversationTurn] = []

        # Callback to send audio back to caller
        self._send_audio: Optional[SendAudioCallback] = None

        # State flags
        self._processing = False  # True while LLM is processing (prevent overlap)
        self._active = False

        # Tool executor (initialized once call starts)
        self._tool_executor: Optional[ToolExecutor] = None

        # Utterance accumulator
        self._utterance_buffer: list[str] = []
        self._utterance_event = asyncio.Event()

    # ── Call Lifecycle ────────────────────────────────────────────────────────

    async def on_call_started(
        self,
        call_sid: str,
        stream_sid: str,
        from_number: str,
        send_audio_callback: SendAudioCallback,
    ) -> None:
        """Called when a Twilio call is connected and streaming begins."""
        self.call_sid = call_sid
        self.stream_sid = stream_sid
        self.caller_phone = from_number
        self._send_audio = send_audio_callback
        self._active = True

        logger.info("Call started: sid=%s from=%s", call_sid, from_number)

        # Create call log
        call_repo = CallLogRepository(self.session)
        call_log = await call_repo.create(
            call_sid=call_sid,
            from_number=from_number,
            to_number=self.settings.twilio_phone_number,
        )
        await self.session.commit()
        self.call_id = call_log.id

        # Initialize tool executor
        self._tool_executor = ToolExecutor(
            session=self.session,
            call_id=self.call_id,
            caller_phone=from_number,
            calendar=self.calendar,
            transfer_callback=self._handle_transfer,
            end_call_callback=self._handle_end,
        )

        # Start Deepgram STT
        self._stt = DeepgramSTT()
        await self._stt.connect()

        # Start processing loop
        asyncio.create_task(self._transcript_processing_loop())

        # Send initial greeting
        await self._speak_greeting()

    async def on_audio_received(self, base64_audio: str) -> None:
        """Handle incoming audio chunk from Twilio."""
        if self._stt and self._active:
            await self._stt.send_base64_audio(base64_audio)

    async def on_call_ended(self, call_sid: Optional[str]) -> None:
        """Called when the call disconnects."""
        self._active = False
        logger.info("Call ended: sid=%s", call_sid)

        if self._stt:
            await self._stt.disconnect()

        # Build transcript and close call log
        if self.call_id:
            transcript = self._build_transcript()
            call_repo = CallLogRepository(self.session)
            await call_repo.complete_call(
                call_id=self.call_id,
                transcript=transcript,
                summary=self._build_summary(),
            )
            await self.session.commit()

    # ── Audio Pipeline ────────────────────────────────────────────────────────

    async def _transcript_processing_loop(self) -> None:
        """
        Continuously reads transcript segments from Deepgram and
        processes complete utterances.
        """
        if not self._stt:
            return

        accumulated = []
        async for segment in self._stt.transcripts():
            if not self._active:
                break

            if not segment.is_final:
                # Interim — just accumulate
                accumulated_text = " ".join(accumulated + [segment.text])
                logger.debug("Interim: %r", accumulated_text)
                continue

            # Final segment — add to buffer
            accumulated.append(segment.text)
            full_utterance = " ".join(accumulated).strip()

            if full_utterance and not self._processing:
                accumulated = []
                logger.info("Utterance: %r", full_utterance)
                await self._process_utterance(full_utterance)

    async def _process_utterance(self, utterance: str) -> None:
        """Process a complete utterance through Claude and speak the response."""
        self._processing = True
        try:
            # Add to conversation history
            self._history.append(ConversationTurn(role="user", content=utterance))

            # Save to DB
            if self.call_id:
                call_repo = CallLogRepository(self.session)
                await call_repo.add_message(self.call_id, "user", utterance)
                await self.session.commit()

            # Run Claude
            response_text = await self._run_claude(utterance)

            if response_text:
                # Speak the response
                await self._speak(response_text)

                # Save assistant response to DB
                if self.call_id:
                    call_repo = CallLogRepository(self.session)
                    await call_repo.add_message(self.call_id, "assistant", response_text)
                    await self.session.commit()

            # Check for transfer/end signals
            if self._tool_executor:
                if self._tool_executor.should_transfer:
                    await self._handle_transfer(
                        self._tool_executor.transfer_to, response_text
                    )
                elif self._tool_executor.should_end:
                    await self._handle_end(response_text)

        except Exception as e:
            logger.error("Error processing utterance: %s", e, exc_info=True)
            await self._speak("I'm sorry, I encountered an issue. Let me transfer you to our team.")
        finally:
            self._processing = False

    async def _run_claude(self, latest_utterance: str) -> str:
        """
        Send the conversation to Claude with tool use enabled.
        Returns the final text response to speak to the caller.
        """
        messages = [turn.to_api_message() for turn in self._history]
        system = build_system_prompt()

        # Agentic loop — keep running until Claude stops using tools
        response_text = ""
        max_iterations = 10
        iteration = 0

        while iteration < max_iterations:
            iteration += 1
            response = await self._client.messages.create(
                model=self.settings.anthropic_model,
                max_tokens=512,
                system=system,
                messages=messages,
                tools=TOOL_DEFINITIONS,
            )

            # Extract text and tool use blocks
            text_blocks = [b for b in response.content if b.type == "text"]
            tool_blocks = [b for b in response.content if b.type == "tool_use"]

            if text_blocks:
                response_text = " ".join(b.text for b in text_blocks)

            if response.stop_reason == "end_turn" or not tool_blocks:
                break

            # Execute tool calls
            tool_results = []
            for tool_use in tool_blocks:
                logger.info("Tool call: %s", tool_use.name)
                result = await self._tool_executor.execute(tool_use.name, tool_use.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": result,
                })

            # Add assistant message + tool results to history for next iteration
            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

        # Update our history with the final assistant turn
        if response_text:
            self._history.append(ConversationTurn(role="assistant", content=response_text))

        return response_text

    async def _speak(self, text: str) -> None:
        """Convert text to speech and send back to caller."""
        if not self._send_audio or not text.strip():
            return
        try:
            audio_b64 = await self._tts.synthesize_to_base64(text)
            await self._send_audio(audio_b64)
            logger.debug("Spoke: %r", text[:80])
        except Exception as e:
            logger.error("TTS failed: %s", e)

    async def _speak_greeting(self) -> None:
        """Speak the initial greeting."""
        settings = get_settings()
        greeting = (
            f"Thank you for calling {settings.business_name}! "
            f"This is our automated assistant. How can I help you today?"
        )
        await self._speak(greeting)

    # ── Transfer & End Handling ───────────────────────────────────────────────

    async def _handle_transfer(self, to_number: str, summary: str = "") -> None:
        """Signal Twilio to transfer the call."""
        logger.info("Transferring call to %s", to_number)
        self._active = False
        if self.call_id:
            call_repo = CallLogRepository(self.session)
            await call_repo.update_status(self.call_id, CallStatus.TRANSFERRED)
            await self.session.commit()
        # The actual transfer TwiML is handled by the webhook layer

    async def _handle_end(self, summary: str = "") -> None:
        """Handle graceful call end."""
        logger.info("Ending call gracefully")
        self._active = False

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _build_transcript(self) -> str:
        lines = []
        for turn in self._history:
            prefix = "Caller" if turn.role == "user" else "Receptionist"
            lines.append(f"{prefix}: {turn.content}")
        return "\n".join(lines)

    def _build_summary(self) -> str:
        """Build a brief call summary from history."""
        if not self._history:
            return "No conversation recorded."
        user_messages = [t.content for t in self._history if t.role == "user"]
        return f"Caller said: {'; '.join(user_messages[:3])}"
