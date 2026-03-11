"""
Shared pytest fixtures for the AI Receptionist test suite.

Provides:
- Async in-memory SQLite engine and session
- Sample ORM records (customer, call_log, appointment)
- Mock settings, calendar, Anthropic, Deepgram, ElevenLabs clients
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone, timedelta
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ai_receptionist.config import CalendarProvider, Settings
from ai_receptionist.db.models import (
    Appointment,
    AppointmentStatus,
    Base,
    CallLog,
    CallStatus,
    Customer,
    RequestType,
    ServiceRequest,
)
from ai_receptionist.integrations.base import BookingResult, CalendarIntegration, TimeSlot


# ---------------------------------------------------------------------------
# Database fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture(scope="function")
async def db_engine():
    """In-memory SQLite async engine — fresh schema per test."""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Async DB session bound to the in-memory engine."""
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    async with factory() as session:
        yield session


# ---------------------------------------------------------------------------
# Sample ORM record fixtures
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture
async def sample_customer(db_session: AsyncSession) -> Customer:
    """A persisted Customer record."""
    customer = Customer(
        phone_number="+15551234567",
        name="Alice Tester",
        email="alice@example.com",
        notes="VIP customer",
    )
    db_session.add(customer)
    await db_session.commit()
    await db_session.refresh(customer)
    return customer


@pytest_asyncio.fixture
async def sample_call_log(db_session: AsyncSession, sample_customer: Customer) -> CallLog:
    """A persisted CallLog record linked to sample_customer."""
    call = CallLog(
        call_sid="CA_test_1234567890abcdef",
        from_number=sample_customer.phone_number,
        to_number="+18005550000",
        customer_id=sample_customer.id,
        status=CallStatus.ACTIVE,
    )
    db_session.add(call)
    await db_session.commit()
    await db_session.refresh(call)
    return call


@pytest_asyncio.fixture
async def sample_appointment(
    db_session: AsyncSession,
    sample_customer: Customer,
    sample_call_log: CallLog,
) -> Appointment:
    """A persisted Appointment record (scheduled in the future)."""
    scheduled_at = datetime.now(timezone.utc) + timedelta(days=3, hours=2)
    appt = Appointment(
        customer_id=sample_customer.id,
        call_id=sample_call_log.id,
        service_type="Oil Change",
        scheduled_at=scheduled_at,
        duration_minutes=60,
        status=AppointmentStatus.SCHEDULED,
        provider="internal",
    )
    db_session.add(appt)
    await db_session.commit()
    await db_session.refresh(appt)
    return appt


@pytest_asyncio.fixture
async def sample_service_request(
    db_session: AsyncSession,
    sample_customer: Customer,
    sample_call_log: CallLog,
) -> ServiceRequest:
    """A persisted ServiceRequest record."""
    req = ServiceRequest(
        customer_id=sample_customer.id,
        call_id=sample_call_log.id,
        request_type=RequestType.GENERAL_INQUIRY,
        title="Question about pricing",
        description="Customer asked about oil change pricing.",
        priority="normal",
    )
    db_session.add(req)
    await db_session.commit()
    await db_session.refresh(req)
    return req


# ---------------------------------------------------------------------------
# Settings fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_settings(monkeypatch) -> Settings:
    """
    A Settings object with safe test values.
    Patches ai_receptionist.config._settings so get_settings() returns it.
    """
    settings = Settings(
        business_name="Test Auto Shop",
        business_phone="+15559990000",
        business_hours_mon_fri="8:00 AM - 6:00 PM",
        business_hours_sat="9:00 AM - 3:00 PM",
        business_hours_sun="Closed",
        business_timezone="America/New_York",
        business_address="123 Test Street, Springfield",
        business_email="info@testauto.com",
        business_website="https://testauto.com",
        operator_phone="+15558880000",
        operator_extension="",
        twilio_account_sid="ACtest1234567890",
        twilio_auth_token="test_auth_token",
        twilio_phone_number="+15557770000",
        deepgram_api_key="dg_test_key",
        deepgram_model="nova-2",
        deepgram_language="en-US",
        elevenlabs_api_key="el_test_key",
        elevenlabs_voice_id="test_voice_id",
        anthropic_api_key="sk-ant-test-key",
        anthropic_model="claude-sonnet-4-6",
        database_url="sqlite+aiosqlite:///:memory:",
        public_url="https://test.ngrok.io",
        calendar_provider=CalendarProvider.NONE,
        enable_sms_confirmations=True,
        enable_call_recording=False,
        log_level="INFO",
    )
    # Patch the singleton so get_settings() returns our test instance everywhere
    monkeypatch.setattr("ai_receptionist.config._settings", settings)
    monkeypatch.setattr("ai_receptionist.agent.tool_executor.get_settings", lambda: settings)
    monkeypatch.setattr("ai_receptionist.agent.prompts.get_settings", lambda: settings)
    monkeypatch.setattr("ai_receptionist.telephony.twilio_handler.get_settings", lambda: settings)
    monkeypatch.setattr("ai_receptionist.integrations.factory.get_settings", lambda: settings)
    return settings


# ---------------------------------------------------------------------------
# Mock integration fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_calendar() -> MagicMock:
    """
    A mock CalendarIntegration that returns predictable results.
    """
    calendar = MagicMock(spec=CalendarIntegration)
    calendar.provider_name = "MockCalendar"

    future_time = datetime(2026, 6, 15, 10, 0, 0, tzinfo=timezone.utc)
    slot = TimeSlot(
        start_time=future_time,
        end_time=future_time + timedelta(hours=1),
        slot_id="mock-slot-001",
    )
    calendar.get_available_slots = AsyncMock(return_value=[slot])
    calendar.book_appointment = AsyncMock(
        return_value=BookingResult(
            success=True,
            external_id="ext-booking-123",
            confirmation_code="BOOK1234",
            scheduled_at=future_time,
        )
    )
    calendar.cancel_appointment = AsyncMock(return_value=True)
    calendar.reschedule_appointment = AsyncMock(
        return_value=BookingResult(
            success=True,
            external_id="ext-booking-123",
            scheduled_at=future_time + timedelta(days=1),
        )
    )
    calendar.get_appointment = AsyncMock(return_value=None)
    return calendar


@pytest.fixture
def mock_anthropic():
    """Mock for anthropic.AsyncAnthropic client."""
    with patch("anthropic.AsyncAnthropic") as MockClass:
        client = MagicMock()
        client.messages = MagicMock()
        client.messages.create = AsyncMock(
            return_value=MagicMock(
                content=[MagicMock(type="text", text="Hello, how can I help you?")],
                stop_reason="end_turn",
                usage=MagicMock(input_tokens=100, output_tokens=20),
            )
        )
        MockClass.return_value = client
        yield client


@pytest.fixture
def mock_deepgram():
    """Mock for Deepgram STT client."""
    with patch("deepgram.DeepgramClient") as MockClass:
        client = MagicMock()
        listen = MagicMock()
        client.listen = listen
        MockClass.return_value = client
        yield client


@pytest.fixture
def mock_elevenlabs():
    """Mock for ElevenLabs TTS client."""
    with patch("elevenlabs.ElevenLabs") as MockClass:
        client = MagicMock()
        # generate returns an iterator of audio chunks
        client.generate = MagicMock(return_value=iter([b"fake_audio_chunk"]))
        MockClass.return_value = client
        yield client
