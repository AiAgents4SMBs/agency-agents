"""SMS notification service using Twilio."""

from __future__ import annotations

import logging

from ai_receptionist.config import get_settings
from ai_receptionist.db.models import Appointment

logger = logging.getLogger(__name__)


class SMSService:
    """Handles sending SMS confirmations and notifications via Twilio."""

    def __init__(self):
        settings = get_settings()
        self.settings = settings
        self._client = None

    def _get_client(self):
        if self._client is None:
            from twilio.rest import Client
            self._client = Client(
                self.settings.twilio_account_sid,
                self.settings.twilio_auth_token,
            )
        return self._client

    async def send_booking_confirmation(
        self,
        to_number: str,
        customer_name: str,
        appointment: Appointment,
    ) -> bool:
        """Send an appointment booking confirmation SMS."""
        formatted_time = appointment.scheduled_at.strftime("%A, %B %d at %I:%M %p")
        message = (
            f"Hi {customer_name}! Your appointment for {appointment.service_type} "
            f"at {self.settings.business_name} is confirmed for {formatted_time}. "
            f"Confirmation #: {appointment.id[:8].upper()}. "
            f"Questions? Call {self.settings.business_phone}."
        )
        return await self._send(to_number, message)

    async def send_cancellation_confirmation(
        self,
        to_number: str,
        customer_name: str,
        appointment: Appointment,
    ) -> bool:
        """Send a cancellation confirmation SMS."""
        formatted_time = appointment.scheduled_at.strftime("%A, %B %d at %I:%M %p")
        message = (
            f"Hi {customer_name}, your {appointment.service_type} appointment "
            f"at {self.settings.business_name} on {formatted_time} has been cancelled. "
            f"To rebook, call {self.settings.business_phone}."
        )
        return await self._send(to_number, message)

    async def send_request_confirmation(
        self,
        to_number: str,
        customer_name: str,
        request_type: str,
        reference_id: str,
    ) -> bool:
        """Send a general request confirmation SMS."""
        message = (
            f"Hi {customer_name}, your {request_type} request has been logged at "
            f"{self.settings.business_name}. Reference #: {reference_id}. "
            f"We'll follow up soon. Questions? Call {self.settings.business_phone}."
        )
        return await self._send(to_number, message)

    async def _send(self, to_number: str, message: str) -> bool:
        """Send an SMS message. Returns True on success."""
        if not self.settings.enable_sms_confirmations:
            logger.debug("SMS disabled — would have sent to %s: %s", to_number, message[:50])
            return False

        if not (self.settings.twilio_account_sid and self.settings.twilio_auth_token):
            logger.warning("Twilio not configured — cannot send SMS")
            return False

        try:
            client = self._get_client()
            msg = client.messages.create(
                body=message,
                from_=self.settings.twilio_phone_number,
                to=to_number,
            )
            logger.info("SMS sent to %s: sid=%s", to_number, msg.sid)
            return True
        except Exception as e:
            logger.error("SMS failed to %s: %s", to_number, e)
            return False
