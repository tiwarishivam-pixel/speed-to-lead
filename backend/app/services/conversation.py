from __future__ import annotations

from typing import Any

from ..database import utcnow
from ..graph import run_turn
from . import store, twilio_client
from .phones import normalize_phone


def handle_missed_call(phone: str, channel: str = "sms", caller_name: str | None = None) -> dict[str, Any]:
    phone = normalize_phone(phone)
    channel = channel if channel in {"sms", "whatsapp"} else "sms"
    lead = store.upsert_lead(phone, channel, status="Contacted")
    if caller_name and not lead.get("name"):
        lead = store.update_lead(lead["id"], name=caller_name)
    business = store.get_business()
    greeting = business.get("greeting_template") or (
        f"Hi, this is {business.get('clinic_name')}. Sorry we missed your call. Reply and we will help you book."
    )
    outbound = store.add_message(
        lead["id"],
        "assistant",
        greeting,
        trace=[{"node": "missed_call_greeting", "detail": "Instant text-back after missed call", "tools": [{"name": "log_lead", "args": {"status": "Contacted"}, "result": lead}]}],
    )
    if not lead.get("first_response_at"):
        lead = store.update_lead(lead["id"], first_response_at=utcnow(), status=lead.get("status") or "Contacted")
    delivery = twilio_client.send_message(phone, greeting, channel)
    return {
        "lead": store.get_lead(lead["id"]),
        "message": outbound,
        "delivery": delivery,
        "reply": greeting,
    }


def handle_incoming_reply(phone: str, body: str, channel: str = "sms") -> dict[str, Any]:
    phone = normalize_phone(phone)
    channel = channel if channel in {"sms", "whatsapp"} else "sms"
    lead = store.get_lead_by_phone(phone) or store.upsert_lead(phone, channel)
    inbound = store.add_message(lead["id"], "user", body)
    turn = run_turn(lead["id"], phone, channel, body)
    outbound = store.add_message(lead["id"], "assistant", turn["reply"], trace=turn["trace"])
    if not lead.get("first_response_at"):
        store.update_lead(lead["id"], first_response_at=utcnow())
    # Incoming Twilio webhooks reply with TwiML. REST send is reserved for missed-call text-back
    # so patients do not receive the same message twice.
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
        "delivery": {"sent": False, "mode": "twiml_or_simulator"},
        "transcript": store.list_messages(lead["id"]),
    }
