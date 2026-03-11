"""Data access layer — async repository pattern over SQLAlchemy."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from ai_receptionist.config import get_settings
from ai_receptionist.db.models import (
    Appointment,
    AppointmentStatus,
    Base,
    CallLog,
    CallStatus,
    ConversationMessage,
    Customer,
    RequestStatus,
    RequestType,
    ServiceRequest,
)


# ── Engine & Session ──────────────────────────────────────────────────────────

_engine = None
_session_factory = None


def get_engine():
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_async_engine(
            settings.database_url,
            echo=False,
            connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _session_factory


async def init_db() -> None:
    """Create all tables if they don't exist."""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# ── Customer Repository ───────────────────────────────────────────────────────

class CustomerRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_phone(self, phone: str) -> Optional[Customer]:
        result = await self.session.execute(
            select(Customer).where(Customer.phone_number == phone)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, customer_id: str) -> Optional[Customer]:
        result = await self.session.execute(
            select(Customer).where(Customer.id == customer_id)
        )
        return result.scalar_one_or_none()

    async def create(
        self,
        phone: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> Customer:
        customer = Customer(phone_number=phone, name=name, email=email, notes=notes)
        self.session.add(customer)
        await self.session.flush()
        return customer

    async def get_or_create(self, phone: str, name: Optional[str] = None) -> tuple[Customer, bool]:
        """Returns (customer, created)."""
        customer = await self.get_by_phone(phone)
        if customer:
            if name and not customer.name:
                customer.name = name
                await self.session.flush()
            return customer, False
        customer = await self.create(phone=phone, name=name)
        return customer, True

    async def update(self, customer: Customer, **kwargs) -> Customer:
        for k, v in kwargs.items():
            setattr(customer, k, v)
        await self.session.flush()
        return customer

    async def get_appointments(self, customer_id: str) -> list[Appointment]:
        result = await self.session.execute(
            select(Appointment)
            .where(Appointment.customer_id == customer_id)
            .order_by(Appointment.scheduled_at.desc())
        )
        return list(result.scalars().all())


# ── Call Log Repository ───────────────────────────────────────────────────────

class CallLogRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        call_sid: str,
        from_number: str,
        to_number: str,
        customer_id: Optional[str] = None,
    ) -> CallLog:
        call = CallLog(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number,
            customer_id=customer_id,
        )
        self.session.add(call)
        await self.session.flush()
        return call

    async def get_by_sid(self, call_sid: str) -> Optional[CallLog]:
        result = await self.session.execute(
            select(CallLog)
            .where(CallLog.call_sid == call_sid)
            .options(selectinload(CallLog.messages))
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, call_id: str) -> Optional[CallLog]:
        result = await self.session.execute(
            select(CallLog).where(CallLog.id == call_id)
        )
        return result.scalar_one_or_none()

    async def update_status(self, call_id: str, status: CallStatus) -> None:
        await self.session.execute(
            update(CallLog).where(CallLog.id == call_id).values(status=status)
        )

    async def complete_call(
        self,
        call_id: str,
        duration_seconds: Optional[int] = None,
        summary: Optional[str] = None,
        transcript: Optional[str] = None,
        intents: Optional[list] = None,
    ) -> None:
        values: dict = {
            "status": CallStatus.COMPLETED,
            "ended_at": datetime.now(timezone.utc),
        }
        if duration_seconds is not None:
            values["duration_seconds"] = duration_seconds
        if summary:
            values["summary"] = summary
        if transcript:
            values["transcript"] = transcript
        if intents:
            values["intents_detected"] = json.dumps(intents)

        await self.session.execute(
            update(CallLog).where(CallLog.id == call_id).values(**values)
        )

    async def add_message(
        self, call_id: str, role: str, content: str
    ) -> ConversationMessage:
        msg = ConversationMessage(call_id=call_id, role=role, content=content)
        self.session.add(msg)
        await self.session.flush()
        return msg

    async def recent_calls(self, limit: int = 20) -> list[CallLog]:
        result = await self.session.execute(
            select(CallLog).order_by(CallLog.started_at.desc()).limit(limit)
        )
        return list(result.scalars().all())


# ── Appointment Repository ────────────────────────────────────────────────────

class AppointmentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        customer_id: str,
        service_type: str,
        scheduled_at: datetime,
        duration_minutes: int = 60,
        notes: Optional[str] = None,
        external_id: Optional[str] = None,
        provider: Optional[str] = None,
        call_id: Optional[str] = None,
    ) -> Appointment:
        appt = Appointment(
            customer_id=customer_id,
            service_type=service_type,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
            notes=notes,
            external_id=external_id,
            provider=provider,
            call_id=call_id,
        )
        self.session.add(appt)
        await self.session.flush()
        return appt

    async def get_by_id(self, appt_id: str) -> Optional[Appointment]:
        result = await self.session.execute(
            select(Appointment).where(Appointment.id == appt_id)
        )
        return result.scalar_one_or_none()

    async def get_upcoming_for_customer(self, customer_id: str) -> list[Appointment]:
        now = datetime.now(timezone.utc)
        result = await self.session.execute(
            select(Appointment)
            .where(
                Appointment.customer_id == customer_id,
                Appointment.scheduled_at >= now,
                Appointment.status.in_(
                    [AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED]
                ),
            )
            .order_by(Appointment.scheduled_at)
        )
        return list(result.scalars().all())

    async def cancel(self, appt_id: str) -> None:
        await self.session.execute(
            update(Appointment)
            .where(Appointment.id == appt_id)
            .values(status=AppointmentStatus.CANCELLED)
        )

    async def reschedule(self, appt_id: str, new_time: datetime) -> None:
        await self.session.execute(
            update(Appointment)
            .where(Appointment.id == appt_id)
            .values(
                scheduled_at=new_time,
                status=AppointmentStatus.RESCHEDULED,
            )
        )

    async def mark_confirmation_sent(self, appt_id: str) -> None:
        await self.session.execute(
            update(Appointment)
            .where(Appointment.id == appt_id)
            .values(confirmation_sent=True)
        )


# ── Service Request Repository ────────────────────────────────────────────────

class ServiceRequestRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        request_type: RequestType,
        title: str,
        description: str,
        customer_id: Optional[str] = None,
        call_id: Optional[str] = None,
        priority: str = "normal",
        product_name: Optional[str] = None,
        purchase_date: Optional[str] = None,
        serial_number: Optional[str] = None,
    ) -> ServiceRequest:
        req = ServiceRequest(
            request_type=request_type,
            title=title,
            description=description,
            customer_id=customer_id,
            call_id=call_id,
            priority=priority,
            product_name=product_name,
            purchase_date=purchase_date,
            serial_number=serial_number,
        )
        self.session.add(req)
        await self.session.flush()
        return req

    async def get_for_customer(self, customer_id: str) -> list[ServiceRequest]:
        result = await self.session.execute(
            select(ServiceRequest)
            .where(ServiceRequest.customer_id == customer_id)
            .order_by(ServiceRequest.created_at.desc())
        )
        return list(result.scalars().all())

    async def update_status(self, request_id: str, status: RequestStatus) -> None:
        await self.session.execute(
            update(ServiceRequest)
            .where(ServiceRequest.id == request_id)
            .values(status=status)
        )
