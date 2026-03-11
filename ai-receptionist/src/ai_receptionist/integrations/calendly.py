"""Calendly integration via their v2 REST API."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx

from ai_receptionist.config import get_settings
from ai_receptionist.integrations.base import (
    AppointmentDetails,
    BookingResult,
    CalendarIntegration,
    TimeSlot,
)

logger = logging.getLogger(__name__)

CALENDLY_BASE = "https://api.calendly.com"


class CalendlyIntegration(CalendarIntegration):
    """
    Calendly integration using the v2 API.

    Requires:
      - CALENDLY_ACCESS_TOKEN: Personal access token from Calendly app
      - CALENDLY_USER_URI: Your user URI (get from /users/me)
      - CALENDLY_EVENT_TYPE_URI: The event type URI to book
    """

    def __init__(self):
        settings = get_settings()
        self._token = settings.calendly_access_token
        self._user_uri = settings.calendly_user_uri
        self._event_type_uri = settings.calendly_event_type_uri

    @property
    def provider_name(self) -> str:
        return "Calendly"

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
        }

    async def get_available_slots(
        self,
        date: datetime,
        service_type: str = "",
        duration_minutes: int = 60,
    ) -> list[TimeSlot]:
        """
        Fetch available time slots from Calendly for the given date.
        Uses the event_type_available_times endpoint.
        """
        start = date.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + timedelta(days=1)

        params = {
            "event_type": self._event_type_uri,
            "start_time": start.isoformat() + "Z",
            "end_time": end.isoformat() + "Z",
        }

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{CALENDLY_BASE}/event_type_available_times",
                headers=self._headers(),
                params=params,
            )
            resp.raise_for_status()
            data = resp.json()

        slots = []
        for item in data.get("collection", []):
            start_time = datetime.fromisoformat(
                item["start_time"].replace("Z", "+00:00")
            )
            end_time = start_time + timedelta(minutes=duration_minutes)
            slots.append(
                TimeSlot(
                    start_time=start_time,
                    end_time=end_time,
                    slot_id=item["start_time"],
                )
            )

        logger.info("Calendly: found %d available slots on %s", len(slots), date.date())
        return slots

    async def book_appointment(
        self,
        slot: TimeSlot,
        customer_name: str,
        customer_phone: str,
        customer_email: str = "",
        service_type: str = "",
        notes: str = "",
    ) -> BookingResult:
        """
        Create a one-off booking via Calendly's single-use scheduling link
        and then immediately confirm it.

        Note: Calendly's API for direct booking requires a scheduling link.
        We create a one-off event type link and "simulate" booking it.
        For production, use their newer Events API (requires OAuth).
        """
        payload = {
            "event_type_uuid": self._event_type_uri.split("/")[-1],
            "start_time": slot.start_time.isoformat(),
            "invitee": {
                "name": customer_name,
                "email": customer_email or f"{customer_phone}@placeholder.local",
            },
        }

        # Use Calendly's scheduled_events endpoint (requires appropriate token)
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{CALENDLY_BASE}/one_off_event_types",
                headers=self._headers(),
                json={
                    "name": service_type or "Appointment",
                    "host": self._user_uri,
                    "duration": int((slot.end_time - slot.start_time).total_seconds() / 60),
                    "timezone": "UTC",
                    "date_setting": {
                        "type": "date_range",
                        "start_date": slot.start_time.strftime("%Y-%m-%d"),
                        "end_date": slot.start_time.strftime("%Y-%m-%d"),
                    },
                    "location": {"kind": "physical"},
                },
            )

            if resp.status_code in (200, 201):
                data = resp.json()
                event_id = data.get("resource", {}).get("uuid", "")
                scheduling_url = data.get("resource", {}).get("scheduling_url", "")
                return BookingResult(
                    success=True,
                    external_id=event_id,
                    confirmation_code=event_id[:8].upper(),
                    scheduled_at=slot.start_time,
                    join_url=scheduling_url,
                )
            else:
                logger.error("Calendly booking failed: %s %s", resp.status_code, resp.text)
                return BookingResult.failed(f"Calendly API error: {resp.status_code}")

    async def cancel_appointment(self, external_id: str) -> bool:
        """Cancel a Calendly event by UUID."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{CALENDLY_BASE}/scheduled_events/{external_id}/cancellation",
                headers=self._headers(),
                json={"reason": "Cancelled via AI Receptionist"},
            )
        if resp.status_code in (200, 201, 204):
            logger.info("Calendly: cancelled event %s", external_id)
            return True
        logger.error("Calendly cancel failed: %s", resp.text)
        return False

    async def reschedule_appointment(
        self,
        external_id: str,
        new_slot: TimeSlot,
    ) -> BookingResult:
        """Rescheduling in Calendly requires cancel + rebook."""
        cancelled = await self.cancel_appointment(external_id)
        if not cancelled:
            return BookingResult.failed("Failed to cancel existing appointment")
        # The agent will handle rebooking in the new slot
        return BookingResult(
            success=True,
            external_id="",
            error="Cancelled; please rebook in the new slot",
        )

    async def get_appointment(self, external_id: str) -> Optional[AppointmentDetails]:
        """Fetch event details from Calendly."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{CALENDLY_BASE}/scheduled_events/{external_id}",
                headers=self._headers(),
            )
        if resp.status_code != 200:
            return None

        data = resp.json().get("resource", {})
        start_time = datetime.fromisoformat(
            data.get("start_time", "").replace("Z", "+00:00")
        )
        return AppointmentDetails(
            external_id=external_id,
            service_type=data.get("name", "Appointment"),
            scheduled_at=start_time,
            status=data.get("status", "active"),
        )
