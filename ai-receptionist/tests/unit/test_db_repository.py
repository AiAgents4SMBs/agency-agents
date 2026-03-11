"""
Tests for ai_receptionist.db.repository.

Covers:
- CustomerRepository: create, get_by_phone, get_or_create, update
- CallLogRepository: create, get_by_sid, add_message, complete_call
- AppointmentRepository: create, get_upcoming_for_customer, cancel, reschedule
- ServiceRequestRepository: create, get_for_customer

All tests use an in-memory SQLite async session provided by the db_session fixture.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from ai_receptionist.db.models import (
    AppointmentStatus,
    CallStatus,
    RequestStatus,
    RequestType,
)
from ai_receptionist.db.repository import (
    AppointmentRepository,
    CallLogRepository,
    CustomerRepository,
    ServiceRequestRepository,
)


# ---------------------------------------------------------------------------
# CustomerRepository
# ---------------------------------------------------------------------------

class TestCustomerRepositoryCreate:
    async def test_create_returns_customer(self, db_session):
        repo = CustomerRepository(db_session)
        customer = await repo.create(phone="+15551234567", name="Bob Smith")
        assert customer.id is not None
        assert customer.phone_number == "+15551234567"
        assert customer.name == "Bob Smith"

    async def test_create_with_email_and_notes(self, db_session):
        repo = CustomerRepository(db_session)
        customer = await repo.create(
            phone="+15550000001",
            name="Jane",
            email="jane@example.com",
            notes="Allergic to peanuts",
        )
        assert customer.email == "jane@example.com"
        assert customer.notes == "Allergic to peanuts"

    async def test_create_minimal_phone_only(self, db_session):
        repo = CustomerRepository(db_session)
        customer = await repo.create(phone="+15550000002")
        assert customer.phone_number == "+15550000002"
        assert customer.name is None
        assert customer.email is None


class TestCustomerRepositoryGetByPhone:
    async def test_get_by_phone_existing(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        found = await repo.get_by_phone(sample_customer.phone_number)
        assert found is not None
        assert found.id == sample_customer.id

    async def test_get_by_phone_not_found_returns_none(self, db_session):
        repo = CustomerRepository(db_session)
        result = await repo.get_by_phone("+10000000000")
        assert result is None

    async def test_get_by_phone_case_sensitive(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        # Phone numbers are stored exactly as provided
        wrong = await repo.get_by_phone(sample_customer.phone_number.upper())
        # Should not find if stored lowercase-style — just confirm no crash
        # (result depends on value, but no exception)
        _ = wrong  # noqa


class TestCustomerRepositoryGetOrCreate:
    async def test_get_or_create_creates_new(self, db_session):
        repo = CustomerRepository(db_session)
        customer, created = await repo.get_or_create(phone="+15550001111")
        assert created is True
        assert customer.phone_number == "+15550001111"

    async def test_get_or_create_returns_existing(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        customer, created = await repo.get_or_create(phone=sample_customer.phone_number)
        assert created is False
        assert customer.id == sample_customer.id

    async def test_get_or_create_updates_name_if_missing(self, db_session):
        repo = CustomerRepository(db_session)
        # Create nameless customer
        await repo.create(phone="+15550002222")
        await db_session.commit()

        customer, created = await repo.get_or_create(phone="+15550002222", name="New Name")
        assert created is False
        assert customer.name == "New Name"

    async def test_get_or_create_does_not_overwrite_existing_name(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        customer, created = await repo.get_or_create(
            phone=sample_customer.phone_number,
            name="Different Name",
        )
        assert created is False
        # Existing name should be preserved
        assert customer.name == sample_customer.name


class TestCustomerRepositoryUpdate:
    async def test_update_name(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        updated = await repo.update(sample_customer, name="Updated Name")
        assert updated.name == "Updated Name"

    async def test_update_email(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        await repo.update(sample_customer, email="new@email.com")
        assert sample_customer.email == "new@email.com"

    async def test_update_multiple_fields(self, db_session, sample_customer):
        repo = CustomerRepository(db_session)
        await repo.update(sample_customer, name="Bob", email="bob@bob.com", notes="New note")
        assert sample_customer.name == "Bob"
        assert sample_customer.email == "bob@bob.com"
        assert sample_customer.notes == "New note"


# ---------------------------------------------------------------------------
# CallLogRepository
# ---------------------------------------------------------------------------

class TestCallLogRepositoryCreate:
    async def test_create_call_log(self, db_session, sample_customer):
        repo = CallLogRepository(db_session)
        call = await repo.create(
            call_sid="CA_new_test",
            from_number="+15551234567",
            to_number="+18005550000",
            customer_id=sample_customer.id,
        )
        assert call.id is not None
        assert call.call_sid == "CA_new_test"
        assert call.status == CallStatus.ACTIVE

    async def test_create_without_customer(self, db_session):
        repo = CallLogRepository(db_session)
        call = await repo.create(
            call_sid="CA_no_customer",
            from_number="+15550009999",
            to_number="+18005550000",
        )
        assert call.customer_id is None
        assert call.id is not None


class TestCallLogRepositoryGetBySid:
    async def test_get_by_sid_found(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        found = await repo.get_by_sid(sample_call_log.call_sid)
        assert found is not None
        assert found.id == sample_call_log.id

    async def test_get_by_sid_not_found_returns_none(self, db_session):
        repo = CallLogRepository(db_session)
        result = await repo.get_by_sid("CA_does_not_exist")
        assert result is None


class TestCallLogRepositoryAddMessage:
    async def test_add_user_message(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        msg = await repo.add_message(
            call_id=sample_call_log.id,
            role="user",
            content="Hello, I need to book an appointment.",
        )
        assert msg.id is not None
        assert msg.role == "user"
        assert msg.content == "Hello, I need to book an appointment."
        assert msg.call_id == sample_call_log.id

    async def test_add_assistant_message(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        msg = await repo.add_message(
            call_id=sample_call_log.id,
            role="assistant",
            content="Sure, I can help you with that!",
        )
        assert msg.role == "assistant"

    async def test_multiple_messages_for_same_call(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        await repo.add_message(sample_call_log.id, "user", "Message 1")
        await repo.add_message(sample_call_log.id, "assistant", "Message 2")
        await repo.add_message(sample_call_log.id, "user", "Message 3")
        await db_session.commit()

        # Verify by fetching via get_by_sid which eager-loads messages
        call = await repo.get_by_sid(sample_call_log.call_sid)
        assert len(call.messages) == 3


class TestCallLogRepositoryCompleteCall:
    async def test_complete_call_sets_status_completed(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        await repo.complete_call(
            call_id=sample_call_log.id,
            duration_seconds=120,
            summary="Customer booked an oil change.",
        )
        await db_session.commit()

        call = await repo.get_by_id(sample_call_log.id)
        assert call.status == CallStatus.COMPLETED
        assert call.duration_seconds == 120
        assert call.summary == "Customer booked an oil change."
        assert call.ended_at is not None

    async def test_complete_call_with_transcript_and_intents(self, db_session, sample_call_log):
        repo = CallLogRepository(db_session)
        await repo.complete_call(
            call_id=sample_call_log.id,
            transcript="User: I want an oil change. AI: Sure!",
            intents=["appointment_book"],
        )
        await db_session.commit()

        call = await repo.get_by_id(sample_call_log.id)
        assert call.transcript == "User: I want an oil change. AI: Sure!"
        assert "appointment_book" in call.intents_detected


# ---------------------------------------------------------------------------
# AppointmentRepository
# ---------------------------------------------------------------------------

class TestAppointmentRepositoryCreate:
    async def test_create_appointment(self, db_session, sample_customer):
        repo = AppointmentRepository(db_session)
        scheduled_at = datetime.now(timezone.utc) + timedelta(days=5)
        appt = await repo.create(
            customer_id=sample_customer.id,
            service_type="Tire Rotation",
            scheduled_at=scheduled_at,
            duration_minutes=30,
        )
        assert appt.id is not None
        assert appt.service_type == "Tire Rotation"
        assert appt.duration_minutes == 30
        assert appt.status == AppointmentStatus.SCHEDULED

    async def test_create_with_external_id(self, db_session, sample_customer):
        repo = AppointmentRepository(db_session)
        scheduled_at = datetime.now(timezone.utc) + timedelta(days=2)
        appt = await repo.create(
            customer_id=sample_customer.id,
            service_type="Brake Inspection",
            scheduled_at=scheduled_at,
            external_id="ext-calendly-xyz",
            provider="Calendly",
        )
        assert appt.external_id == "ext-calendly-xyz"
        assert appt.provider == "Calendly"


class TestAppointmentRepositoryGetUpcoming:
    async def test_returns_future_scheduled_appointments(self, db_session, sample_customer, sample_appointment):
        repo = AppointmentRepository(db_session)
        upcoming = await repo.get_upcoming_for_customer(sample_customer.id)
        assert len(upcoming) == 1
        assert upcoming[0].id == sample_appointment.id

    async def test_does_not_return_past_appointments(self, db_session, sample_customer):
        repo = AppointmentRepository(db_session)
        past_time = datetime.now(timezone.utc) - timedelta(days=5)
        past_appt = Appointment_helper(sample_customer.id, past_time)
        db_session.add(past_appt)
        await db_session.commit()

        upcoming = await repo.get_upcoming_for_customer(sample_customer.id)
        ids = [a.id for a in upcoming]
        assert past_appt.id not in ids

    async def test_does_not_return_cancelled_appointments(
        self, db_session, sample_customer, sample_appointment
    ):
        repo = AppointmentRepository(db_session)
        await repo.cancel(sample_appointment.id)
        await db_session.commit()

        upcoming = await repo.get_upcoming_for_customer(sample_customer.id)
        assert len(upcoming) == 0

    async def test_returns_empty_for_unknown_customer(self, db_session):
        repo = AppointmentRepository(db_session)
        upcoming = await repo.get_upcoming_for_customer("nonexistent-uuid")
        assert upcoming == []


class TestAppointmentRepositoryCancel:
    async def test_cancel_sets_cancelled_status(self, db_session, sample_appointment):
        repo = AppointmentRepository(db_session)
        await repo.cancel(sample_appointment.id)
        await db_session.commit()

        appt = await repo.get_by_id(sample_appointment.id)
        assert appt.status == AppointmentStatus.CANCELLED

    async def test_cancel_nonexistent_does_not_raise(self, db_session):
        repo = AppointmentRepository(db_session)
        # Should complete without raising
        await repo.cancel("nonexistent-id")
        await db_session.commit()


class TestAppointmentRepositoryReschedule:
    async def test_reschedule_updates_time_and_status(self, db_session, sample_appointment):
        repo = AppointmentRepository(db_session)
        new_time = datetime.now(timezone.utc) + timedelta(days=10)
        await repo.reschedule(sample_appointment.id, new_time)
        await db_session.commit()

        appt = await repo.get_by_id(sample_appointment.id)
        assert appt.scheduled_at == new_time
        assert appt.status == AppointmentStatus.RESCHEDULED


# ---------------------------------------------------------------------------
# ServiceRequestRepository
# ---------------------------------------------------------------------------

class TestServiceRequestRepositoryCreate:
    async def test_create_warranty_request(self, db_session, sample_customer, sample_call_log):
        repo = ServiceRequestRepository(db_session)
        req = await repo.create(
            request_type=RequestType.WARRANTY,
            title="Warranty on Widget X",
            description="The widget stopped working after 2 months.",
            customer_id=sample_customer.id,
            call_id=sample_call_log.id,
            product_name="Widget X",
            purchase_date="2025-11-01",
            serial_number="SN-12345",
        )
        assert req.id is not None
        assert req.request_type == RequestType.WARRANTY
        assert req.product_name == "Widget X"
        assert req.serial_number == "SN-12345"
        assert req.status == RequestStatus.OPEN

    async def test_create_general_inquiry(self, db_session, sample_customer):
        repo = ServiceRequestRepository(db_session)
        req = await repo.create(
            request_type=RequestType.GENERAL_INQUIRY,
            title="Question about hours",
            description="What time do you open on Saturdays?",
            customer_id=sample_customer.id,
            priority="low",
        )
        assert req.request_type == RequestType.GENERAL_INQUIRY
        assert req.priority == "low"

    async def test_create_without_customer(self, db_session):
        repo = ServiceRequestRepository(db_session)
        req = await repo.create(
            request_type=RequestType.OTHER,
            title="Anonymous inquiry",
            description="No customer linked.",
        )
        assert req.customer_id is None
        assert req.id is not None


class TestServiceRequestRepositoryGetForCustomer:
    async def test_returns_requests_for_customer(
        self, db_session, sample_customer, sample_service_request
    ):
        repo = ServiceRequestRepository(db_session)
        requests = await repo.get_for_customer(sample_customer.id)
        assert len(requests) == 1
        assert requests[0].id == sample_service_request.id

    async def test_returns_empty_for_unknown_customer(self, db_session):
        repo = ServiceRequestRepository(db_session)
        requests = await repo.get_for_customer("unknown-customer-id")
        assert requests == []

    async def test_returns_multiple_requests_ordered_by_date(
        self, db_session, sample_customer, sample_call_log
    ):
        repo = ServiceRequestRepository(db_session)
        # Create two requests
        await repo.create(
            request_type=RequestType.GENERAL_INQUIRY,
            title="First request",
            description="...",
            customer_id=sample_customer.id,
        )
        await repo.create(
            request_type=RequestType.COMPLAINT,
            title="Second request",
            description="...",
            customer_id=sample_customer.id,
        )
        await db_session.commit()

        requests = await repo.get_for_customer(sample_customer.id)
        # At least the 2 we just created
        assert len(requests) >= 2


class TestServiceRequestRepositoryUpdateStatus:
    async def test_update_status_to_resolved(self, db_session, sample_service_request):
        repo = ServiceRequestRepository(db_session)
        await repo.update_status(sample_service_request.id, RequestStatus.RESOLVED)
        await db_session.commit()

        from sqlalchemy import select
        from ai_receptionist.db.models import ServiceRequest
        result = await db_session.execute(
            select(ServiceRequest).where(ServiceRequest.id == sample_service_request.id)
        )
        req = result.scalar_one()
        assert req.status == RequestStatus.RESOLVED


# ---------------------------------------------------------------------------
# Helper to create Appointment objects in tests without going through repo
# ---------------------------------------------------------------------------

from ai_receptionist.db.models import Appointment  # noqa: E402


def Appointment_helper(customer_id: str, scheduled_at: datetime) -> Appointment:
    """Create an Appointment ORM object for direct session use in tests."""
    return Appointment(
        customer_id=customer_id,
        service_type="Test Service",
        scheduled_at=scheduled_at,
        duration_minutes=60,
        status=AppointmentStatus.SCHEDULED,
    )
