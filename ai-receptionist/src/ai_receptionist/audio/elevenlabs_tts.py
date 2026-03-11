"""ElevenLabs text-to-speech — converts agent responses to audio."""

from __future__ import annotations

import asyncio
import base64
import logging
from io import BytesIO
from typing import AsyncIterator

import httpx

from ai_receptionist.config import get_settings

logger = logging.getLogger(__name__)

# ElevenLabs API base
ELEVENLABS_BASE = "https://api.elevenlabs.io/v1"

# Twilio expects 8kHz mu-law audio. ElevenLabs outputs PCM/mp3.
# We output 8kHz 16-bit PCM and let the handler convert to mu-law for Twilio.
OUTPUT_FORMAT = "ulaw_8000"  # ElevenLabs supports this directly


class ElevenLabsTTS:
    """
    Async TTS client using ElevenLabs streaming API.

    Yields base64-encoded mu-law audio chunks suitable for sending
    back to Twilio via WebSocket.
    """

    def __init__(self):
        settings = get_settings()
        self._api_key = settings.elevenlabs_api_key
        self._voice_id = settings.elevenlabs_voice_id
        self._model = settings.elevenlabs_model
        self._base_url = f"{ELEVENLABS_BASE}/text-to-speech/{self._voice_id}"

    async def synthesize(self, text: str) -> bytes:
        """
        Convert text to audio. Returns raw mu-law bytes.
        Suitable for small responses where you want the full audio at once.
        """
        if not text.strip():
            return b""

        url = f"{self._base_url}?output_format={OUTPUT_FORMAT}"
        headers = {
            "xi-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": self._model,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(url, json=payload, headers=headers)
            response.raise_for_status()
            audio_bytes = response.content

        logger.debug("TTS synthesized %d chars → %d bytes", len(text), len(audio_bytes))
        return audio_bytes

    async def synthesize_streaming(self, text: str) -> AsyncIterator[bytes]:
        """
        Stream TTS audio chunks for lower latency.
        Yields raw audio chunks as they arrive from ElevenLabs.
        """
        url = f"{ELEVENLABS_BASE}/text-to-speech/{self._voice_id}/stream?output_format={OUTPUT_FORMAT}"
        headers = {
            "xi-api-key": self._api_key,
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "model_id": self._model,
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream("POST", url, json=payload, headers=headers) as response:
                response.raise_for_status()
                async for chunk in response.aiter_bytes(chunk_size=4096):
                    if chunk:
                        yield chunk

    async def synthesize_to_base64(self, text: str) -> str:
        """Synthesize text and return base64-encoded audio for Twilio."""
        audio_bytes = await self.synthesize(text)
        return base64.b64encode(audio_bytes).decode("utf-8")

    async def synthesize_chunks_base64(self, text: str) -> AsyncIterator[str]:
        """Streaming synthesis, yielding base64-encoded chunks."""
        async for chunk in self.synthesize_streaming(text):
            yield base64.b64encode(chunk).decode("utf-8")


# ── Simple non-streaming helper ───────────────────────────────────────────────

async def text_to_speech(text: str) -> bytes:
    """Convenience function — synthesize text to mu-law bytes."""
    tts = ElevenLabsTTS()
    return await tts.synthesize(text)


async def text_to_base64_audio(text: str) -> str:
    """Convenience function — synthesize text to base64 mu-law."""
    tts = ElevenLabsTTS()
    return await tts.synthesize_to_base64(text)
