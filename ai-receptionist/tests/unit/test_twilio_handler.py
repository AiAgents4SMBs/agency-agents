"""
Tests for ai_receptionist.telephony.twilio_handler.

Covers:
- build_incoming_call_twiml(): returns valid XML with the correct WebSocket URL
- build_transfer_twiml(): returns XML containing a <Dial> element
- build_voicemail_twiml(): returns XML with a <Record> element
- TwilioMediaStreamHandler._handle_message():
    - 'start' event: sets stream_sid/call_sid and calls agent.on_call_started
    - 'media' event: forwards payload to agent.on_audio_received
    - 'stop' event: sets _active=False
- send_audio(): queues messages correctly
"""

from __future__ import annotations

import asyncio
import json
import xml.etree.ElementTree as ET
from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_receptionist.telephony.twilio_handler import (
    TwilioMediaStreamHandler,
    build_incoming_call_twiml,
    build_transfer_twiml,
    build_voicemail_twiml,
)


# ---------------------------------------------------------------------------
# build_incoming_call_twiml
# ---------------------------------------------------------------------------

class TestBuildIncomingCallTwiml:
    def test_returns_xml_string(self, mock_settings):
        twiml = build_incoming_call_twiml("CA_test_123")
        assert isinstance(twiml, str)

    def test_starts_with_xml_declaration(self, mock_settings):
        twiml = build_incoming_call_twiml("CA_test_123")
        assert twiml.strip().startswith("<?xml")

    def test_is_valid_xml_with_response_root(self, mock_settings):
        twiml = build_incoming_call_twiml("CA_test_456")
        root = ET.fromstring(twiml)
        assert root.tag == "Response"

    def test_contains_connect_and_stream_elements(self, mock_settings):
        twiml = build_incoming_call_twiml("CA_test_123")
        assert "<Connect>" in twiml
        assert "<Stream" in twiml

    def test_stream_url_contains_call_sid(self, mock_settings):
        call_sid = "CA_UNIQUE_SID_XYZ"
        twiml = build_incoming_call_twiml(call_sid)
        assert call_sid in twiml

    def test_stream_url_uses_websocket_scheme(self, mock_settings):
        # mock_settings.public_url = "https://test.ngrok.io" -> wss://
        twiml = build_incoming_call_twiml("CA_test_123")
        assert "wss://" in twiml

    def test_stream_url_includes_ws_call_path(self, mock_settings):
        twiml = build_incoming_call_twiml("CA_test_123")
        assert "/ws/call" in twiml

    def test_contains_call_sid_in_parameter(self, mock_settings):
        call_sid = "CA_PARAM_TEST"
        twiml = build_incoming_call_twiml(call_sid)
        assert call_sid in twiml

    def test_different_call_sids_produce_different_xml(self, mock_settings):
        twiml1 = build_incoming_call_twiml("CA_SID_ONE")
        twiml2 = build_incoming_call_twiml("CA_SID_TWO")
        assert twiml1 != twiml2

    def test_stream_url_includes_public_host(self, mock_settings):
        # mock_settings.public_url is "https://test.ngrok.io"
        twiml = build_incoming_call_twiml("CA_test_123")
        assert "test.ngrok.io" in twiml


# ---------------------------------------------------------------------------
# build_transfer_twiml
# ---------------------------------------------------------------------------

class TestBuildTransferTwiml:
    def test_returns_xml_string(self, mock_settings):
        twiml = build_transfer_twiml("+15558880000", "CA_test_123")
        assert isinstance(twiml, str)

    def test_is_valid_xml_with_response_root(self, mock_settings):
        twiml = build_transfer_twiml("+15559876543", "CA_test_abc")
        root = ET.fromstring(twiml)
        assert root.tag == "Response"

    def test_contains_dial_element(self, mock_settings):
        twiml = build_transfer_twiml("+15559876543", "CA_test_abc")
        root = ET.fromstring(twiml)
        assert root.find("Dial") is not None

    def test_contains_target_number(self, mock_settings):
        target = "+15559876543"
        twiml = build_transfer_twiml(target, "CA_test_abc")
        assert target in twiml

    def test_contains_say_element(self, mock_settings):
        twiml = build_transfer_twiml("+15558880000", "CA_test_123")
        assert "<Say" in twiml

    def test_caller_id_from_settings(self, mock_settings):
        twiml = build_transfer_twiml("+15558880000", "CA_test_123")
        assert mock_settings.twilio_phone_number in twiml


# ---------------------------------------------------------------------------
# build_voicemail_twiml
# ---------------------------------------------------------------------------

class TestBuildVoicemailTwiml:
    def test_returns_xml_string(self):
        twiml = build_voicemail_twiml()
        assert isinstance(twiml, str)

    def test_is_valid_xml_with_response_root(self):
        twiml = build_voicemail_twiml()
        root = ET.fromstring(twiml)
        assert root.tag == "Response"

    def test_contains_record_element(self):
        twiml = build_voicemail_twiml()
        root = ET.fromstring(twiml)
        assert root.find("Record") is not None

    def test_contains_say_element(self):
        twiml = build_voicemail_twiml()
        assert "<Say" in twiml


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler helpers
# ---------------------------------------------------------------------------

def make_handler() -> tuple[TwilioMediaStreamHandler, MagicMock]:
    """Return a handler wired to a mock agent."""
    mock_ws = MagicMock()
    mock_ws.send_text = AsyncMock()
    mock_agent = MagicMock()
    mock_agent.on_call_started = AsyncMock()
    mock_agent.on_audio_received = AsyncMock()
    mock_agent.on_call_ended = AsyncMock()

    handler = TwilioMediaStreamHandler(websocket=mock_ws, agent=mock_agent)
    handler._active = True
    return handler, mock_agent


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler: 'start' event
# ---------------------------------------------------------------------------

class TestTwilioMediaStreamHandlerStart:
    async def test_start_event_sets_stream_sid(self, mock_settings):
        handler, agent = make_handler()
        message = {
            "event": "start",
            "start": {
                "streamSid": "MZ_stream_001",
                "callSid": "CA_call_001",
                "customParameters": {"from_number": "+15551234567"},
            },
        }
        await handler._handle_message(message)
        assert handler.stream_sid == "MZ_stream_001"
        assert handler.call_sid == "CA_call_001"

    async def test_start_event_calls_agent_on_call_started(self, mock_settings):
        handler, agent = make_handler()
        message = {
            "event": "start",
            "start": {
                "streamSid": "MZ_stream_001",
                "callSid": "CA_call_001",
                "customParameters": {"from_number": "+15551234567"},
            },
        }
        await handler._handle_message(message)

        agent.on_call_started.assert_awaited_once()
        call_kwargs = agent.on_call_started.call_args
        assert call_kwargs.kwargs["call_sid"] == "CA_call_001"
        assert call_kwargs.kwargs["stream_sid"] == "MZ_stream_001"
        assert call_kwargs.kwargs["from_number"] == "+15551234567"

    async def test_start_event_passes_send_audio_callback(self, mock_settings):
        handler, agent = make_handler()
        message = {
            "event": "start",
            "start": {
                "streamSid": "MZ_stream_001",
                "callSid": "CA_call_001",
                "customParameters": {},
            },
        }
        await handler._handle_message(message)
        call_kwargs = agent.on_call_started.call_args
        assert call_kwargs.kwargs["send_audio_callback"] == handler.send_audio

    async def test_start_event_uses_empty_from_number_when_missing(self, mock_settings):
        handler, agent = make_handler()
        message = {
            "event": "start",
            "start": {
                "streamSid": "MZ_stream_002",
                "callSid": "CA_call_002",
                "customParameters": {},
            },
        }
        await handler._handle_message(message)
        call_kwargs = agent.on_call_started.call_args
        assert call_kwargs.kwargs["from_number"] == ""


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler: 'media' event
# ---------------------------------------------------------------------------

class TestTwilioMediaStreamHandlerMedia:
    async def test_media_event_calls_agent_on_audio_received(self, mock_settings):
        handler, agent = make_handler()
        handler.stream_sid = "MZ_stream_001"
        b64_payload = "dGVzdGF1ZGlv"  # base64 "testaudio"
        message = {"event": "media", "media": {"payload": b64_payload}}
        await handler._handle_message(message)
        agent.on_audio_received.assert_awaited_once_with(b64_payload)

    async def test_media_event_passes_exact_payload(self, mock_settings):
        handler, agent = make_handler()
        handler.stream_sid = "MZ_any"
        payload = "AAAAAAAAAAAAAAAA"
        await handler._handle_message({"event": "media", "media": {"payload": payload}})
        agent.on_audio_received.assert_awaited_once_with(payload)


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler: 'stop' event
# ---------------------------------------------------------------------------

class TestTwilioMediaStreamHandlerStop:
    async def test_stop_event_sets_active_false(self, mock_settings):
        handler, agent = make_handler()
        handler._active = True
        await handler._handle_message({"event": "stop"})
        assert handler._active is False

    async def test_stop_event_does_not_call_agent_started(self, mock_settings):
        handler, agent = make_handler()
        handler._active = True
        await handler._handle_message({"event": "stop"})
        agent.on_call_started.assert_not_awaited()

    async def test_stop_event_does_not_call_audio_received(self, mock_settings):
        handler, agent = make_handler()
        handler._active = True
        await handler._handle_message({"event": "stop"})
        agent.on_audio_received.assert_not_awaited()


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler: 'connected' event
# ---------------------------------------------------------------------------

class TestTwilioMediaStreamHandlerConnected:
    async def test_connected_event_does_not_raise(self, mock_settings):
        handler, agent = make_handler()
        await handler._handle_message({"event": "connected", "protocol": "Call"})
        agent.on_call_started.assert_not_awaited()
        agent.on_audio_received.assert_not_awaited()


# ---------------------------------------------------------------------------
# TwilioMediaStreamHandler: send_audio
# ---------------------------------------------------------------------------

class TestTwilioMediaStreamHandlerSendAudio:
    async def test_send_audio_queues_media_message(self, mock_settings):
        handler, agent = make_handler()
        handler.stream_sid = "MZ_stream_001"
        await handler.send_audio("b64_audio_data")

        queued = await handler._send_queue.get()
        assert queued["event"] == "media"
        assert queued["streamSid"] == "MZ_stream_001"
        assert queued["media"]["payload"] == "b64_audio_data"

    async def test_send_audio_noop_when_no_stream_sid(self, mock_settings):
        handler, agent = make_handler()
        handler.stream_sid = None
        await handler.send_audio("ignored")
        assert handler._send_queue.empty()

    async def test_send_mark_queues_mark_message(self, mock_settings):
        handler, agent = make_handler()
        handler.stream_sid = "MZ_stream_001"
        await handler.send_mark("playback-start")

        queued = await handler._send_queue.get()
        assert queued["event"] == "mark"
        assert queued["mark"]["name"] == "playback-start"
