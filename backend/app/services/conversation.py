from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from ..database import utcnow
from ..graph import run_turn
from . import store, twilio_client
from .greeting import render_greeting
from .phones import clip_message, is_valid_phone, normalize_phone


def _require_phone(phone: str) -> str:
    normalized = normalize_phone(phone)
    if not is_valid_phone(normalized):
        raise HTTPException(status_code=400, detail="A valid phone number is required.")
    return normalized


def handle_missed_call(phone: str, channel: str = "sms", caller_name: str | None = None) -> dict[str, Any]:
    phone = _require_phone(phone)
    channel = channel if channel in {"sms", "whatsapp"} else "sms"
    lead = store.upsert_lead(phone, channel, status="Contacted")
    if caller_name and not lead.get("name"):
        lead = store.update_lead(lead["id"], name=caller_name.strip())
    business = store.get_business()
    template = business.get("greeting_template") or (
        "Hi {name}, this is {clinic_name} in {city}. Sorry we missed your call. Reply and we will help you book."
    )
    greeting = render_greeting(template, business, store.get_lead(lead["id"]))
    outbound = store.add_message(
        lead["id"],
        "assistant",
        greeting,
        trace=[
            {
                "node": "missed_call_greeting",
                "detail": "Instant text-back after missed call",
                "tools": [{"name": "log_lead", "args": {"status": lead.get("status") or "Contacted"}, "result": {"phone": phone}}],
            }
        ],
    )
    current = store.get_lead(lead["id"]) or lead
    if not current.get("first_response_at"):
        current = store.update_lead(current["id"], first_response_at=utcnow(), status=current.get("status") or "Contacted")
    delivery = twilio_client.send_message(phone, greeting, channel)
    return {
        "lead": store.get_lead(lead["id"]),
        "message": outbound,
        "delivery": delivery,
        "reply": greeting,
        "transcript": store.list_messages(lead["id"]),
    }


def handle_incoming_reply(phone: str, body: str, channel: str = "sms") -> dict[str, Any]:
    phone = _require_phone(phone)
    body = clip_message(body)
    if not body:
        raise HTTPException(status_code=400, detail="Body is required.")
    channel = channel if channel in {"sms", "whatsapp"} else "sms"
    lead = store.get_lead_by_phone(phone) or store.upsert_lead(phone, channel)
    inbound = store.add_message(lead["id"], "user", body)
    turn = run_turn(lead["id"], phone, channel, body)
    outbound = store.add_message(lead["id"], "assistant", turn["reply"], trace=turn["trace"])
    if not lead.get("first_response_at"):
        store.update_lead(lead["id"], first_response_at=utcnow())
    return {
        "lead": store.get_lead(lead["id"]),
        "inbound": inbound,
        "message": outbound,
        "reply": turn["reply"],
        "trace": turn["trace"],
        "slots": turn["slots"],
        "booking": turn["booking"],
        "extracted": turn["extracted"],
        "mode": turn["mode"],
        "cancelled": turn.get("cancelled"),
        "delivery": {"sent": False, "mode": "simulator_stored", "detail": "Reply stored for the simulator"},
        "transcript": store.list_messages(lead["id"]),
    }
