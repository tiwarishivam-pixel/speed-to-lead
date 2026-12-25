from __future__ import annotations

from typing import Any

import httpx

from ..config import get_settings
from .phones import normalize_phone


def _whatsapp_address(number: str) -> str:
    value = number.strip()
    if value.lower().startswith("whatsapp:"):
        return value
    return f"whatsapp:{normalize_phone(value)}"


def send_message(to_phone: str, body: str, channel: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.twilio_configured:
        return {"sent": False, "mode": "demo", "reason": "Twilio is not configured"}

    to_phone = normalize_phone(to_phone)
    if channel == "whatsapp":
        from_addr = settings.twilio_whatsapp_from or settings.twilio_from_number
        from_addr = _whatsapp_address(from_addr)
        to_addr = _whatsapp_address(to_phone)
    else:
        from_addr = settings.twilio_from_number or settings.twilio_whatsapp_from.replace("whatsapp:", "")
        to_addr = to_phone

    url = f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json"
    try:
        response = httpx.post(
            url,
            data={"From": from_addr, "To": to_addr, "Body": body},
            auth=(settings.twilio_account_sid, settings.twilio_auth_token),
            timeout=20.0,
        )
        payload = {}
        try:
            payload = response.json()
        except Exception:  # noqa: BLE001
            payload = {"raw": response.text}
        return {
            "sent": response.is_success,
            "mode": "twilio",
            "status_code": response.status_code,
            "sid": payload.get("sid"),
            "error": None if response.is_success else payload,
        }
    except Exception as exc:  # noqa: BLE001
        return {"sent": False, "mode": "twilio", "error": str(exc)}
