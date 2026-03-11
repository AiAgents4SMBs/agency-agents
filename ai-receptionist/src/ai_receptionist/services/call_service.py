"""High-level call management service."""

from __future__ import annotations

import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from ai_receptionist.db.models import CallStatus
from ai_receptionist.db.repository import CallLogRepository, CustomerRepository

logger = logging.getLogger(__name__)


class CallService:
    """Orchestrates call lifecycle operations."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self._call_repo = CallLogRepository(session)
        self._customer_repo = CustomerRepository(session)

    async def start_call(
        self,
        call_sid: str,
        from_number: str,
        to_number: str,
    ) -> tuple[str, Optional[str]]:
        """
        Initialize a call record and look up the caller.

        Returns (call_id, customer_name_or_None).
        """
        # Look up existing customer
        customer = await self._customer_repo.get_by_phone(from_number)
        customer_id = customer.id if customer else None
        customer_name = customer.name if customer else None

        # Create call log
        call = await self._call_repo.create(
            call_sid=call_sid,
            from_number=from_number,
            to_number=to_number,
            customer_id=customer_id,
        )
        await self.session.commit()

        logger.info(
            "Call started: sid=%s from=%s customer=%s",
            call_sid,
            from_number,
            customer_name or "unknown",
        )
        return call.id, customer_name

    async def end_call(
        self,
        call_id: str,
        duration_seconds: Optional[int] = None,
        summary: Optional[str] = None,
        transcript: Optional[str] = None,
    ) -> None:
        """Complete and record a call."""
        await self._call_repo.complete_call(
            call_id=call_id,
            duration_seconds=duration_seconds,
            summary=summary,
            transcript=transcript,
        )
        await self.session.commit()
        logger.info("Call completed: id=%s duration=%ss", call_id, duration_seconds)

    async def get_call_history_for_number(
        self, phone_number: str, limit: int = 5
    ) -> list[dict]:
        """Return recent call history for a phone number (for agent context)."""
        customer = await self._customer_repo.get_by_phone(phone_number)
        if not customer:
            return []

        # Get last N calls for this customer
        from sqlalchemy import select
        from ai_receptionist.db.models import CallLog

        result = await self.session.execute(
            select(CallLog)
            .where(CallLog.customer_id == customer.id, CallLog.status == CallStatus.COMPLETED)
            .order_by(CallLog.started_at.desc())
            .limit(limit)
        )
        calls = list(result.scalars().all())

        return [
            {
                "date": c.started_at.strftime("%B %d, %Y") if c.started_at else "",
                "summary": c.summary or "No summary",
                "duration": f"{c.duration_seconds}s" if c.duration_seconds else "unknown",
            }
            for c in calls
        ]
