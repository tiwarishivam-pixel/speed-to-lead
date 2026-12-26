from __future__ import annotations

import re

MAX_MESSAGE_LENGTH = 1000
MISSED_STATUSES = {"no-answer", "busy", "failed"}


def normalize_phone(raw: str | None) -> str:
    value = (raw or "").strip()
    if value.lower().startswith("whatsapp:"):
        value = value.split(":", 1)[1].strip()
    value = value.replace(" ", "").replace("-", "")
    if value.startswith("00"):
        value = "+" + value[2:]
    digits = re.sub(r"[^\d+]", "", value)
    if digits.startswith("+"):
        normalized = digits
    elif digits.startswith("91") and len(digits) == 12:
        normalized = "+" + digits
    elif len(digits) == 10:
        normalized = "+91" + digits
    else:
        normalized = digits or value
    return normalized


def is_valid_phone(phone: str | None) -> bool:
    return bool(re.fullmatch(r"\+[1-9]\d{9,14}", phone or ""))


def detect_channel(raw_from: str | None, fallback: str = "sms") -> str:
    value = (raw_from or "").strip().lower()
    if value.startswith("whatsapp:"):
        return "whatsapp"
    return fallback if fallback in {"sms", "whatsapp"} else "sms"


def is_missed_call(payload: dict) -> bool:
    dial = str(payload.get("DialCallStatus") or payload.get("dial_call_status") or "").strip().lower()
    status = str(payload.get("CallStatus") or payload.get("call_status") or "").strip().lower()
    if dial in MISSED_STATUSES or status in MISSED_STATUSES:
        return True
    flag = str(payload.get("Missed") or payload.get("missed") or "").strip().lower()
    return flag in {"1", "true", "yes"}


def clip_message(body: str | None) -> str:
    text = (body or "").strip()
    if len(text) > MAX_MESSAGE_LENGTH:
        return text[:MAX_MESSAGE_LENGTH]
    return text
