"""Google Calendar integration via the Google Calendar API v3."""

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

GOOGLE_CALENDAR_BASE = "https://www.googleapis.com/calendar/v3"
GOOGLE_OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"


class GoogleCalendarIntegration(CalendarIntegration):
    """
    Google Calendar integration.

    Supports two auth modes:
    1. Service account (recommended for server-to-server, no user interaction)
    2. OAuth2 (for accessing a user's personal calendar)

    Configure via:
      - GOOGLE_SERVICE_ACCOUNT_FILE: Path to service account JSON (mode 1)
      - GOOGLE_CLIENT_ID + GOOGLE_CLIENT_SECRET (mode 2)
      - GOOGLE_CALENDAR_ID: Calendar ID to use (default: "primary")
    """

    def __init__(self, access_token: Optional[str] = None):
        settings = get_settings()
        self._calendar_id = settings.google_calendar_id
        self._service_account_file = settings.google_service_account_file
        self._client_id = settings.google_client_id
        self._client_secret = settings.google_client_secret
        self._access_token = access_token  # Pre-provided (e.g., from OAuth flow)

    @property
    def provider_name(self) -> str:
        return "Google Calendar"

    async def _get_access_token(self) -> str:
        """Get a valid access token, refreshing if needed."""
        if self._access_token:
            return self._access_token

        if self._service_account_file:
            return await self._get_service_account_token()

        raise RuntimeError(
            "No Google credentials configured. Set GOOGLE_SERVICE_ACCOUNT_FILE "
            "or provide an OAuth access token."
        )

    async def _get_service_account_token(self) -> str:
        """Get an access token using a service account JSON file."""
        import json
        import time

        import jwt  # PyJWT

        with open(self._service_account_file) as f:
            sa_creds = json.load(f)

        now = int(time.time())
        payload = {
            "iss": sa_creds["client_email"],
            "scope": "https://www.googleapis.com/auth/calendar",
            "aud": GOOGLE_OAUTH_TOKEN_URL,
            "iat": now,
            "exp": now + 3600,
        }

        private_key = sa_creds["private_key"]
        token = jwt.encode(payload, private_key, algorithm="RS256")

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                GOOGLE_OAUTH_TOKEN_URL,
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": token,
                },
            )
            resp.raise_for_status()
            return resp.json()["access_token"]

    def _headers(self, token: str) -> dict:
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    async def get_available_slots(
        self,
        date: datetime,
        service_type: str = "",
        duration_minutes: int = 60,
    ) -> list[TimeSlot]:
        """
        Check free/busy and return available slots on the given day.
        Business hours: 9am - 5pm (configurable).
        """
        token = await self._get_access_token()
        day_start = date.replace(hour=9, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
        day_end = date.replace(hour=17, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)

        # Query free/busy
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{GOOGLE_CALENDAR_BASE}/freeBusy",
                headers=self._headers(token),
                json={
                    "timeMin": day_start.isoformat(),
                    "timeMax": day_end.isoformat(),
                    "items": [{"id": self._calendar_id}],
                },
            )
            resp.raise_for_status()
            busy_data = resp.json()

        busy_periods = busy_data.get("calendars", {}).get(self._calendar_id, {}).get("busy", [])
        busy_ranges = [
            (
                datetime.fromisoformat(b["start"].replace("Z", "+00:00")),
                datetime.fromisoformat(b["end"].replace("Z", "+00:00")),
            )
            for b in busy_periods
        ]

        # Generate slots every `duration_minutes` during business hours
        slots = []
        current = day_start
        slot_duration = timedelta(minutes=duration_minutes)

        while current + slot_duration <= day_end:
            slot_end = current + slot_duration
            # Check if this slot overlaps any busy period
            is_free = not any(
                b_start < slot_end and b_end > current
                for b_start, b_end in busy_ranges
            )
            if is_free:
                slots.append(TimeSlot(start_time=current, end_time=slot_end))
            current += slot_duration

        logger.info("Google Calendar: found %d available slots on %s", len(slots), date.date())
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
        """Create a Google Calendar event."""
        token = await self._get_access_token()

        event_body = {
            "summary": f"{service_type or 'Appointment'} — {customer_name}",
            "description": f"Customer: {customer_name}\nPhone: {customer_phone}\n\n{notes}",
            "start": {
                "dateTime": slot.start_time.isoformat(),
                "timeZone": "UTC",
            },
            "end": {
                "dateTime": slot.end_time.isoformat(),
                "timeZone": "UTC",
            },
            "attendees": [
                {"displayName": customer_name, "email": customer_email or "noreply@placeholder.local"},
            ],
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "email", "minutes": 24 * 60},
                    {"method": "popup", "minutes": 60},
                ],
            },
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{GOOGLE_CALENDAR_BASE}/calendars/{self._calendar_id}/events",
                headers=self._headers(token),
                json=event_body,
            )

        if resp.status_code in (200, 201):
            data = resp.json()
            event_id = data["id"]
            logger.info("Google Calendar: booked event %s", event_id)
            return BookingResult(
                success=True,
                external_id=event_id,
                confirmation_code=event_id[:8].upper(),
                scheduled_at=slot.start_time,
                join_url=data.get("htmlLink", ""),
            )
        else:
            logger.error("Google Calendar booking failed: %s %s", resp.status_code, resp.text)
            return BookingResult.failed(f"Google Calendar API error: {resp.status_code}")

    async def cancel_appointment(self, external_id: str) -> bool:
        """Delete a Google Calendar event."""
        token = await self._get_access_token()
        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"{GOOGLE_CALENDAR_BASE}/calendars/{self._calendar_id}/events/{external_id}",
                headers=self._headers(token),
            )
        if resp.status_code in (200, 204):
            logger.info("Google Calendar: cancelled event %s", external_id)
            return True
        logger.error("Google Calendar cancel failed: %d %s", resp.status_code, resp.text)
        return False

    async def reschedule_appointment(
        self,
        external_id: str,
        new_slot: TimeSlot,
    ) -> BookingResult:
        """Patch the event's start/end time."""
        token = await self._get_access_token()
        patch_body = {
            "start": {"dateTime": new_slot.start_time.isoformat(), "timeZone": "UTC"},
            "end": {"dateTime": new_slot.end_time.isoformat(), "timeZone": "UTC"},
        }
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{GOOGLE_CALENDAR_BASE}/calendars/{self._calendar_id}/events/{external_id}",
                headers=self._headers(token),
                json=patch_body,
            )
        if resp.status_code == 200:
            return BookingResult(
                success=True,
                external_id=external_id,
                scheduled_at=new_slot.start_time,
            )
        return BookingResult.failed(f"Google Calendar patch failed: {resp.status_code}")

    async def get_appointment(self, external_id: str) -> Optional[AppointmentDetails]:
        """Fetch a Google Calendar event by ID."""
        token = await self._get_access_token()
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{GOOGLE_CALENDAR_BASE}/calendars/{self._calendar_id}/events/{external_id}",
                headers=self._headers(token),
            )
        if resp.status_code != 200:
            return None

        data = resp.json()
        start_str = data.get("start", {}).get("dateTime", "")
        start_time = datetime.fromisoformat(start_str) if start_str else datetime.now(timezone.utc)

        return AppointmentDetails(
            external_id=external_id,
            service_type=data.get("summary", "Appointment"),
            scheduled_at=start_time,
            status=data.get("status", "confirmed"),
            notes=data.get("description", ""),
        )
