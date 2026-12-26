from __future__ import annotations

import json
import re
from typing import Any

from ..config import get_settings

HAIKU_FALLBACKS = [
    "claude-3-5-haiku-latest",
    "claude-haiku-4-5",
    "claude-haiku-4-5-20251001",
    "claude-3-5-haiku-20241022",
]


def llm_available() -> bool:
    return get_settings().anthropic_configured


def _chat_model():
    from langchain_anthropic import ChatAnthropic

    settings = get_settings()
    models = [settings.anthropic_model] + [m for m in HAIKU_FALLBACKS if m != settings.anthropic_model]
    last_error: Exception | None = None
    for model_id in models:
        try:
            llm = ChatAnthropic(
                model=model_id,
                api_key=settings.anthropic_api_key,
                temperature=0.2,
                max_tokens=700,
            )
            return llm, model_id
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    raise RuntimeError(f"Could not initialize ChatAnthropic: {last_error}")


def extract_json(text: str) -> dict[str, Any]:
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
        raise


def qualify_with_claude(message: str, lead: dict[str, Any], business: dict[str, Any], history: list[dict[str, Any]]) -> dict[str, Any]:
    llm, model_id = _chat_model()
    services = [s.get("name") for s in business.get("services") or []]
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in history[-8:])
    prompt = f"""You qualify dental clinic leads for {business.get('clinic_name')} in {business.get('city')}.
Return ONLY JSON with keys:
name (string or null), service_needed (one of {services} or null), intent (inquire|qualify|pick_slot|reschedule|cancel|hours|prices|services|faq|other),
slot_choice (string or null), notes (short string).

Current lead: {json.dumps({k: lead.get(k) for k in ['name','status','service_needed','booking_time','channel']})}
History:
{history_text}
Latest patient message: {message}
"""
    result = llm.invoke(prompt)
    content = result.content if isinstance(result.content, str) else str(result.content)
    data = extract_json(content)
    data["model"] = model_id
    return data


def reply_with_claude(
    message: str,
    lead: dict[str, Any],
    business: dict[str, Any],
    history: list[dict[str, Any]],
    slots: list[dict[str, Any]],
    booking: dict[str, Any] | None,
) -> str:
    llm, _model_id = _chat_model()
    history_text = "\n".join(f"{m['role']}: {m['content']}" for m in history[-8:])
    prompt = f"""You are the SMS/WhatsApp receptionist for {business.get('clinic_name')} in {business.get('city')}, timezone IST.
Keep replies under 320 characters, warm, and specific. Mention prices in INR when quoting a service.
Business hours: {json.dumps(business.get('hours'))}
Services: {json.dumps(business.get('services'))}
FAQ: {json.dumps(business.get('faq'))}
Lead: {json.dumps({k: lead.get(k) for k in ['name','status','service_needed','booking_time']})}
Open slots: {json.dumps(slots)}
Booking just made: {json.dumps(booking)}
History:
{history_text}
Patient: {message}

Write only the outbound reply text."""
    result = llm.invoke(prompt)
    content = result.content if isinstance(result.content, str) else str(result.content)
    return content.strip()
