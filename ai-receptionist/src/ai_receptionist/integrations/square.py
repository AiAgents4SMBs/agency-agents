"""Square Appointments integration."""

from __future__ import annotations

import logging
import uuid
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

SQUARE_SANDBOX = "https://connect.squareupsandbox.com/v2"
SQUARE_PRODUCTION = "https://connect.squareup.com/v2"


class SquareIntegration(CalendarIntegration):
    """
    Square Appointments integration.

    Requires:
      - SQUARE_ACCESS_TOKEN: From Square Developer Dashboard
      - SQUARE_ENVIRONMENT: "sandbox" or "production"
      - SQUARE_LOCATION_ID: Your Square location ID
      - SQUARE_SERVICE_ID: The service variation ID to book
    """

    def __init__(self):
        settings = get_settings()
        self._token = settings.square_access_token
        self._env = settings.square_environment
        self._location_id = settings.square_location_id
        self._service_id = settings.square_service_id
        self._base_url = SQUARE_SANDBOX if self._env == "sandbox" else SQUARE_PRODUCTION

    @property
    def provider_name(self) -> str:
        return "Square"

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Square-Version": "2024-11-20",
        }

    async def get_available_slots(
        self,
        date: datetime,
        service_type: str = "",
        duration_minutes: int = 60,
    ) -> list[TimeSlot]:
        """Fetch available booking slots from Square."""
        start = date.replace(hour=0, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
        end = start + timedelta(days=1)

        payload = {
            "query": {
                "filter": {
                    "location_id": self._location_id,
                    "segment_filters": [
                        {
                            "service_variation_id": self._service_id,
                        }
                    ],
                    "start_at_filter": {
                        "start_at": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "end_at": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    },
                }
            }
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/bookings/availability/search",
                headers=self._headers(),
                json=payload,
            )

        if resp.status_code != 200:
            logger.error("Square availability error: %s", resp.text)
            return []

        data = resp.json()
        slots = []
        for avail in data.get("availabilities", []):
            start_at = datetime.fromisoformat(
                avail["start_at"].replace("Z", "+00:00")
            )
            end_at = start_at + timedelta(minutes=duration_minutes)
            slots.append(
                TimeSlot(
                    start_time=start_at,
                    end_time=end_at,
                    slot_id=avail["start_at"],
                )
            )

        logger.info("Square: found %d available slots on %s", len(slots), date.date())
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
        """Create a Square booking."""
        # First, create or find a customer
        customer_id = await self._get_or_create_customer(
            name=customer_name,
            phone=customer_phone,
            email=customer_email,
        )

        payload = {
            "idempotency_key": str(uuid.uuid4()),
            "booking": {
                "location_id": self._location_id,
                "customer_id": customer_id,
                "customer_note": notes,
                "start_at": slot.start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "appointment_segments": [
                    {
                        "service_variation_id": self._service_id,
                        "duration_minutes": int(
                            (slot.end_time - slot.start_time).total_seconds() / 60
                        ),
                    }
                ],
            },
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/bookings",
                headers=self._headers(),
                json=payload,
            )

        if resp.status_code in (200, 201):
            data = resp.json()
            booking = data.get("booking", {})
            booking_id = booking.get("id", "")
            logger.info("Square: booked appointment %s", booking_id)
            return BookingResult(
                success=True,
                external_id=booking_id,
                confirmation_code=booking_id[:8].upper(),
                scheduled_at=slot.start_time,
            )
        else:
            errors = resp.json().get("errors", [{}])
            error_msg = errors[0].get("detail", "Unknown error") if errors else resp.text
            logger.error("Square booking failed: %s", error_msg)
            return BookingResult.failed(f"Square booking error: {error_msg}")

    async def cancel_appointment(self, external_id: str) -> bool:
        """Cancel a Square booking."""
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self._base_url}/bookings/{external_id}/cancel",
                headers=self._headers(),
                json={"idempotency_key": str(uuid.uuid4())},
            )
        if resp.status_code == 200:
            logger.info("Square: cancelled booking %s", external_id)
            return True
        logger.error("Square cancel failed: %d %s", resp.status_code, resp.text)
        return False

    async def reschedule_appointment(
        self,
        external_id: str,
        new_slot: TimeSlot,
    ) -> BookingResult:
        """Update a Square booking's start time."""
        payload = {
            "idempotency_key": str(uuid.uuid4()),
            "booking": {
                "start_at": new_slot.start_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "appointment_segments": [
                    {
                        "service_variation_id": self._service_id,
                        "duration_minutes": int(
                            (new_slot.end_time - new_slot.start_time).total_seconds() / 60
                        ),
                    }
                ],
            },
        }

        async with httpx.AsyncClient() as client:
            resp = await client.put(
                f"{self._base_url}/bookings/{external_id}",
                headers=self._headers(),
                json=payload,
            )

        if resp.status_code == 200:
            return BookingResult(
                success=True,
                external_id=external_id,
                scheduled_at=new_slot.start_time,
            )
        return BookingResult.failed(f"Square reschedule failed: {resp.status_code}")

    async def get_appointment(self, external_id: str) -> Optional[AppointmentDetails]:
        """Fetch a Square booking by ID."""
        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self._base_url}/bookings/{external_id}",
                headers=self._headers(),
            )
        if resp.status_code != 200:
            return None

        booking = resp.json().get("booking", {})
        start_str = booking.get("start_at", "")
        start_time = (
            datetime.fromisoformat(start_str.replace("Z", "+00:00"))
            if start_str
            else datetime.now(timezone.utc)
        )
        return AppointmentDetails(
            external_id=external_id,
            service_type=booking.get("appointment_segments", [{}])[0].get("service_variation_id", ""),
            scheduled_at=start_time,
            status=booking.get("status", "ACCEPTED"),
            notes=booking.get("customer_note", ""),
        )

    async def _get_or_create_customer(
        self,
        name: str,
        phone: str,
        email: str = "",
    ) -> str:
        """Find or create a Square customer, returning their ID."""
        # Search by phone
        async with httpx.AsyncClient() as client:
            search_resp = await client.post(
                f"{self._base_url}/customers/search",
                headers=self._headers(),
                json={
                    "query": {
                        "filter": {
                            "phone_number": {"exact": phone},
                        }
                    }
                },
            )

        if search_resp.status_code == 200:
            customers = search_resp.json().get("customers", [])
            if customers:
                return customers[0]["id"]

        # Create new customer
        name_parts = name.split(" ", 1)
        create_payload = {
            "idempotency_key": str(uuid.uuid4()),
            "given_name": name_parts[0],
            "family_name": name_parts[1] if len(name_parts) > 1 else "",
            "phone_number": phone,
        }
        if email:
            create_payload["email_address"] = email

        async with httpx.AsyncClient() as client:
            create_resp = await client.post(
                f"{self._base_url}/customers",
                headers=self._headers(),
                json=create_payload,
            )
            create_resp.raise_for_status()
            return create_resp.json()["customer"]["id"]
