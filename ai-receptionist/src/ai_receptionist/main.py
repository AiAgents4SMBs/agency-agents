"""
FastAPI application — entry point for the AI Receptionist server.

Routes:
  POST /incoming-call        Twilio webhook for new inbound calls
  GET  /ws/call/{call_sid}   Twilio Media Stream WebSocket
  POST /transfer/{call_sid}  Internal: trigger call transfer
  GET  /health               Health check
  GET  /calls                Recent call log (admin)
  GET  /calls/{call_id}      Single call details (admin)
  GET  /appointments         Upcoming appointments (admin)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.ext.asyncio import AsyncSession

from ai_receptionist.agent.receptionist import ReceptionistAgent
from ai_receptionist.config import get_settings
from ai_receptionist.db.repository import (
    AppointmentRepository,
    CallLogRepository,
    CustomerRepository,
    get_session_factory,
    init_db,
)
from ai_receptionist.integrations.factory import get_calendar_integration
from ai_receptionist.telephony.twilio_handler import (
    TwilioMediaStreamHandler,
    build_incoming_call_twiml,
    build_transfer_twiml,
)

logger = logging.getLogger(__name__)


# ── Active call registry ──────────────────────────────────────────────────────
# Keeps ReceptionistAgent instances alive for the duration of each call
_active_agents: dict[str, ReceptionistAgent] = {}


# ── Lifespan ──────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.value),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    logger.info("Starting AI Receptionist for %s", settings.business_name)
    await init_db()
    logger.info("Database initialized")
    yield
    logger.info("Shutting down AI Receptionist")
    _active_agents.clear()


# ── App ───────────────────────────────────────────────────────────────────────

app = FastAPI(
    title="AI Receptionist",
    description="Automated inbound call handling for small businesses",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Dependencies ──────────────────────────────────────────────────────────────

async def get_session() -> AsyncSession:
    factory = get_session_factory()
    async with factory() as session:
        yield session


# ── Health ────────────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    settings = get_settings()
    configured = settings.is_configured()
    return {
        "status": "ok",
        "business": settings.business_name,
        "configured": configured,
        "active_calls": len(_active_agents),
    }


# ── Twilio Webhooks ───────────────────────────────────────────────────────────

@app.post("/incoming-call")
async def incoming_call(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """
    Twilio calls this webhook when a new inbound call arrives.
    We return TwiML that connects the call to our WebSocket stream.
    """
    form = await request.form()
    call_sid = form.get("CallSid", "")
    from_number = form.get("From", "")
    to_number = form.get("To", "")

    logger.info("Incoming call: sid=%s from=%s to=%s", call_sid, from_number, to_number)

    # Create the agent for this call
    calendar = get_calendar_integration()
    agent = ReceptionistAgent(session=session, calendar=calendar)
    _active_agents[call_sid] = agent

    # Return TwiML to start media streaming
    twiml = build_incoming_call_twiml(call_sid)
    return PlainTextResponse(content=twiml, media_type="application/xml")


@app.websocket("/ws/call/{call_sid}")
async def media_stream(websocket: WebSocket, call_sid: str):
    """
    Twilio connects here after /incoming-call returns the <Stream> TwiML.
    Audio flows bidirectionally over this WebSocket.
    """
    agent = _active_agents.get(call_sid)
    if not agent:
        # Agent may not be ready yet (race condition) — create a fresh one
        settings = get_settings()
        factory = get_session_factory()
        async with factory() as session:
            calendar = get_calendar_integration()
            agent = ReceptionistAgent(session=session, calendar=calendar)
            _active_agents[call_sid] = agent

    handler = TwilioMediaStreamHandler(websocket=websocket, agent=agent)
    try:
        await handler.run()
    finally:
        # Clean up after call ends
        _active_agents.pop(call_sid, None)


@app.post("/transfer/{call_sid}")
async def transfer_call(call_sid: str):
    """Trigger a call transfer for the given call SID."""
    settings = get_settings()
    if not settings.operator_phone:
        raise HTTPException(400, "No operator phone configured")

    twiml = build_transfer_twiml(settings.operator_phone, call_sid)
    return PlainTextResponse(content=twiml, media_type="application/xml")


@app.post("/call-status")
async def call_status_callback(
    request: Request,
    session: AsyncSession = Depends(get_session),
):
    """Twilio status callback for call state changes."""
    form = await request.form()
    call_sid = form.get("CallSid", "")
    status = form.get("CallStatus", "")
    duration = form.get("CallDuration", "0")

    logger.info("Call status: sid=%s status=%s duration=%ss", call_sid, status, duration)

    if status in ("completed", "busy", "no-answer", "failed"):
        agent = _active_agents.pop(call_sid, None)
        if agent:
            await agent.on_call_ended(call_sid)

    return PlainTextResponse("OK")


# ── Admin API ─────────────────────────────────────────────────────────────────

@app.get("/calls")
async def list_calls(
    limit: int = 20,
    session: AsyncSession = Depends(get_session),
):
    """Return recent call logs."""
    repo = CallLogRepository(session)
    calls = await repo.recent_calls(limit=limit)
    return {
        "calls": [
            {
                "id": c.id,
                "call_sid": c.call_sid,
                "from_number": c.from_number,
                "status": c.status.value,
                "duration_seconds": c.duration_seconds,
                "started_at": c.started_at.isoformat() if c.started_at else None,
                "summary": c.summary,
            }
            for c in calls
        ]
    }


@app.get("/calls/{call_id}")
async def get_call(
    call_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Return full details for a single call."""
    repo = CallLogRepository(session)
    call = await repo.get_by_id(call_id)
    if not call:
        raise HTTPException(404, "Call not found")

    return {
        "id": call.id,
        "call_sid": call.call_sid,
        "from_number": call.from_number,
        "status": call.status.value,
        "duration_seconds": call.duration_seconds,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "ended_at": call.ended_at.isoformat() if call.ended_at else None,
        "summary": call.summary,
        "transcript": call.transcript,
    }


@app.get("/appointments")
async def list_appointments(
    phone: str | None = None,
    session: AsyncSession = Depends(get_session),
):
    """Return upcoming appointments, optionally filtered by phone."""
    if phone:
        customer_repo = CustomerRepository(session)
        customer = await customer_repo.get_by_phone(phone)
        if not customer:
            return {"appointments": []}
        appt_repo = AppointmentRepository(session)
        appointments = await appt_repo.get_upcoming_for_customer(customer.id)
    else:
        # Return all upcoming (simplified)
        from sqlalchemy import select
        from datetime import timezone
        from datetime import datetime
        from ai_receptionist.db.models import Appointment, AppointmentStatus
        async with session:
            result = await session.execute(
                select(Appointment)
                .where(
                    Appointment.scheduled_at >= datetime.now(timezone.utc),
                    Appointment.status.in_([AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED]),
                )
                .order_by(Appointment.scheduled_at)
                .limit(50)
            )
            appointments = list(result.scalars().all())

    return {
        "appointments": [
            {
                "id": a.id,
                "service_type": a.service_type,
                "scheduled_at": a.scheduled_at.isoformat(),
                "status": a.status.value,
                "notes": a.notes,
            }
            for a in appointments
        ]
    }
