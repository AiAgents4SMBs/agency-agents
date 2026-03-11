"""Tool executor — runs tool calls from Claude and returns results."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import pytz
from sqlalchemy.ext.asyncio import AsyncSession

from ai_receptionist.config import get_settings
from ai_receptionist.db.models import RequestType
from ai_receptionist.db.repository import (
    AppointmentRepository,
    CustomerRepository,
    ServiceRequestRepository,
)
from ai_receptionist.integrations.base import CalendarIntegration, TimeSlot

logger = logging.getLogger(__name__)


class ToolExecutor:
    """
    Executes tool calls from the Claude agent.

    Has access to:
    - Database session (for persistent storage)
    - Calendar integration (for external booking)
    - Twilio client (for SMS)
    - Transfer callback (for call transfer)
    """

    def __init__(
        self,
        session: AsyncSession,
        call_id: str,
        caller_phone: str,
        calendar: Optional[CalendarIntegration] = None,
        transfer_callback: Optional[Callable[[str, str], None]] = None,
        end_call_callback: Optional[Callable[[str], None]] = None,
    ):
        self.session = session
        self.call_id = call_id
        self.caller_phone = caller_phone
        self.calendar = calendar
        self.transfer_callback = transfer_callback
        self.end_call_callback = end_call_callback

        self.settings = get_settings()
        self._customer_repo = CustomerRepository(session)
        self._appt_repo = AppointmentRepository(session)
        self._req_repo = ServiceRequestRepository(session)

        # Track if we need to transfer or end
        self.should_transfer = False
        self.should_end = False
        self.transfer_to: str = ""

    async def execute(self, tool_name: str, tool_input: dict) -> str:
        """Dispatch a tool call and return the result as a JSON string."""
        logger.info("Executing tool: %s input=%s", tool_name, tool_input)

        handlers = {
            "get_customer_info": self._get_customer_info,
            "update_customer_info": self._update_customer_info,
            "get_available_slots": self._get_available_slots,
            "book_appointment": self._book_appointment,
            "get_upcoming_appointments": self._get_upcoming_appointments,
            "cancel_appointment": self._cancel_appointment,
            "reschedule_appointment": self._reschedule_appointment,
            "log_warranty_request": self._log_warranty_request,
            "log_general_request": self._log_general_request,
            "transfer_to_human": self._transfer_to_human,
            "send_sms_confirmation": self._send_sms_confirmation,
            "get_business_info": self._get_business_info,
            "end_call": self._end_call,
        }

        handler = handlers.get(tool_name)
        if not handler:
            return json.dumps({"error": f"Unknown tool: {tool_name}"})

        try:
            result = await handler(**tool_input)
            await self.session.commit()
            return json.dumps(result)
        except Exception as e:
            logger.error("Tool %s failed: %s", tool_name, e, exc_info=True)
            await self.session.rollback()
            return json.dumps({"error": str(e)})

    # ── Tool Implementations ──────────────────────────────────────────────────

    async def _get_customer_info(self, phone_number: str) -> dict:
        customer = await self._customer_repo.get_by_phone(phone_number)
        if not customer:
            return {
                "found": False,
                "message": "No existing customer record for this phone number.",
            }
        return {
            "found": True,
            "customer_id": customer.id,
            "name": customer.name or "Unknown",
            "email": customer.email or "",
            "notes": customer.notes or "",
            "phone": customer.phone_number,
        }

    async def _update_customer_info(
        self,
        phone_number: str,
        name: Optional[str] = None,
        email: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> dict:
        customer, created = await self._customer_repo.get_or_create(
            phone=phone_number, name=name
        )
        updates = {}
        if name:
            updates["name"] = name
        if email:
            updates["email"] = email
        if notes:
            updates["notes"] = notes
        if updates:
            await self._customer_repo.update(customer, **updates)
        return {
            "success": True,
            "created": created,
            "customer_id": customer.id,
            "message": f"Customer {'created' if created else 'updated'} successfully.",
        }

    async def _get_available_slots(
        self,
        date: str,
        service_type: str = "",
        duration_minutes: int = 60,
    ) -> dict:
        try:
            parsed_date = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return {"error": f"Invalid date format: {date}. Use YYYY-MM-DD."}

        if not self.calendar:
            # Generate mock slots when no calendar is configured
            slots = self._generate_mock_slots(parsed_date, duration_minutes)
            return {
                "date": date,
                "slots": slots,
                "provider": "internal",
                "note": "No external calendar connected — these are estimated slots.",
            }

        slots = await self.calendar.get_available_slots(
            date=parsed_date,
            service_type=service_type,
            duration_minutes=duration_minutes,
        )

        if not slots:
            return {
                "date": date,
                "slots": [],
                "message": f"No available slots on {date}. Try another day.",
            }

        return {
            "date": date,
            "slots": [
                {
                    "slot_id": s.slot_id or s.start_time.isoformat(),
                    "start_time": s.start_time.strftime("%I:%M %p"),
                    "end_time": s.end_time.strftime("%I:%M %p"),
                    "start_iso": s.start_time.isoformat(),
                }
                for s in slots[:8]  # Limit to 8 slots for readability
            ],
            "provider": self.calendar.provider_name,
        }

    def _generate_mock_slots(self, date: datetime, duration_minutes: int) -> list[dict]:
        """Generate plausible time slots when no calendar is configured."""
        from datetime import timedelta

        slots = []
        hour = 9  # Start at 9 AM
        for _ in range(8):
            start = date.replace(hour=hour, minute=0)
            end = start + timedelta(minutes=duration_minutes)
            if start.hour >= 17:  # Stop at 5 PM
                break
            slots.append({
                "slot_id": start.isoformat(),
                "start_time": start.strftime("%I:%M %p"),
                "end_time": end.strftime("%I:%M %p"),
                "start_iso": start.isoformat(),
            })
            hour += 1
        return slots

    async def _book_appointment(
        self,
        customer_phone: str,
        customer_name: str,
        service_type: str,
        date: str,
        time: str,
        customer_email: str = "",
        duration_minutes: int = 60,
        notes: str = "",
    ) -> dict:
        from datetime import timedelta

        # Parse date + time
        try:
            scheduled_at = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            return {"error": f"Invalid date/time: {date} {time}. Use YYYY-MM-DD and HH:MM."}

        # Get or create customer
        customer, _ = await self._customer_repo.get_or_create(
            phone=customer_phone, name=customer_name
        )
        if customer_email and not customer.email:
            await self._customer_repo.update(customer, email=customer_email)

        external_id = None
        provider_name = None
        confirmation_code = None

        # Try external calendar first
        if self.calendar:
            slot = TimeSlot(
                start_time=scheduled_at,
                end_time=scheduled_at + timedelta(minutes=duration_minutes),
            )
            result = await self.calendar.book_appointment(
                slot=slot,
                customer_name=customer_name,
                customer_phone=customer_phone,
                customer_email=customer_email,
                service_type=service_type,
                notes=notes,
            )
            if not result.success:
                return {"error": f"Booking failed: {result.error}"}
            external_id = result.external_id
            provider_name = self.calendar.provider_name
            confirmation_code = result.confirmation_code

        # Save to local DB
        appt = await self._appt_repo.create(
            customer_id=customer.id,
            service_type=service_type,
            scheduled_at=scheduled_at,
            duration_minutes=duration_minutes,
            notes=notes,
            external_id=external_id,
            provider=provider_name,
            call_id=self.call_id,
        )

        formatted_time = scheduled_at.strftime("%A, %B %d at %I:%M %p")
        return {
            "success": True,
            "appointment_id": appt.id,
            "external_id": external_id,
            "confirmation_code": confirmation_code or appt.id[:8].upper(),
            "customer_name": customer_name,
            "service_type": service_type,
            "scheduled_at": formatted_time,
            "duration_minutes": duration_minutes,
            "provider": provider_name or "internal",
            "message": (
                f"Appointment booked for {customer_name} on {formatted_time} "
                f"for {service_type}. Confirmation: {confirmation_code or appt.id[:8].upper()}"
            ),
        }

    async def _get_upcoming_appointments(self, phone_number: str) -> dict:
        customer = await self._customer_repo.get_by_phone(phone_number)
        if not customer:
            return {"found": False, "appointments": [], "message": "No customer record found."}

        appointments = await self._appt_repo.get_upcoming_for_customer(customer.id)
        if not appointments:
            return {
                "found": True,
                "appointments": [],
                "message": "No upcoming appointments found for this customer.",
            }

        return {
            "found": True,
            "appointments": [
                {
                    "appointment_id": a.id,
                    "service_type": a.service_type,
                    "scheduled_at": a.scheduled_at.strftime("%A, %B %d at %I:%M %p"),
                    "scheduled_at_iso": a.scheduled_at.isoformat(),
                    "status": a.status.value,
                    "notes": a.notes or "",
                }
                for a in appointments
            ],
        }

    async def _cancel_appointment(
        self,
        appointment_id: str,
        reason: str = "",
    ) -> dict:
        appt = await self._appt_repo.get_by_id(appointment_id)
        if not appt:
            return {"error": f"Appointment {appointment_id} not found."}

        # Cancel in external calendar if applicable
        if self.calendar and appt.external_id:
            success = await self.calendar.cancel_appointment(appt.external_id)
            if not success:
                logger.warning("External calendar cancel failed for %s", appt.external_id)

        # Cancel in local DB
        await self._appt_repo.cancel(appointment_id)

        formatted_time = appt.scheduled_at.strftime("%A, %B %d at %I:%M %p")
        return {
            "success": True,
            "appointment_id": appointment_id,
            "service_type": appt.service_type,
            "was_scheduled_at": formatted_time,
            "message": f"Appointment for {appt.service_type} on {formatted_time} has been cancelled.",
        }

    async def _reschedule_appointment(
        self,
        appointment_id: str,
        new_date: str,
        new_time: str,
    ) -> dict:
        from datetime import timedelta

        appt = await self._appt_repo.get_by_id(appointment_id)
        if not appt:
            return {"error": f"Appointment {appointment_id} not found."}

        try:
            new_scheduled_at = datetime.strptime(f"{new_date} {new_time}", "%Y-%m-%d %H:%M").replace(
                tzinfo=timezone.utc
            )
        except ValueError:
            return {"error": f"Invalid date/time format."}

        # Reschedule in external calendar
        if self.calendar and appt.external_id:
            slot = TimeSlot(
                start_time=new_scheduled_at,
                end_time=new_scheduled_at + timedelta(minutes=appt.duration_minutes),
            )
            result = await self.calendar.reschedule_appointment(appt.external_id, slot)
            if not result.success:
                return {"error": f"Reschedule failed: {result.error}"}

        # Update local DB
        await self._appt_repo.reschedule(appointment_id, new_scheduled_at)

        old_time = appt.scheduled_at.strftime("%A, %B %d at %I:%M %p")
        new_time_str = new_scheduled_at.strftime("%A, %B %d at %I:%M %p")
        return {
            "success": True,
            "appointment_id": appointment_id,
            "service_type": appt.service_type,
            "old_time": old_time,
            "new_time": new_time_str,
            "message": f"Appointment rescheduled from {old_time} to {new_time_str}.",
        }

    async def _log_warranty_request(
        self,
        customer_phone: str,
        product_name: str,
        issue_description: str,
        customer_name: Optional[str] = None,
        purchase_date: Optional[str] = None,
        serial_number: Optional[str] = None,
        priority: str = "normal",
    ) -> dict:
        customer, _ = await self._customer_repo.get_or_create(
            phone=customer_phone, name=customer_name
        )

        req = await self._req_repo.create(
            request_type=RequestType.WARRANTY,
            title=f"Warranty Request — {product_name}",
            description=issue_description,
            customer_id=customer.id,
            call_id=self.call_id,
            priority=priority,
            product_name=product_name,
            purchase_date=purchase_date,
            serial_number=serial_number,
        )

        return {
            "success": True,
            "request_id": req.id,
            "product_name": product_name,
            "priority": priority,
            "message": (
                f"Warranty request logged for {product_name}. "
                f"Reference number: {req.id[:8].upper()}. "
                f"A team member will follow up with {customer_name or 'you'} shortly."
            ),
        }

    async def _log_general_request(
        self,
        customer_phone: str,
        request_type: str,
        title: str,
        description: str,
        customer_name: Optional[str] = None,
        priority: str = "normal",
    ) -> dict:
        from ai_receptionist.db.models import RequestType as RT

        type_map = {
            "general_inquiry": RT.GENERAL_INQUIRY,
            "complaint": RT.COMPLAINT,
            "feedback": RT.GENERAL_INQUIRY,
            "price_inquiry": RT.GENERAL_INQUIRY,
            "service_info": RT.GENERAL_INQUIRY,
            "other": RT.OTHER,
        }
        rt = type_map.get(request_type, RT.OTHER)

        customer, _ = await self._customer_repo.get_or_create(
            phone=customer_phone, name=customer_name
        )

        req = await self._req_repo.create(
            request_type=rt,
            title=title,
            description=description,
            customer_id=customer.id,
            call_id=self.call_id,
            priority=priority,
        )

        return {
            "success": True,
            "request_id": req.id,
            "reference": req.id[:8].upper(),
            "message": (
                f"Request logged: '{title}'. "
                f"Reference: {req.id[:8].upper()}. "
                f"We'll follow up soon."
            ),
        }

    async def _transfer_to_human(self, reason: str, summary: str = "") -> dict:
        """Signal that the call should be transferred."""
        settings = get_settings()
        if not settings.operator_phone:
            return {
                "success": False,
                "message": "No operator phone number configured. Cannot transfer.",
            }

        self.should_transfer = True
        self.transfer_to = settings.operator_phone
        logger.info("Transfer requested: reason=%s", reason)

        return {
            "success": True,
            "transfer_to": settings.operator_phone,
            "reason": reason,
            "summary": summary,
            "message": "I'll connect you with a team member right away. Please hold.",
        }

    async def _send_sms_confirmation(self, to_number: str, message: str) -> dict:
        """Send an SMS via Twilio."""
        settings = get_settings()
        if not settings.enable_sms_confirmations:
            return {"success": False, "message": "SMS confirmations are disabled."}
        if not (settings.twilio_account_sid and settings.twilio_auth_token):
            return {"success": False, "message": "Twilio not configured for SMS."}

        try:
            from twilio.rest import Client
            client = Client(settings.twilio_account_sid, settings.twilio_auth_token)
            msg = client.messages.create(
                body=message,
                from_=settings.twilio_phone_number,
                to=to_number,
            )
            logger.info("SMS sent to %s: sid=%s", to_number, msg.sid)
            return {"success": True, "message_sid": msg.sid}
        except Exception as e:
            logger.error("SMS send failed: %s", e)
            return {"success": False, "error": str(e)}

    async def _get_business_info(self, info_type: str) -> dict:
        settings = get_settings()
        if info_type == "hours":
            return {
                "monday_friday": settings.business_hours_mon_fri,
                "saturday": settings.business_hours_sat,
                "sunday": settings.business_hours_sun,
                "timezone": settings.business_timezone,
            }
        elif info_type == "address":
            return {"address": settings.business_address}
        elif info_type == "contact":
            return {
                "phone": settings.business_phone,
                "email": settings.business_email,
                "website": settings.business_website,
            }
        else:  # "all"
            return {
                "name": settings.business_name,
                "address": settings.business_address,
                "phone": settings.business_phone,
                "email": settings.business_email,
                "website": settings.business_website,
                "hours": {
                    "monday_friday": settings.business_hours_mon_fri,
                    "saturday": settings.business_hours_sat,
                    "sunday": settings.business_hours_sun,
                },
                "timezone": settings.business_timezone,
            }

    async def _end_call(self, summary: str) -> dict:
        """Signal graceful call end."""
        self.should_end = True
        logger.info("Call end requested. Summary: %s", summary)
        return {
            "success": True,
            "summary": summary,
            "message": "Thank you for calling. Have a great day!",
        }
