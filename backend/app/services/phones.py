from __future__ import annotations

import re


def normalize_phone(raw: str | None) -> str:
    value = (raw or "").strip()
    if value.lower().startswith("whatsapp:"):
        value = value.split(":", 1)[1].strip()
    value = value.replace(" ", "").replace("-", "")
    if value.startswith("00"):
        value = "+" + value[2:]
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("+"):
        return digits
    if digits.startswith("91") and len(digits) == 12:
        return "+" + digits
    if len(digits) == 10:
        return "+91" + digits
    return digits or value


def detect_channel(raw_from: str | None, fallback: str = "sms") -> str:
    value = (raw_from or "").strip().lower()
    if value.startswith("whatsapp:"):
        return "whatsapp"
    return fallback if fallback in {"sms", "whatsapp"} else "sms"


def is_missed_call(payload: dict) -> bool:
    missed = {"no-answer", "busy", "failed", "canceled", "cancelled"}
    dial = str(payload.get("DialCallStatus") or payload.get("dial_call_status") or "").strip().lower()
    status = str(payload.get("CallStatus") or payload.get("call_status") or "").strip().lower()
    if dial in missed or status in missed:
        return True
    # Simulator and some providers send an explicit flag.
    flag = str(payload.get("Missed") or payload.get("missed") or "").strip().lower()
    return flag in {"1", "true", "yes"}
