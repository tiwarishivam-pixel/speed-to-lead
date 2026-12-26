from __future__ import annotations

import re
from typing import Any

from ..database import dumps
from ..services import calendar, llm, store
from .state import AgentState

CANCEL_WORDS = ("cancel", "cancellation", "call off", "don't want the appointment", "do not want the appointment")
RESCHEDULE_WORDS = ("reschedule", "change the time", "change my appointment", "another slot", "different time", "move my appointment")
HOURS_WORDS = ("hours", "open", "timing", "when are you", "what time")
PRICE_WORDS = ("price", "cost", "how much", "fee", "charges", "rate")
SERVICE_LIST_WORDS = ("services", "treatments", "what do you offer", "what can you do")


def _trace(state: AgentState, node: str, detail: str, tools: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    trace = list(state.get("trace") or [])
    trace.append({"node": node, "detail": detail, "tools": tools or []})
    return trace


def _service_from_text(text: str, services: list[dict[str, Any]]) -> str | None:
    lowered = (text or "").lower()
    ranked: list[tuple[int, str]] = []
    for service in services:
        names = [service.get("name", "")] + list(service.get("aliases") or [])
        for alias in names:
            if alias and alias.lower() in lowered:
                ranked.append((len(alias), service.get("name")))
    if not ranked:
        return None
    ranked.sort(reverse=True)
    return ranked[0][1]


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


def _contains_any(text: str, words: tuple[str, ...]) -> bool:
    lowered = (text or "").lower()
    return any(word in lowered for word in words)


def _faq_answer(text: str, faq: list[dict[str, Any]]) -> str | None:
    lowered = (text or "").lower()
    for item in faq or []:
        question = str(item.get("question") or "").lower()
        keywords = [question] + [str(k).lower() for k in (item.get("keywords") or [])]
        if any(key and key in lowered for key in keywords if len(key) > 3):
            return str(item.get("answer") or "")
    return None


def load_context(state: AgentState) -> dict[str, Any]:
    business = store.get_business()
    lead = store.get_lead(state["lead_id"]) or {}
    history = store.list_messages(state["lead_id"])
    mode = "live" if llm.llm_available() else "demo"
    detail = f"Loaded {business.get('clinic_name')} context for {lead.get('phone')} ({len(history)} messages). Mode: {mode}."
    return {
        "business": business,
        "lead": lead,
        "history": history,
        "mode": mode,
        "trace": _trace(state, "load_context", detail),
        "slots": list(lead.get("offered_slots") or []),
        "booking": None,
        "extracted": {},
        "reply": "",
        "cancelled": False,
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
        "faq_answer": None,
    }
    tools: list[dict[str, Any]] = []

    if llm.llm_available():
        try:
            claude = llm.qualify_with_claude(message, lead, business, history)
            extracted.update(
                {
                    k: claude.get(k)
                    for k in ["name", "service_needed", "intent", "slot_choice", "notes"]
                    if claude.get(k)
                }
            )
            extracted["source"] = "anthropic"
            extracted["model"] = claude.get("model")
        except Exception as exc:  # noqa: BLE001
            extracted["llm_error"] = str(exc)
            extracted["source"] = "rules_fallback"

    service = _service_from_text(message, business.get("services") or [])
    if service:
        extracted["service_needed"] = service
    if not extracted.get("name"):
        extracted["name"] = _name_from_text(message) or lead.get("name")

    offered = list(lead.get("offered_slots") or [])
    matched = calendar.match_slot(message, offered)
    faq_answer = _faq_answer(message, business.get("faq") or [])

    if _contains_any(message, CANCEL_WORDS):
        extracted["intent"] = "cancel"
    elif matched:
        extracted["intent"] = "reschedule" if lead.get("status") == "Booked" else "pick_slot"
        extracted["slot_choice"] = matched.get("slot_time")
        extracted["matched_slot"] = matched
    elif _contains_any(message, RESCHEDULE_WORDS) and lead.get("status") == "Booked":
        extracted["intent"] = "reschedule"
    elif faq_answer:
        extracted["intent"] = "faq"
        extracted["faq_answer"] = faq_answer
    elif _contains_any(message, HOURS_WORDS) and not extracted.get("service_needed"):
        extracted["intent"] = "hours"
    elif _contains_any(message, PRICE_WORDS):
        extracted["intent"] = "prices"
    elif _contains_any(message, SERVICE_LIST_WORDS) and not service:
        extracted["intent"] = "services"
    elif extracted.get("service_needed"):
        extracted["intent"] = "qualify"
    elif lead.get("status") == "Booked":
        extracted["intent"] = "already_booked"
    else:
        extracted["intent"] = extracted.get("intent") or "inquire"

    tools.append(
        {
            "name": "log_lead",
            "args": {
                "phone": lead.get("phone"),
                "status": lead.get("status"),
                "service_needed": extracted.get("service_needed"),
                "intent": extracted.get("intent"),
            },
            "result": "qualification fields extracted",
        }
    )
    detail = (
        f"Intent {extracted.get('intent')}; service={extracted.get('service_needed') or 'unknown'}; "
        f"name={extracted.get('name') or 'unknown'}; source={extracted.get('source')}."
    )
    if extracted.get("llm_error"):
        detail += " Claude qualification failed; used deterministic rules."
    return {
        "extracted": extracted,
        "trace": _trace(state, "qualify_lead", detail, tools),
    }


def check_availability(state: AgentState) -> dict[str, Any]:
    extracted = state.get("extracted") or {}
    lead = state.get("lead") or {}
    intent = extracted.get("intent")
    offered = list(lead.get("offered_slots") or [])

    if intent in {"cancel", "faq", "hours", "prices", "services", "already_booked"}:
        return {
            "slots": offered if intent == "already_booked" else [],
            "trace": _trace(state, "check_availability", f"Skipped for intent {intent}."),
        }

    picking_offered = bool(offered) and (
        intent == "pick_slot" or (intent == "reschedule" and extracted.get("matched_slot"))
    )
    if picking_offered:
        tools = [
            {
                "name": "check_availability",
                "args": {"reuse_offered": True, "count": len(offered)},
                "result": [slot.get("label") for slot in offered],
            }
        ]
        return {
            "slots": offered,
            "trace": _trace(state, "check_availability", "Reused the exact slots offered on the previous turn.", tools),
        }

    should_check = bool(
        extracted.get("service_needed")
        or lead.get("service_needed")
        or intent in {"qualify", "pick_slot", "reschedule"}
    )
    if lead.get("status") == "Booked" and intent not in {"reschedule", "pick_slot"}:
        should_check = False
    if not should_check:
        return {
            "slots": [],
            "trace": _trace(state, "check_availability", "Skipped; lead is not ready for slots."),
        }

    result = calendar.check_availability(limit=6, except_lead_id=lead.get("id"))
    slots = result["slots"][:3]
    tools = [
        {
            "name": "check_availability",
            "args": {"limit": 3, "source": result["source"]},
            "result": [slot.get("label") for slot in slots],
        }
    ]
    detail = f"Found {len(slots)} open IST slots via {result['source']}."
    return {"slots": slots, "trace": _trace(state, "check_availability", detail, tools)}


def book_appointment(state: AgentState) -> dict[str, Any]:
    extracted = state.get("extracted") or {}
    lead = dict(state.get("lead") or {})
    intent = extracted.get("intent")

    if intent == "cancel":
        removed = store.delete_bookings_for_lead(lead["id"])
        tools = [
            {
                "name": "book_appointment",
                "args": {"action": "cancel", "lead_id": lead["id"]},
                "result": {"removed": removed},
            }
        ]
        return {
            "booking": None,
            "cancelled": True,
            "trace": _trace(state, "book_appointment", "Cancelled the existing booking.", tools),
        }

    offered = list(lead.get("offered_slots") or state.get("slots") or [])
    matched = extracted.get("matched_slot") or calendar.match_slot(state.get("user_message") or "", offered)
    if not matched and extracted.get("slot_choice"):
        for slot in offered:
            if slot.get("slot_time") == extracted.get("slot_choice"):
                matched = slot
                break
    if not matched:
        return {
            "booking": None,
            "cancelled": False,
            "trace": _trace(state, "book_appointment", "No clear slot choice yet."),
        }

    if lead.get("status") == "Booked" and lead.get("booking_time") == matched.get("slot_time"):
        return {
            "booking": {"slot_time": lead.get("booking_time"), "already": True, "service": lead.get("service_needed")},
            "trace": _trace(state, "book_appointment", "Lead already holds this slot."),
        }

    service = extracted.get("service_needed") or lead.get("service_needed") or "General Checkup"
    previous = lead.get("booking_time")
    try:
        booking = store.create_booking(
            lead_id=lead["id"],
            slot_time=matched["slot_time"],
            service=service,
            notes=f"{'Rescheduled' if previous else 'Booked'} via {lead.get('channel')} agent",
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
    booking["previous_slot"] = previous
    booking["rescheduled"] = bool(previous and previous != matched.get("slot_time"))
    tools = [
        {
            "name": "book_appointment",
            "args": {"slot_time": matched.get("slot_time"), "service": service, "previous_slot": previous},
            "result": booking,
        }
    ]
    action = "Rescheduled" if booking["rescheduled"] else "Booked"
    detail = f"{action} {service} at {matched.get('label') or matched.get('slot_time')}."
    return {"booking": booking, "cancelled": False, "trace": _trace(state, "book_appointment", detail, tools)}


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
    if state.get("cancelled"):
        fields["booking_time"] = None
        fields["offered_slots_json"] = dumps([])
        status = "Qualified" if (extracted.get("service_needed") or lead.get("service_needed")) else "Contacted"
    elif booking and booking.get("slot_time") and not booking.get("already"):
        status = "Booked"
        fields["booking_time"] = booking["slot_time"]
        fields["service_needed"] = booking.get("service") or fields.get("service_needed") or lead.get("service_needed")
        fields["offered_slots_json"] = dumps([])
    elif booking and booking.get("already"):
        status = "Booked"
    elif extracted.get("service_needed") or lead.get("service_needed"):
        if status != "Booked":
            status = "Qualified"
    fields["status"] = status
    updated = store.update_lead(lead["id"], **fields)
    tools = [
        {
            "name": "log_lead",
            "args": {"lead_id": lead["id"], "status": status},
            "result": {
                "status": updated.get("status"),
                "service_needed": updated.get("service_needed"),
                "booking_time": updated.get("booking_time"),
            },
        }
    ]
    detail = f"Lead status is now {updated.get('status')}."
    return {"lead": updated, "trace": _trace(state, "update_lead", detail, tools)}


def _price_for(service_name: str | None, business: dict[str, Any]) -> str:
    for service in business.get("services") or []:
        if service.get("name") == service_name:
            return f"Rs {service.get('price_inr')}"
    return ""


def _hours_text(business: dict[str, Any]) -> str:
    hours = business.get("hours") or {}
    parts = []
    labels = [
        ("monday", "Mon"),
        ("tuesday", "Tue"),
        ("wednesday", "Wed"),
        ("thursday", "Thu"),
        ("friday", "Fri"),
        ("saturday", "Sat"),
        ("sunday", "Sun"),
    ]
    for key, label in labels:
        window = hours.get(key)
        if not window:
            parts.append(f"{label} closed")
        else:
            parts.append(f"{label} {window.get('open')}-{window.get('close')}")
    return "; ".join(parts)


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
    intent = extracted.get("intent")

    if state.get("cancelled"):
        return f"{hello}your appointment at {clinic} is cancelled. Reply if you want to book a new time."
    if booking and booking.get("slot_time") and booking.get("rescheduled"):
        label = booking.get("label") or booking.get("slot_time")
        return f"{hello}your {booking.get('service') or service} is moved to {label}. See you at {clinic}."
    if booking and booking.get("slot_time") and not booking.get("already"):
        label = booking.get("label") or booking.get("slot_time")
        return (
            f"{hello}you are booked for {booking.get('service') or service} at {label}. "
            f"{clinic}, {business.get('address')}. Reply RESCHEDULE or CANCEL if needed."
        )
    if intent == "faq" and extracted.get("faq_answer"):
        return f"{hello}{extracted['faq_answer']}"
    if intent == "hours":
        return f"{hello}{clinic} hours (IST): {_hours_text(business)}."
    if intent == "prices":
        if service and price:
            return f"{hello}{service} is {price}. Reply with the treatment if you want open slots."
        lines = [f"{item['name']} Rs {item.get('price_inr')}" for item in (business.get("services") or [])]
        return f"{hello}current prices: " + "; ".join(lines) + "."
    if intent == "services":
        lines = [f"{item['name']} ({item.get('duration_min')} min)" for item in (business.get("services") or [])]
        return f"{hello}we offer: " + ", ".join(lines) + ". Which treatment do you need?"
    if lead.get("status") == "Booked" and lead.get("booking_time") and intent in {"already_booked", "reschedule"} and not slots:
        return (
            f"{hello}you already have {lead.get('service_needed') or 'an appointment'} at {lead.get('booking_time')}. "
            "Reply RESCHEDULE to see new times, or CANCEL to release the slot."
        )
    if intent == "reschedule" and slots:
        lines = [f"{idx}) {slot['label']}" for idx, slot in enumerate(slots[:3], start=1)]
        return f"{hello}open times to move your visit: " + "  ".join(lines) + ". Reply with 1, 2, or 3."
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
        f"We offer {services}. You can also ask about hours or prices."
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
            reply = _demo_reply(state)
    mode_label = "Claude" if source == "anthropic" else "demo"
    detail = f"Reply generated via {source}. Turn used {mode_label}."
    return {"reply": reply, "trace": _trace(state, "generate_reply", detail), "mode": "live" if source == "anthropic" else "demo"}
