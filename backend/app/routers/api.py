from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..config import get_settings
from ..services import calendar, store
from ..services.conversation import handle_incoming_reply, handle_missed_call
from ..services.phones import normalize_phone

router = APIRouter(prefix="/api", tags=["api"])


class MissedCallIn(BaseModel):
    phone: str
    channel: str = "sms"
    name: str | None = None


class SimulateMessageIn(BaseModel):
    phone: str
    body: str
    channel: str = "sms"


class SettingsIn(BaseModel):
    clinic_name: str | None = None
    city: str | None = None
    timezone: str | None = None
    phone: str | None = None
    address: str | None = None
    hours: dict[str, Any] | None = None
    services: list[dict[str, Any]] | None = None
    greeting_template: str | None = None
    slot_minutes: int | None = Field(default=None, ge=10, le=120)


@router.get("/health")
def health():
    return {"ok": True, "service": "speed-to-lead"}


@router.get("/integrations")
def integrations():
    settings = get_settings()
    demo = not (settings.anthropic_configured or settings.twilio_configured or settings.google_calendar_configured)
    return {
        "demo_mode": demo or not settings.anthropic_configured,
        "anthropic": {
            "configured": settings.anthropic_configured,
            "model": settings.anthropic_model if settings.anthropic_configured else None,
            "label": "Live Claude" if settings.anthropic_configured else "Demo fallback",
        },
        "twilio": {
            "configured": settings.twilio_configured,
            "sms": bool(settings.twilio_from_number),
            "whatsapp": bool(settings.twilio_whatsapp_from),
            "label": "Live Twilio" if settings.twilio_configured else "Simulator only",
        },
        "google_calendar": {
            "configured": settings.google_calendar_configured,
            "label": "Live Google Calendar" if settings.google_calendar_configured else "Local IST slots",
        },
    }


@router.post("/simulate/missed-call")
def simulate_missed_call(body: MissedCallIn):
    phone = normalize_phone(body.phone)
    if not phone:
        raise HTTPException(400, "phone is required")
    return handle_missed_call(phone, channel=body.channel, caller_name=body.name)


@router.post("/simulate/message")
def simulate_message(body: SimulateMessageIn):
    phone = normalize_phone(body.phone)
    if not phone or not body.body.strip():
        raise HTTPException(400, "phone and body are required")
    return handle_incoming_reply(phone, body.body.strip(), channel=body.channel)


@router.get("/leads")
def leads(
    status: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    return {"leads": store.list_leads(status=status, channel=channel, q=q), "kpis": store.kpis()}


@router.get("/leads/{lead_id}")
def lead_detail(lead_id: int):
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found")
    return {"lead": lead, "transcript": store.list_messages(lead_id)}


@router.get("/leads/{lead_id}/transcript")
def lead_transcript(lead_id: int):
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found")
    return {"lead": lead, "messages": store.list_messages(lead_id)}


@router.get("/kpis")
def kpis():
    return store.kpis()


@router.get("/bookings")
def bookings():
    return {"bookings": store.list_bookings()}


@router.get("/slots")
def slots():
    return calendar.check_availability(limit=18)


@router.get("/settings")
def get_settings_route():
    return store.get_business()


@router.put("/settings")
def put_settings(body: SettingsIn):
    payload = {k: v for k, v in body.model_dump().items() if v is not None}
    return store.update_business(payload)
