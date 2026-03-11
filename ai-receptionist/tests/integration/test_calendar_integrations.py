"""
Integration tests for calendar provider integrations (using mocked HTTP via respx).

Covers:
- Factory: returns None for NONE provider, correct class for each provider
- CalendlyIntegration: get_available_slots parses API response, cancel works
- GoogleCalendarIntegration: get_available_slots with free/busy, book/cancel
- SquareIntegration: get_available_slots, book_appointment returns BookingResult

All external HTTP calls are intercepted by respx so no real network traffic occurs.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx

from ai_receptionist.integrations.base import TimeSlot


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def sample_date() -> datetime:
    """A fixed UTC date for all calendar tests."""
    return datetime(2026, 5, 15, 0, 0, 0, tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Factory: get_calendar_integration()
# ---------------------------------------------------------------------------

class TestCalendarFactory:
    def test_returns_none_for_none_provider(self, mock_settings):
        from ai_receptionist.config import CalendarProvider
        from ai_receptionist.integrations.factory import get_calendar_integration

        mock_settings.calendar_provider = CalendarProvider.NONE
        result = get_calendar_integration()
        assert result is None

    def test_returns_calendly_integration(self, mock_settings):
        from ai_receptionist.config import CalendarProvider
        from ai_receptionist.integrations.factory import get_calendar_integration

        mock_settings.calendar_provider = CalendarProvider.CALENDLY
        mock_settings.calendly_access_token = "test_token"
        mock_settings.calendly_user_uri = "https://api.calendly.com/users/me"
        mock_settings.calendly_event_type_uri = "https://api.calendly.com/event_types/et1"
        result = get_calendar_integration()
        assert result is not None
        assert result.provider_name == "Calendly"

    def test_returns_google_calendar_integration(self, mock_settings):
        from ai_receptionist.config import CalendarProvider
        from ai_receptionist.integrations.factory import get_calendar_integration

        mock_settings.calendar_provider = CalendarProvider.GOOGLE_CALENDAR
        result = get_calendar_integration()
        assert result is not None
        assert result.provider_name == "Google Calendar"

    def test_returns_square_integration(self, mock_settings):
        from ai_receptionist.config import CalendarProvider
        from ai_receptionist.integrations.factory import get_calendar_integration

        mock_settings.calendar_provider = CalendarProvider.SQUARE
        result = get_calendar_integration()
        assert result is not None
        assert result.provider_name == "Square"


# ---------------------------------------------------------------------------
# CalendlyIntegration
# ---------------------------------------------------------------------------

class TestCalendlyIntegration:
    @respx.mock
    async def test_get_available_slots_parses_collection(self, sample_date):
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.get(f"{CALENDLY_BASE}/event_type_available_times").mock(
            return_value=httpx.Response(
                200,
                json={
                    "collection": [
                        {"start_time": "2026-05-15T10:00:00Z"},
                        {"start_time": "2026-05-15T14:00:00Z"},
                        {"start_time": "2026-05-15T16:00:00Z"},
                    ]
                },
            )
        )

        integration = CalendlyIntegration()
        integration._token = "test_bearer_token"
        integration._event_type_uri = "https://api.calendly.com/event_types/et1"

        slots = await integration.get_available_slots(sample_date)
        assert len(slots) == 3
        assert slots[0].start_time.hour == 10
        assert slots[1].start_time.hour == 14
        assert slots[2].start_time.hour == 16

    @respx.mock
    async def test_get_available_slots_returns_time_slot_objects(self, sample_date):
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.get(f"{CALENDLY_BASE}/event_type_available_times").mock(
            return_value=httpx.Response(
                200,
                json={"collection": [{"start_time": "2026-05-15T09:00:00Z"}]},
            )
        )

        integration = CalendlyIntegration()
        integration._token = "tok"
        integration._event_type_uri = "https://api.calendly.com/event_types/et1"

        slots = await integration.get_available_slots(sample_date, duration_minutes=30)
        assert isinstance(slots[0], TimeSlot)
        # end_time = start + 30 minutes
        diff = (slots[0].end_time - slots[0].start_time).total_seconds()
        assert diff == 30 * 60

    @respx.mock
    async def test_get_available_slots_empty_collection_returns_empty_list(self, sample_date):
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.get(f"{CALENDLY_BASE}/event_type_available_times").mock(
            return_value=httpx.Response(200, json={"collection": []})
        )

        integration = CalendlyIntegration()
        integration._token = "tok"
        integration._event_type_uri = "https://api.calendly.com/event_types/et1"

        slots = await integration.get_available_slots(sample_date)
        assert slots == []

    @respx.mock
    async def test_cancel_appointment_returns_true_on_success(self):
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.post(
            f"{CALENDLY_BASE}/scheduled_events/evt_123/cancellation"
        ).mock(return_value=httpx.Response(201, json={}))

        integration = CalendlyIntegration()
        integration._token = "tok"
        result = await integration.cancel_appointment("evt_123")
        assert result is True

    @respx.mock
    async def test_cancel_appointment_returns_false_on_failure(self):
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.post(
            f"{CALENDLY_BASE}/scheduled_events/bad_evt/cancellation"
        ).mock(return_value=httpx.Response(404, json={"message": "Not found"}))

        integration = CalendlyIntegration()
        integration._token = "tok"
        result = await integration.cancel_appointment("bad_evt")
        assert result is False

    @respx.mock
    async def test_reschedule_appointment_cancels_and_returns_success(self):
        """Calendly reschedule = cancel + caller rebooks. Success on cancel."""
        from ai_receptionist.integrations.calendly import CalendlyIntegration, CALENDLY_BASE

        respx.post(
            f"{CALENDLY_BASE}/scheduled_events/evt_to_reschedule/cancellation"
        ).mock(return_value=httpx.Response(200, json={}))

        integration = CalendlyIntegration()
        integration._token = "tok"

        future_slot = TimeSlot(
            start_time=datetime(2026, 6, 1, 11, 0, tzinfo=timezone.utc),
            end_time=datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc),
        )
        result = await integration.reschedule_appointment("evt_to_reschedule", future_slot)
        assert result.success is True


# ---------------------------------------------------------------------------
# GoogleCalendarIntegration
# ---------------------------------------------------------------------------

class TestGoogleCalendarIntegration:
    @respx.mock
    async def test_get_available_slots_no_busy_periods_returns_all_slots(self, sample_date):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.post(f"{GOOGLE_CALENDAR_BASE}/freeBusy").mock(
            return_value=httpx.Response(
                200,
                json={"calendars": {"primary": {"busy": []}}},
            )
        )

        integration = GoogleCalendarIntegration(access_token="test_token")
        slots = await integration.get_available_slots(sample_date, duration_minutes=60)
        # 9am–5pm = 8 one-hour slots
        assert len(slots) == 8

    @respx.mock
    async def test_get_available_slots_excludes_busy_periods(self, sample_date):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        # Block 10–11am and 14–15pm
        respx.post(f"{GOOGLE_CALENDAR_BASE}/freeBusy").mock(
            return_value=httpx.Response(
                200,
                json={
                    "calendars": {
                        "primary": {
                            "busy": [
                                {
                                    "start": "2026-05-15T10:00:00+00:00",
                                    "end": "2026-05-15T11:00:00+00:00",
                                },
                                {
                                    "start": "2026-05-15T14:00:00+00:00",
                                    "end": "2026-05-15T15:00:00+00:00",
                                },
                            ]
                        }
                    }
                },
            )
        )

        integration = GoogleCalendarIntegration(access_token="test_token")
        slots = await integration.get_available_slots(sample_date, duration_minutes=60)
        # 8 total - 2 blocked = 6
        assert len(slots) == 6
        slot_hours = {s.start_time.hour for s in slots}
        assert 10 not in slot_hours
        assert 14 not in slot_hours

    @respx.mock
    async def test_book_appointment_success(self, sample_date):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.post(
            f"{GOOGLE_CALENDAR_BASE}/calendars/primary/events"
        ).mock(
            return_value=httpx.Response(
                201,
                json={
                    "id": "gcal_event_xyz",
                    "htmlLink": "https://calendar.google.com/event/xyz",
                },
            )
        )

        integration = GoogleCalendarIntegration(access_token="test_token")
        slot = TimeSlot(
            start_time=sample_date.replace(hour=10),
            end_time=sample_date.replace(hour=11),
        )
        result = await integration.book_appointment(
            slot=slot,
            customer_name="Test Customer",
            customer_phone="+15551234567",
            customer_email="test@example.com",
            service_type="Consultation",
        )
        assert result.success is True
        assert result.external_id == "gcal_event_xyz"
        assert result.confirmation_code == "GCAL_EVE"

    @respx.mock
    async def test_book_appointment_api_error_returns_failed_result(self, sample_date):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.post(
            f"{GOOGLE_CALENDAR_BASE}/calendars/primary/events"
        ).mock(return_value=httpx.Response(403, json={"error": "Forbidden"}))

        integration = GoogleCalendarIntegration(access_token="test_token")
        slot = TimeSlot(
            start_time=sample_date.replace(hour=10),
            end_time=sample_date.replace(hour=11),
        )
        result = await integration.book_appointment(
            slot=slot,
            customer_name="Test",
            customer_phone="+15550000000",
        )
        assert result.success is False
        assert "403" in result.error

    @respx.mock
    async def test_cancel_appointment_success(self):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.delete(
            f"{GOOGLE_CALENDAR_BASE}/calendars/primary/events/evt_to_del"
        ).mock(return_value=httpx.Response(204))

        integration = GoogleCalendarIntegration(access_token="test_token")
        result = await integration.cancel_appointment("evt_to_del")
        assert result is True

    @respx.mock
    async def test_cancel_appointment_failure(self):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.delete(
            f"{GOOGLE_CALENDAR_BASE}/calendars/primary/events/nonexistent_evt"
        ).mock(return_value=httpx.Response(404, json={}))

        integration = GoogleCalendarIntegration(access_token="test_token")
        result = await integration.cancel_appointment("nonexistent_evt")
        assert result is False

    @respx.mock
    async def test_reschedule_appointment_updates_event(self, sample_date):
        from ai_receptionist.integrations.google_calendar import (
            GoogleCalendarIntegration,
            GOOGLE_CALENDAR_BASE,
        )

        respx.patch(
            f"{GOOGLE_CALENDAR_BASE}/calendars/primary/events/evt_to_patch"
        ).mock(
            return_value=httpx.Response(
                200,
                json={"id": "evt_to_patch", "status": "confirmed"},
            )
        )

        integration = GoogleCalendarIntegration(access_token="test_token")
        new_slot = TimeSlot(
            start_time=sample_date.replace(hour=13),
            end_time=sample_date.replace(hour=14),
        )
        result = await integration.reschedule_appointment("evt_to_patch", new_slot)
        assert result.success is True
        assert result.external_id == "evt_to_patch"

    async def test_get_access_token_raises_without_credentials(self):
        from ai_receptionist.integrations.google_calendar import GoogleCalendarIntegration

        integration = GoogleCalendarIntegration(access_token=None)
        integration._service_account_file = ""

        with pytest.raises(RuntimeError, match="No Google credentials"):
            await integration._get_access_token()


# ---------------------------------------------------------------------------
# SquareIntegration
# ---------------------------------------------------------------------------

SQUARE_SANDBOX = "https://connect.squareupsandbox.com/v2"


def make_square() -> "SquareIntegration":
    from ai_receptionist.integrations.square import SquareIntegration

    integration = SquareIntegration()
    integration._token = "sq_test_token"
    integration._location_id = "LOC_TEST"
    integration._service_id = "SVC_TEST"
    integration._env = "sandbox"
    integration._base_url = SQUARE_SANDBOX
    return integration


class TestSquareIntegration:
    @respx.mock
    async def test_get_available_slots_parses_availabilities(self, sample_date):
        respx.post(f"{SQUARE_SANDBOX}/bookings/availability/search").mock(
            return_value=httpx.Response(
                200,
                json={
                    "availabilities": [
                        {"start_at": "2026-05-15T10:00:00Z"},
                        {"start_at": "2026-05-15T13:00:00Z"},
                        {"start_at": "2026-05-15T15:00:00Z"},
                    ]
                },
            )
        )

        integration = make_square()
        slots = await integration.get_available_slots(sample_date)
        assert len(slots) == 3
        assert slots[0].start_time.hour == 10

    @respx.mock
    async def test_get_available_slots_returns_empty_on_api_error(self, sample_date):
        respx.post(f"{SQUARE_SANDBOX}/bookings/availability/search").mock(
            return_value=httpx.Response(500, json={"errors": []})
        )

        integration = make_square()
        slots = await integration.get_available_slots(sample_date)
        assert slots == []

    @respx.mock
    async def test_book_appointment_returns_booking_result(self, sample_date):
        # Customer search: not found
        respx.post(f"{SQUARE_SANDBOX}/customers/search").mock(
            return_value=httpx.Response(200, json={"customers": []})
        )
        # Customer create
        respx.post(f"{SQUARE_SANDBOX}/customers").mock(
            return_value=httpx.Response(200, json={"customer": {"id": "CUST_XYZ"}})
        )
        # Booking create
        respx.post(f"{SQUARE_SANDBOX}/bookings").mock(
            return_value=httpx.Response(
                200,
                json={"booking": {"id": "BOOK_ABC", "status": "ACCEPTED"}},
            )
        )

        integration = make_square()
        slot = TimeSlot(
            start_time=sample_date.replace(hour=10),
            end_time=sample_date.replace(hour=11),
        )
        result = await integration.book_appointment(
            slot=slot,
            customer_name="Square Customer",
            customer_phone="+15559876543",
        )
        assert result.success is True
        assert result.external_id == "BOOK_ABC"
        assert result.confirmation_code == "BOOK_ABC"[:8].upper()

    @respx.mock
    async def test_book_appointment_uses_existing_customer(self, sample_date):
        """When customer is found by phone, use existing ID."""
        respx.post(f"{SQUARE_SANDBOX}/customers/search").mock(
            return_value=httpx.Response(
                200,
                json={"customers": [{"id": "EXISTING_CUST"}]},
            )
        )
        respx.post(f"{SQUARE_SANDBOX}/bookings").mock(
            return_value=httpx.Response(
                200,
                json={"booking": {"id": "BOOK_NEW", "status": "ACCEPTED"}},
            )
        )

        integration = make_square()
        slot = TimeSlot(
            start_time=sample_date.replace(hour=14),
            end_time=sample_date.replace(hour=15),
        )
        result = await integration.book_appointment(
            slot=slot,
            customer_name="Existing Customer",
            customer_phone="+15551112222",
        )
        assert result.success is True

    @respx.mock
    async def test_book_appointment_returns_failed_on_api_error(self, sample_date):
        respx.post(f"{SQUARE_SANDBOX}/customers/search").mock(
            return_value=httpx.Response(200, json={"customers": []})
        )
        respx.post(f"{SQUARE_SANDBOX}/customers").mock(
            return_value=httpx.Response(200, json={"customer": {"id": "C1"}})
        )
        respx.post(f"{SQUARE_SANDBOX}/bookings").mock(
            return_value=httpx.Response(
                400,
                json={"errors": [{"detail": "Service variation not found"}]},
            )
        )

        integration = make_square()
        slot = TimeSlot(
            start_time=sample_date.replace(hour=10),
            end_time=sample_date.replace(hour=11),
        )
        result = await integration.book_appointment(
            slot=slot,
            customer_name="Fail Test",
            customer_phone="+15550000000",
        )
        assert result.success is False
        assert "Service variation not found" in result.error

    @respx.mock
    async def test_cancel_appointment_success(self):
        booking_id = "BOOK_TO_CANCEL"
        respx.post(f"{SQUARE_SANDBOX}/bookings/{booking_id}/cancel").mock(
            return_value=httpx.Response(200, json={})
        )

        integration = make_square()
        result = await integration.cancel_appointment(booking_id)
        assert result is True

    @respx.mock
    async def test_cancel_appointment_failure(self):
        booking_id = "BOOK_NO_EXIST"
        respx.post(f"{SQUARE_SANDBOX}/bookings/{booking_id}/cancel").mock(
            return_value=httpx.Response(404, json={})
        )

        integration = make_square()
        result = await integration.cancel_appointment(booking_id)
        assert result is False

    @respx.mock
    async def test_reschedule_appointment_returns_success(self, sample_date):
        booking_id = "BOOK_RESCHEDULE"
        respx.put(f"{SQUARE_SANDBOX}/bookings/{booking_id}").mock(
            return_value=httpx.Response(
                200,
                json={"booking": {"id": booking_id, "status": "ACCEPTED"}},
            )
        )

        integration = make_square()
        new_slot = TimeSlot(
            start_time=sample_date.replace(hour=15),
            end_time=sample_date.replace(hour=16),
        )
        result = await integration.reschedule_appointment(booking_id, new_slot)
        assert result.success is True
        assert result.external_id == booking_id
