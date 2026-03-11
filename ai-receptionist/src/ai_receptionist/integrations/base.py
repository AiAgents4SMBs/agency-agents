"""Base interface for calendar/booking integrations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class TimeSlot:
    """An available time slot for booking."""
    start_time: datetime
    end_time: datetime
    slot_id: str = ""          # Provider-specific identifier

    def __str__(self) -> str:
        return f"{self.start_time.strftime('%A %B %d at %I:%M %p')}"


@dataclass
class BookingResult:
    """Result of a booking operation."""
    success: bool
    external_id: str = ""       # Provider's booking/event ID
    confirmation_code: str = "" # Human-readable confirmation
    scheduled_at: Optional[datetime] = None
    join_url: str = ""          # Video call URL if applicable
    error: str = ""

    @classmethod
    def failed(cls, error: str) -> "BookingResult":
        return cls(success=False, error=error)


@dataclass
class AppointmentDetails:
    """Details of an existing appointment."""
    external_id: str
    service_type: str
    scheduled_at: datetime
    status: str
    customer_name: str = ""
    customer_phone: str = ""
    notes: str = ""
    cancel_url: str = ""


class CalendarIntegration(ABC):
    """Abstract base class for all calendar integrations."""

    @abstractmethod
    async def get_available_slots(
        self,
        date: datetime,
        service_type: str = "",
        duration_minutes: int = 60,
    ) -> list[TimeSlot]:
        """Return available appointment slots for the given date."""
        ...

    @abstractmethod
    async def book_appointment(
        self,
        slot: TimeSlot,
        customer_name: str,
        customer_phone: str,
        customer_email: str = "",
        service_type: str = "",
        notes: str = "",
    ) -> BookingResult:
        """Book an appointment in the calendar."""
        ...

    @abstractmethod
    async def cancel_appointment(self, external_id: str) -> bool:
        """Cancel an appointment by external ID. Returns True on success."""
        ...

    @abstractmethod
    async def reschedule_appointment(
        self,
        external_id: str,
        new_slot: TimeSlot,
    ) -> BookingResult:
        """Reschedule an appointment to a new time slot."""
        ...

    @abstractmethod
    async def get_appointment(self, external_id: str) -> Optional[AppointmentDetails]:
        """Retrieve details of an appointment by ID."""
        ...

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Human-readable name of this provider."""
        ...
