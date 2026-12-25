from __future__ import annotations

import re
from typing import Any

from ..database import dumps
from ..services import calendar, llm, store
from .state import AgentState


def _trace(state: AgentState, node: str, detail: str, tools: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    trace = list(state.get("trace") or [])
    trace.append({"node": node, "detail": detail, "tools": tools or []})
    return trace


def _service_from_text(text: str, services: list[dict[str, Any]]) -> str | None:
    lowered = (text or "").lower()
    for service in services:
        names = [service.get("name", "")] + list(service.get("aliases") or [])
        for alias in names:
            if alias and alias.lower() in lowered:
                return service.get("name")
    return None


def _name_from_text(text: str) -> str | None:
    patterns = [
        r"(?:i am|i'm|this is|my name is|name is)\s+([A-Za-z][A-Za-z .'-]{1,40})",
        r"^([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+here\b",
    ]
    for pattern in patterns:
        match = re.search(pattern, text or "", re.IGNORECASE)
        if match:
            name = match.group(1).strip(" .,!")
            if name.lower() not in {"there", "interested", "looking"}:
                return name.title()
    return None


def load_context(state: AgentState) -> dict[str, Any]:
    business = store.get_business()
    lead = store.get_lead(state["lead_id"]) or {}
    history = store.list_messages(state["lead_id"])
    mode = "live" if llm.llm_available() else "demo"
    detail = f"Loaded {business.get('clinic_name')} context for {lead.get('phone')} ({len(history)} messages)."
    return {
        "business": business,
        "lead": lead,
        "history": history,
        "mode": mode,
        "trace": _trace(state, "load_context", detail),
        "slots": [],
        "booking": None,
        "extracted": {},
        "reply": "",
    }


def qualify_lead(state: AgentState) -> dict[str, Any]:
    message = state.get("user_message") or ""
    lead = dict(state.get("lead") or {})
    business = state.get("business") or {}
    history = state.get("history") or []
    extracted: dict[str, Any] = {
        "name": lead.get("name"),
        "service_needed": lead.get("service_needed"),
        "intent": "other",
        "slot_choice": None,
        "source": "rules",
    }
    tools: list[dict[str, Any]] = []

    if llm.llm_available():
        try:
            claude = llm.qualify_with_claude(message, lead, business, history)
            extracted.update({k: claude.get(k) for k in ["name", "service_needed", "intent", "slot_choice", "notes"] if claude.get(k)})
            extracted["source"] = "anthropic"
            extracted["model"] = claude.get("model")
        except Exception as exc:  # noqa: BLE001
            extracted["llm_error"] = str(exc)

    if extracted.get("source") != "anthropic" or not extracted.get("service_needed"):
        service = _service_from_text(message, business.get("services") or [])
        if service:
            extracted["service_needed"] = service
    if not extracted.get("name"):
        extracted["name"] = _name_from_text(message) or lead.get("name")

    offered = lead.get("offered_slots") or []
    available_guess = offered or calendar.check_availability(limit=6)["slots"]
    matched = calendar.match_slot(message, offered, available_guess)
    if matched:
        extracted["intent"] = "pick_slot"
        extracted["slot_choice"] = matched.get("slot_time")
        extracted["matched_slot"] = matched
    elif extracted.get("service_needed"):
        extracted["intent"] = "qualify"
    elif lead.get("status") == "Booked":
        extracted["intent"] = "confirm"
    else:
        extracted["intent"] = extracted.get("intent") or "inquire"

    tools.append(
        {
            "name": "log_lead",
            "args": {
                "phone": lead.get("phone"),
                "status": lead.get("status"),
                "service_needed": extracted.get("service_needed"),
            },
            "result": "qualification fields extracted",
        }
    )
    detail = (
        f"Intent {extracted.get('intent')}; service={extracted.get('service_needed') or 'unknown'}; "
        f"name={extracted.get('name') or 'unknown'}; source={extracted.get('source')}."
    )
    return {
        "extracted": extracted,
        "trace": _trace(state, "qualify_lead", detail, tools),
    }


def check_availability(state: AgentState) -> dict[str, Any]:
    extracted = state.get("extracted") or {}
    lead = state.get("lead") or {}
    should_check = bool(
        extracted.get("service_needed")
        or lead.get("service_needed")
        or extracted.get("intent") in {"qualify", "pick_slot"}
    )
    if lead.get("status") == "Booked" and extracted.get("intent") != "pick_slot":
        should_check = False
    if not should_check:
        return {
            "slots": [],
            "trace": _trace(state, "check_availability", "Skipped; lead is not ready for slots."),
        }
    result = calendar.check_availability(limit=6)
    slots = result["slots"]
    tools = [
        {
            "name": "check_availability",
            "args": {"limit": 6, "source": result["source"]},
            "result": [slot.get("label") for slot in slots],
        }
    ]
    detail = f"Found {len(slots)} open IST slots via {result['source']}."
    return {"slots": slots, "trace": _trace(state, "check_availability", detail, tools)}


def book_appointment(state: AgentState) -> dict[str, Any]:
    extracted = state.get("extracted") or {}
    lead = dict(state.get("lead") or {})
    slots = state.get("slots") or []
    offered = lead.get("offered_slots") or slots
    matched = extracted.get("matched_slot") or calendar.match_slot(
        state.get("user_message") or "",
        offered,
        slots,
    )
    if not matched and extracted.get("slot_choice"):
        for slot in offered + slots:
            if slot.get("slot_time") == extracted.get("slot_choice"):
                matched = slot
                break
    if not matched:
        return {
            "booking": None,
            "trace": _trace(state, "book_appointment", "No slot chosen yet."),
        }
    if lead.get("status") == "Booked" and lead.get("booking_time") == matched.get("slot_time"):
        return {
            "booking": {"slot_time": lead.get("booking_time"), "already": True},
            "trace": _trace(state, "book_appointment", "Lead already holds this slot."),
        }

    service = extracted.get("service_needed") or lead.get("service_needed") or "General Checkup"
    try:
        booking = store.create_booking(
            lead_id=lead["id"],
            slot_time=matched["slot_time"],
            service=service,
            notes=f"Booked via {lead.get('channel')} agent",
        )
    except ValueError as exc:
        return {
            "booking": None,
            "trace": _trace(
                state,
                "book_appointment",
                str(exc),
                [{"name": "book_appointment", "args": {"slot_time": matched.get("slot_time")}, "result": str(exc)}],
            ),
        }

    calendar_result = {"created": False, "mode": "local"}
    try:
        calendar_result = calendar.create_calendar_event(
            matched["slot_time"],
            summary=f"{service} · {lead.get('name') or lead.get('phone')}",
            description=f"SmileCare booking for {lead.get('phone')}",
        )
    except Exception as exc:  # noqa: BLE001
        calendar_result = {"created": False, "mode": "local", "error": str(exc)}

    booking["calendar"] = calendar_result
    booking["label"] = matched.get("label")
    tools = [
        {
            "name": "book_appointment",
            "args": {"slot_time": matched.get("slot_time"), "service": service},
            "result": booking,
        }
    ]
    detail = f"Booked {service} at {matched.get('label') or matched.get('slot_time')}."
    return {"booking": booking, "trace": _trace(state, "book_appointment", detail, tools)}


def update_lead(state: AgentState) -> dict[str, Any]:
    lead = dict(state.get("lead") or {})
    extracted = state.get("extracted") or {}
    booking = state.get("booking")
    slots = state.get("slots") or []
    fields: dict[str, Any] = {}
    if extracted.get("name"):
        fields["name"] = extracted["name"]
    if extracted.get("service_needed"):
        fields["service_needed"] = extracted["service_needed"]
    if slots:
        fields["offered_slots_json"] = dumps(slots)
    status = lead.get("status") or "Contacted"
    if booking and booking.get("slot_time"):
        status = "Booked"
        fields["booking_time"] = booking["slot_time"]
        fields["service_needed"] = booking.get("service") or fields.get("service_needed") or lead.get("service_needed")
    elif extracted.get("service_needed") or lead.get("service_needed"):
        if status != "Booked":
            status = "Qualified"
    fields["status"] = status
    updated = store.update_lead(lead["id"], **fields)
    tools = [
        {
            "name": "log_lead",
            "args": {"lead_id": lead["id"], "status": status},
            "result": {"status": updated.get("status"), "service_needed": updated.get("service_needed")},
        }
    ]
    detail = f"Lead status is now {updated.get('status')}."
    return {"lead": updated, "trace": _trace(state, "update_lead", detail, tools)}


def _price_for(service_name: str | None, business: dict[str, Any]) -> str:
    for service in business.get("services") or []:
        if service.get("name") == service_name:
            return f"Rs {service.get('price_inr')}"
    return ""


def _demo_reply(state: AgentState) -> str:
    business = state.get("business") or {}
    lead = state.get("lead") or {}
    extracted = state.get("extracted") or {}
    slots = state.get("slots") or []
    booking = state.get("booking")
    clinic = business.get("clinic_name") or "SmileCare Dental Clinic"
    name = lead.get("name") or extracted.get("name")
    hello = f"{name}, " if name else ""
    service = lead.get("service_needed") or extracted.get("service_needed")
    price = _price_for(service, business)

    if booking and booking.get("slot_time"):
        label = booking.get("label") or booking.get("slot_time")
        return (
            f"{hello}you are booked for {booking.get('service') or service} at {label}. "
            f"{clinic}, {business.get('address')}. Reply if you need to reschedule."
        )
    if lead.get("status") == "Booked" and lead.get("booking_time"):
        return (
            f"{hello}you already have {lead.get('service_needed') or 'an appointment'} at {lead.get('booking_time')}. "
            "Reply with a new time if you want to change it."
        )
    if service and slots:
        lines = [f"{idx}) {slot['label']}" for idx, slot in enumerate(slots[:3], start=1)]
        price_bit = f" ({price})" if price else ""
        return (
            f"{hello}{service}{price_bit} is available. Open IST slots: "
            + "  ".join(lines)
            + ". Reply with 1, 2, or 3 to confirm."
        )
    if service:
        return f"{hello}we can help with {service}. I am checking the diary and will send open slots shortly."
    services = ", ".join(s["name"] for s in (business.get("services") or [])[:5])
    return (
        f"{hello}thanks for writing {clinic}. Which treatment do you need? "
        f"We offer {services}. Share your name too if you can."
    )


def generate_reply(state: AgentState) -> dict[str, Any]:
    reply = _demo_reply(state)
    source = "demo"
    if llm.llm_available():
        try:
            reply = llm.reply_with_claude(
                state.get("user_message") or "",
                state.get("lead") or {},
                state.get("business") or {},
                state.get("history") or [],
                state.get("slots") or [],
                state.get("booking"),
            )
            source = "anthropic"
        except Exception as exc:  # noqa: BLE001
            source = f"demo_fallback:{exc.__class__.__name__}"
    detail = f"Reply generated via {source}."
    return {"reply": reply, "trace": _trace(state, "generate_reply", detail)}
