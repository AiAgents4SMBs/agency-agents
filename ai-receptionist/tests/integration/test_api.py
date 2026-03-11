"""
Integration tests for the AI Receptionist FastAPI application.

Tests run against an in-memory SQLite database via dependency injection override.
The app's lifespan is bypassed by using the client directly; DB is initialised
by the test fixture.

Covers:
- GET  /health            → 200 with status/business/configured fields
- POST /incoming-call     → 200 with TwiML XML response
- GET  /calls             → 200 with calls list
- GET  /calls/{id}        → 200 with call detail OR 404 for unknown ID
- GET  /appointments      → 200 with appointments list
- GET  /appointments?phone=... → filters by phone number
- POST /transfer/{sid}    → 200 with TwiML (when configured) or 400
- POST /call-status       → 200 (Twilio status callback)
"""

from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from ai_receptionist.db.models import Base, CallLog, CallStatus, Customer


# ---------------------------------------------------------------------------
# Shared test DB + API client fixture
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
async def test_engine():
    """Module-scoped in-memory engine so we don't recreate the schema per test."""
    eng = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
        connect_args={"check_same_thread": False},
    )
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    await eng.dispose()


@pytest.fixture
async def api_client(test_engine):
    """
    FastAPI test client with the DB session dependency overridden to use
    the in-memory test engine.
    """
    from ai_receptionist.main import app, get_session

    factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_session():
        async with factory() as sess:
            yield sess

    app.dependency_overrides[get_session] = override_session

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Helper: seed a call log into the shared engine
# ---------------------------------------------------------------------------

async def seed_call(engine, call_sid="CA_seed_001") -> str:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as session:
        call = CallLog(
            call_sid=call_sid,
            from_number="+15551112222",
            to_number="+18005550000",
            status=CallStatus.COMPLETED,
        )
        session.add(call)
        await session.commit()
        await session.refresh(call)
        return call.id


# ---------------------------------------------------------------------------
# GET /health
# ---------------------------------------------------------------------------

class TestHealthEndpoint:
    async def test_returns_200(self, api_client):
        response = await api_client.get("/health")
        assert response.status_code == 200

    async def test_response_has_ok_status(self, api_client):
        data = (await api_client.get("/health")).json()
        assert data["status"] == "ok"

    async def test_response_has_business_field(self, api_client):
        data = (await api_client.get("/health")).json()
        assert "business" in data
        assert isinstance(data["business"], str)

    async def test_response_has_active_calls_field(self, api_client):
        data = (await api_client.get("/health")).json()
        assert "active_calls" in data
        assert isinstance(data["active_calls"], int)

    async def test_response_has_configured_dict(self, api_client):
        data = (await api_client.get("/health")).json()
        assert "configured" in data
        assert isinstance(data["configured"], dict)
        assert "anthropic" in data["configured"]
        assert "twilio" in data["configured"]


# ---------------------------------------------------------------------------
# POST /incoming-call
# ---------------------------------------------------------------------------

class TestIncomingCallEndpoint:
    async def test_returns_200(self, api_client):
        response = await api_client.post(
            "/incoming-call",
            data={
                "CallSid": "CA_test_incoming_001",
                "From": "+15551234567",
                "To": "+15550000001",
                "CallStatus": "ringing",
            },
        )
        assert response.status_code == 200

    async def test_content_type_is_xml(self, api_client):
        response = await api_client.post(
            "/incoming-call",
            data={
                "CallSid": "CA_test_incoming_002",
                "From": "+15551234568",
                "To": "+15550000001",
            },
        )
        assert "application/xml" in response.headers["content-type"]

    async def test_response_body_is_twiml(self, api_client):
        response = await api_client.post(
            "/incoming-call",
            data={
                "CallSid": "CA_test_incoming_003",
                "From": "+15551234569",
                "To": "+15550000001",
            },
        )
        assert "<Response>" in response.text
        assert "<Stream" in response.text or "<Connect>" in response.text

    async def test_response_contains_call_sid_in_stream_url(self, api_client):
        call_sid = "CA_UNIQUE_FOR_STREAM_TEST"
        response = await api_client.post(
            "/incoming-call",
            data={
                "CallSid": call_sid,
                "From": "+15550000000",
                "To": "+15550000001",
            },
        )
        assert call_sid in response.text

    async def test_missing_call_sid_still_returns_200(self, api_client):
        """Twilio might omit CallSid in edge cases; should not crash."""
        response = await api_client.post(
            "/incoming-call",
            data={"From": "+15551111111", "To": "+15550000001"},
        )
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# GET /calls
# ---------------------------------------------------------------------------

class TestCallsListEndpoint:
    async def test_returns_200(self, api_client):
        response = await api_client.get("/calls")
        assert response.status_code == 200

    async def test_response_has_calls_key(self, api_client):
        data = (await api_client.get("/calls")).json()
        assert "calls" in data
        assert isinstance(data["calls"], list)

    async def test_returns_seeded_call(self, api_client, test_engine):
        call_id = await seed_call(test_engine, call_sid="CA_list_test")
        response = await api_client.get("/calls")
        data = response.json()
        ids = [c["id"] for c in data["calls"]]
        assert call_id in ids

    async def test_call_record_has_expected_fields(self, api_client, test_engine):
        await seed_call(test_engine, call_sid="CA_fields_test")
        data = (await api_client.get("/calls")).json()
        assert len(data["calls"]) > 0
        call = data["calls"][0]
        for field in ("id", "call_sid", "from_number", "status"):
            assert field in call, f"Missing field: {field}"

    async def test_limit_parameter_respected(self, api_client):
        response = await api_client.get("/calls?limit=1")
        data = response.json()
        assert len(data["calls"]) <= 1


# ---------------------------------------------------------------------------
# GET /calls/{call_id}
# ---------------------------------------------------------------------------

class TestCallDetailEndpoint:
    async def test_returns_404_for_unknown_id(self, api_client):
        response = await api_client.get("/calls/nonexistent-call-id")
        assert response.status_code == 404

    async def test_returns_200_for_known_id(self, api_client, test_engine):
        call_id = await seed_call(test_engine, call_sid="CA_detail_test")
        response = await api_client.get(f"/calls/{call_id}")
        assert response.status_code == 200

    async def test_returned_call_has_correct_id(self, api_client, test_engine):
        call_id = await seed_call(test_engine, call_sid="CA_detail_id_test")
        data = (await api_client.get(f"/calls/{call_id}")).json()
        assert data["id"] == call_id

    async def test_returned_call_has_all_fields(self, api_client, test_engine):
        call_id = await seed_call(test_engine, call_sid="CA_detail_fields_test")
        data = (await api_client.get(f"/calls/{call_id}")).json()
        for field in ("id", "call_sid", "from_number", "status"):
            assert field in data


# ---------------------------------------------------------------------------
# GET /appointments
# ---------------------------------------------------------------------------

class TestAppointmentsListEndpoint:
    async def test_returns_200(self, api_client):
        response = await api_client.get("/appointments")
        assert response.status_code == 200

    async def test_response_has_appointments_key(self, api_client):
        data = (await api_client.get("/appointments")).json()
        assert "appointments" in data
        assert isinstance(data["appointments"], list)

    async def test_filter_by_unknown_phone_returns_empty_list(self, api_client):
        response = await api_client.get("/appointments?phone=%2B19990000000")
        data = response.json()
        assert data["appointments"] == []

    async def test_filter_by_phone_returns_200(self, api_client):
        response = await api_client.get("/appointments?phone=%2B15559999999")
        assert response.status_code == 200


# ---------------------------------------------------------------------------
# POST /transfer/{call_sid}
# ---------------------------------------------------------------------------

class TestTransferEndpoint:
    async def test_returns_400_when_no_operator_configured(self, api_client):
        from ai_receptionist.config import get_settings
        settings = get_settings()
        original = settings.operator_phone
        settings.operator_phone = ""
        try:
            response = await api_client.post("/transfer/CA_transfer_test")
            assert response.status_code == 400
        finally:
            settings.operator_phone = original

    async def test_returns_twiml_when_operator_configured(self, api_client):
        from ai_receptionist.config import get_settings
        settings = get_settings()
        original = settings.operator_phone
        settings.operator_phone = "+15558880000"
        try:
            response = await api_client.post("/transfer/CA_transfer_test2")
            assert response.status_code == 200
            assert "<Dial" in response.text
        finally:
            settings.operator_phone = original


# ---------------------------------------------------------------------------
# POST /call-status
# ---------------------------------------------------------------------------

class TestCallStatusEndpoint:
    async def test_completed_call_returns_200(self, api_client):
        response = await api_client.post(
            "/call-status",
            data={
                "CallSid": "CA_status_test_001",
                "CallStatus": "completed",
                "CallDuration": "45",
            },
        )
        assert response.status_code == 200

    async def test_failed_call_returns_200(self, api_client):
        response = await api_client.post(
            "/call-status",
            data={
                "CallSid": "CA_status_test_002",
                "CallStatus": "failed",
                "CallDuration": "0",
            },
        )
        assert response.status_code == 200

    async def test_in_progress_call_returns_200(self, api_client):
        response = await api_client.post(
            "/call-status",
            data={
                "CallSid": "CA_status_test_003",
                "CallStatus": "in-progress",
                "CallDuration": "10",
            },
        )
        assert response.status_code == 200
