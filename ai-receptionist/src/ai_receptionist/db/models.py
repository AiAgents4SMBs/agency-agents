"""SQLAlchemy ORM models for the AI Receptionist."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ── Enums ─────────────────────────────────────────────────────────────────────

class CallStatus(str, PyEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    TRANSFERRED = "transferred"
    FAILED = "failed"
    VOICEMAIL = "voicemail"


class AppointmentStatus(str, PyEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    COMPLETED = "completed"
    NO_SHOW = "no_show"
    RESCHEDULED = "rescheduled"


class RequestType(str, PyEnum):
    APPOINTMENT_BOOK = "appointment_book"
    APPOINTMENT_CANCEL = "appointment_cancel"
    APPOINTMENT_REBOOK = "appointment_rebook"
    STATUS_CHECK = "status_check"
    WARRANTY = "warranty"
    GENERAL_INQUIRY = "general_inquiry"
    COMPLAINT = "complaint"
    TRANSFER = "transfer"
    OTHER = "other"


class RequestStatus(str, PyEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    ESCALATED = "escalated"


# ── Models ────────────────────────────────────────────────────────────────────

class Customer(Base):
    """A caller / customer record."""

    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    phone_number: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Relationships
    calls: Mapped[list[CallLog]] = relationship("CallLog", back_populates="customer")
    appointments: Mapped[list[Appointment]] = relationship(
        "Appointment", back_populates="customer"
    )
    requests: Mapped[list[ServiceRequest]] = relationship(
        "ServiceRequest", back_populates="customer"
    )

    def __repr__(self) -> str:
        return f"<Customer {self.phone_number} name={self.name!r}>"


class CallLog(Base):
    """A record of each inbound call."""

    __tablename__ = "call_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    call_sid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id"), nullable=True
    )
    from_number: Mapped[str] = mapped_column(String(20))
    to_number: Mapped[str] = mapped_column(String(20))

    status: Mapped[CallStatus] = mapped_column(
        Enum(CallStatus), default=CallStatus.ACTIVE
    )
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Full conversation transcript
    transcript: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Summary of what was accomplished
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # JSON blob of intents detected
    intents_detected: Mapped[str | None] = mapped_column(Text, nullable=True)

    recording_url: Mapped[str | None] = mapped_column(String(512), nullable=True)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Relationships
    customer: Mapped[Customer | None] = relationship("Customer", back_populates="calls")
    messages: Mapped[list[ConversationMessage]] = relationship(
        "ConversationMessage", back_populates="call", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<CallLog {self.call_sid} status={self.status}>"


class ConversationMessage(Base):
    """Individual message in a call conversation."""

    __tablename__ = "conversation_messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    call_id: Mapped[str] = mapped_column(String(36), ForeignKey("call_logs.id"))
    role: Mapped[str] = mapped_column(String(20))  # "user" or "assistant"
    content: Mapped[str] = mapped_column(Text)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    call: Mapped[CallLog] = relationship("CallLog", back_populates="messages")


class Appointment(Base):
    """A scheduled appointment."""

    __tablename__ = "appointments"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    external_id: Mapped[str | None] = mapped_column(
        String(255), nullable=True, index=True,
        doc="ID from external calendar system (Calendly, Google, Square)"
    )
    customer_id: Mapped[str] = mapped_column(String(36), ForeignKey("customers.id"))
    call_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("call_logs.id"), nullable=True
    )

    service_type: Mapped[str] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)

    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus), default=AppointmentStatus.SCHEDULED
    )

    provider: Mapped[str | None] = mapped_column(
        String(50), nullable=True, doc="Calendar provider used"
    )
    confirmation_sent: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    customer: Mapped[Customer] = relationship("Customer", back_populates="appointments")

    def __repr__(self) -> str:
        return f"<Appointment {self.id} service={self.service_type!r} at={self.scheduled_at}>"


class ServiceRequest(Base):
    """A logged customer request (warranty, complaint, inquiry, etc.)."""

    __tablename__ = "service_requests"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    customer_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("customers.id"), nullable=True
    )
    call_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("call_logs.id"), nullable=True
    )

    request_type: Mapped[RequestType] = mapped_column(Enum(RequestType))
    status: Mapped[RequestStatus] = mapped_column(
        Enum(RequestStatus), default=RequestStatus.OPEN
    )

    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(String(20), default="normal")  # low/normal/high/urgent

    # For warranty requests
    product_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    purchase_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    customer: Mapped[Customer | None] = relationship(
        "Customer", back_populates="requests"
    )

    def __repr__(self) -> str:
        return f"<ServiceRequest {self.id} type={self.request_type} status={self.status}>"
