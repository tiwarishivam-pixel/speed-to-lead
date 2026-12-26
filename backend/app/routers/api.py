from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ..config import get_settings
from ..seed import reset_demo_data
from ..services import calendar, store
from ..services.conversation import handle_incoming_reply, handle_missed_call
from ..services.phones import clip_message, is_valid_phone, normalize_phone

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
    faq: list[dict[str, Any]] | None = None
    greeting_template: str | None = None
    slot_minutes: int | None = Field(default=None, ge=10, le=120)


class ResetIn(BaseModel):
    confirm: bool = False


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
    if not is_valid_phone(phone):
        raise HTTPException(400, "A valid phone number is required")
    return handle_missed_call(phone, channel=body.channel, caller_name=body.name)


@router.post("/simulate/message")
def simulate_message(body: SimulateMessageIn):
    phone = normalize_phone(body.phone)
    text = clip_message(body.body)
    if not is_valid_phone(phone) or not text:
        raise HTTPException(400, "phone and body are required")
    return handle_incoming_reply(phone, text, channel=body.channel)


@router.get("/leads")
def leads(
    status: str | None = Query(default=None),
    channel: str | None = Query(default=None),
    q: str | None = Query(default=None),
):
    return {"leads": store.list_leads(status=status, channel=channel, q=q), "kpis": store.kpis()}


@router.get("/leads/lookup")
def lead_lookup(phone: str = Query(...)):
    lead = store.get_lead_by_phone(phone)
    if not lead:
        return {"lead": None, "transcript": []}
    return {
        "lead": lead,
        "transcript": store.list_messages(lead["id"]),
        "latest_trace": store.latest_trace(lead["id"]),
    }


@router.get("/leads/{lead_id}")
def lead_detail(lead_id: int):
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found")
    transcript = store.list_messages(lead_id)
    return {"lead": lead, "transcript": transcript, "latest_trace": store.latest_trace(lead_id)}


@router.get("/leads/{lead_id}/transcript")
def lead_transcript(lead_id: int):
    lead = store.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found")
    return {"lead": lead, "messages": store.list_messages(lead_id), "latest_trace": store.latest_trace(lead_id)}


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
    if "slot_minutes" in payload and not (10 <= int(payload["slot_minutes"]) <= 120):
        raise HTTPException(400, "slot_minutes must be between 10 and 120")
    try:
        return store.update_business(payload)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"Could not save settings: {exc}") from exc


@router.post("/demo/reset")
def reset_demo(body: ResetIn):
    if not body.confirm:
        raise HTTPException(400, "Reset requires confirm=true")
    reset_demo_data()
    return {"ok": True, "settings": store.get_business(), "leads": store.list_leads(), "bookings": store.list_bookings()}
