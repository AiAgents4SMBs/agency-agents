"""
Tests for ai_receptionist.agent.tool_executor.ToolExecutor.

Covers:
- get_customer_info: found / not found paths
- update_customer_info: creates new customer record
- get_available_slots: returns mock slots when no calendar configured
- book_appointment: creates DB record, returns confirmation
- cancel_appointment: updates status, handles not-found
- reschedule_appointment: updates time
- log_warranty_request: creates ServiceRequest with WARRANTY type
- log_general_request: creates ServiceRequest with mapped type
- transfer_to_human: sets should_transfer=True
- get_business_info: returns correct fields per info_type
- end_call: sets should_end=True

All tests use the in-memory SQLite db_session fixture and mock_settings fixture.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from ai_receptionist.agent.tool_executor import ToolExecutor
from ai_receptionist.db.models import AppointmentStatus, RequestType
from ai_receptionist.db.repository import AppointmentRepository, CustomerRepository


# ---------------------------------------------------------------------------
# Helper to build a ToolExecutor wired to the test DB
# ---------------------------------------------------------------------------

def make_executor(db_session, mock_settings, calendar=None) -> ToolExecutor:
    executor = ToolExecutor(
        session=db_session,
        call_id="test-call-id-001",
        caller_phone="+15551234567",
        calendar=calendar,
    )
    return executor


# ---------------------------------------------------------------------------
# get_customer_info
# ---------------------------------------------------------------------------

class TestGetCustomerInfo:
    async def test_returns_found_false_for_unknown_number(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_customer_info", {"phone_number": "+19990000000"}
        )
        result = json.loads(result_json)
        assert result["found"] is False

    async def test_returns_found_true_for_existing_customer(
        self, db_session, mock_settings, sample_customer
    ):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_customer_info", {"phone_number": sample_customer.phone_number}
        )
        result = json.loads(result_json)
        assert result["found"] is True
        assert result["name"] == sample_customer.name
        assert result["phone"] == sample_customer.phone_number
        assert result["customer_id"] == sample_customer.id

    async def test_returns_unknown_name_when_name_is_none(self, db_session, mock_settings):
        repo = CustomerRepository(db_session)
        await repo.create(phone="+15550000099")
        await db_session.commit()

        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_customer_info", {"phone_number": "+15550000099"}
        )
        result = json.loads(result_json)
        assert result["name"] == "Unknown"


# ---------------------------------------------------------------------------
# update_customer_info
# ---------------------------------------------------------------------------

class TestUpdateCustomerInfo:
    async def test_creates_new_customer(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "update_customer_info",
            {
                "phone_number": "+15550001234",
                "name": "New Person",
                "email": "new@example.com",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["created"] is True
        assert result["customer_id"] is not None

    async def test_updates_existing_customer(self, db_session, mock_settings, sample_customer):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "update_customer_info",
            {
                "phone_number": sample_customer.phone_number,
                "email": "updated@example.com",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["created"] is False

        # Confirm email was written to DB
        repo = CustomerRepository(db_session)
        customer = await repo.get_by_phone(sample_customer.phone_number)
        assert customer.email == "updated@example.com"


# ---------------------------------------------------------------------------
# get_available_slots
# ---------------------------------------------------------------------------

class TestGetAvailableSlots:
    async def test_returns_mock_slots_when_no_calendar(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings, calendar=None)
        result_json = await executor.execute(
            "get_available_slots", {"date": "2026-06-15"}
        )
        result = json.loads(result_json)
        assert "slots" in result
        assert len(result["slots"]) > 0
        assert result["provider"] == "internal"

    async def test_slots_have_required_fields(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings, calendar=None)
        result_json = await executor.execute(
            "get_available_slots", {"date": "2026-06-16"}
        )
        result = json.loads(result_json)
        for slot in result["slots"]:
            assert "slot_id" in slot
            assert "start_time" in slot
            assert "end_time" in slot

    async def test_returns_error_for_invalid_date(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_available_slots", {"date": "not-a-date"}
        )
        result = json.loads(result_json)
        assert "error" in result

    async def test_uses_calendar_when_configured(self, db_session, mock_settings, mock_calendar):
        executor = make_executor(db_session, mock_settings, calendar=mock_calendar)
        result_json = await executor.execute(
            "get_available_slots", {"date": "2026-06-15"}
        )
        result = json.loads(result_json)
        mock_calendar.get_available_slots.assert_awaited_once()
        assert result["provider"] == "MockCalendar"


# ---------------------------------------------------------------------------
# book_appointment
# ---------------------------------------------------------------------------

class TestBookAppointment:
    async def test_creates_appointment_in_db(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings, calendar=None)
        result_json = await executor.execute(
            "book_appointment",
            {
                "customer_phone": "+15551112222",
                "customer_name": "Carol White",
                "service_type": "Oil Change",
                "date": "2026-07-01",
                "time": "10:00",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["appointment_id"] is not None
        assert result["service_type"] == "Oil Change"
        assert "confirmation_code" in result

    async def test_creates_customer_if_not_exists(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings, calendar=None)
        await executor.execute(
            "book_appointment",
            {
                "customer_phone": "+15553333444",
                "customer_name": "Dave New",
                "service_type": "Inspection",
                "date": "2026-07-02",
                "time": "14:00",
            },
        )
        repo = CustomerRepository(db_session)
        customer = await repo.get_by_phone("+15553333444")
        assert customer is not None
        assert customer.name == "Dave New"

    async def test_returns_error_for_invalid_date_time(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "book_appointment",
            {
                "customer_phone": "+15550000000",
                "customer_name": "Test",
                "service_type": "Service",
                "date": "bad-date",
                "time": "99:99",
            },
        )
        result = json.loads(result_json)
        assert "error" in result

    async def test_uses_calendar_when_configured(self, db_session, mock_settings, mock_calendar):
        executor = make_executor(db_session, mock_settings, calendar=mock_calendar)
        result_json = await executor.execute(
            "book_appointment",
            {
                "customer_phone": "+15551119999",
                "customer_name": "Eve Cal",
                "service_type": "Haircut",
                "date": "2026-07-10",
                "time": "11:00",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["external_id"] == "ext-booking-123"
        mock_calendar.book_appointment.assert_awaited_once()


# ---------------------------------------------------------------------------
# cancel_appointment
# ---------------------------------------------------------------------------

class TestCancelAppointment:
    async def test_cancel_existing_appointment(
        self, db_session, mock_settings, sample_appointment
    ):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "cancel_appointment",
            {"appointment_id": sample_appointment.id},
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["appointment_id"] == sample_appointment.id

        # Verify DB update
        repo = AppointmentRepository(db_session)
        appt = await repo.get_by_id(sample_appointment.id)
        assert appt.status == AppointmentStatus.CANCELLED

    async def test_cancel_nonexistent_returns_error(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "cancel_appointment",
            {"appointment_id": "does-not-exist"},
        )
        result = json.loads(result_json)
        assert "error" in result


# ---------------------------------------------------------------------------
# reschedule_appointment
# ---------------------------------------------------------------------------

class TestRescheduleAppointment:
    async def test_reschedule_updates_time(self, db_session, mock_settings, sample_appointment):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "reschedule_appointment",
            {
                "appointment_id": sample_appointment.id,
                "new_date": "2026-08-01",
                "new_time": "09:00",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert "new_time" in result
        assert "old_time" in result

    async def test_reschedule_nonexistent_returns_error(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "reschedule_appointment",
            {
                "appointment_id": "nonexistent",
                "new_date": "2026-08-01",
                "new_time": "09:00",
            },
        )
        result = json.loads(result_json)
        assert "error" in result

    async def test_reschedule_with_invalid_date_returns_error(
        self, db_session, mock_settings, sample_appointment
    ):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "reschedule_appointment",
            {
                "appointment_id": sample_appointment.id,
                "new_date": "not-a-date",
                "new_time": "09:00",
            },
        )
        result = json.loads(result_json)
        assert "error" in result


# ---------------------------------------------------------------------------
# log_warranty_request
# ---------------------------------------------------------------------------

class TestLogWarrantyRequest:
    async def test_creates_service_request_with_warranty_type(
        self, db_session, mock_settings
    ):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "log_warranty_request",
            {
                "customer_phone": "+15551116666",
                "product_name": "Power Drill X2000",
                "issue_description": "Stopped working after first use",
                "customer_name": "Frank Lee",
                "purchase_date": "2025-12-01",
                "serial_number": "PDX2000-001",
                "priority": "high",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["request_id"] is not None
        assert result["product_name"] == "Power Drill X2000"

    async def test_warranty_request_creates_customer(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        await executor.execute(
            "log_warranty_request",
            {
                "customer_phone": "+15557778888",
                "product_name": "Widget",
                "issue_description": "Broken",
                "customer_name": "Grace H.",
            },
        )
        repo = CustomerRepository(db_session)
        customer = await repo.get_by_phone("+15557778888")
        assert customer is not None


# ---------------------------------------------------------------------------
# log_general_request
# ---------------------------------------------------------------------------

class TestLogGeneralRequest:
    async def test_log_general_inquiry(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "log_general_request",
            {
                "customer_phone": "+15550009999",
                "request_type": "general_inquiry",
                "title": "Hours inquiry",
                "description": "What are your hours on Saturday?",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert result["request_id"] is not None
        assert "reference" in result

    async def test_log_complaint(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "log_general_request",
            {
                "customer_phone": "+15550001111",
                "request_type": "complaint",
                "title": "Poor service",
                "description": "Waited too long",
                "priority": "high",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True

    async def test_unknown_request_type_maps_to_other(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "log_general_request",
            {
                "customer_phone": "+15550002222",
                "request_type": "other",
                "title": "Misc",
                "description": "Some other thing",
            },
        )
        result = json.loads(result_json)
        assert result["success"] is True


# ---------------------------------------------------------------------------
# transfer_to_human
# ---------------------------------------------------------------------------

class TestTransferToHuman:
    async def test_sets_should_transfer_true(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        # mock_settings has operator_phone set to +15558880000
        result_json = await executor.execute(
            "transfer_to_human",
            {"reason": "Customer requested human agent"},
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert executor.should_transfer is True
        assert executor.transfer_to == mock_settings.operator_phone

    async def test_transfer_fails_when_no_operator_phone(self, db_session, mock_settings):
        # Temporarily clear the operator phone
        mock_settings.operator_phone = ""
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "transfer_to_human",
            {"reason": "Requested"},
        )
        result = json.loads(result_json)
        assert result["success"] is False
        assert executor.should_transfer is False


# ---------------------------------------------------------------------------
# get_business_info
# ---------------------------------------------------------------------------

class TestGetBusinessInfo:
    async def test_hours_returns_correct_fields(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_business_info", {"info_type": "hours"}
        )
        result = json.loads(result_json)
        assert "monday_friday" in result
        assert result["monday_friday"] == mock_settings.business_hours_mon_fri

    async def test_address_returns_address_field(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_business_info", {"info_type": "address"}
        )
        result = json.loads(result_json)
        assert "address" in result
        assert result["address"] == mock_settings.business_address

    async def test_contact_returns_phone_email_website(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_business_info", {"info_type": "contact"}
        )
        result = json.loads(result_json)
        assert result["phone"] == mock_settings.business_phone
        assert result["email"] == mock_settings.business_email
        assert result["website"] == mock_settings.business_website

    async def test_all_returns_full_info(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "get_business_info", {"info_type": "all"}
        )
        result = json.loads(result_json)
        assert result["name"] == mock_settings.business_name
        assert "hours" in result
        assert "address" in result


# ---------------------------------------------------------------------------
# end_call
# ---------------------------------------------------------------------------

class TestEndCall:
    async def test_sets_should_end_true(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute(
            "end_call",
            {"summary": "Customer booked oil change for next Monday."},
        )
        result = json.loads(result_json)
        assert result["success"] is True
        assert executor.should_end is True

    async def test_returns_summary_in_response(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        summary = "Call handled successfully."
        result_json = await executor.execute("end_call", {"summary": summary})
        result = json.loads(result_json)
        assert result["summary"] == summary


# ---------------------------------------------------------------------------
# Unknown tool
# ---------------------------------------------------------------------------

class TestUnknownTool:
    async def test_unknown_tool_returns_error(self, db_session, mock_settings):
        executor = make_executor(db_session, mock_settings)
        result_json = await executor.execute("totally_fake_tool", {})
        result = json.loads(result_json)
        assert "error" in result
        assert "totally_fake_tool" in result["error"]
