from __future__ import annotations

import re
from typing import Any


def render_greeting(template: str, business: dict[str, Any], lead: dict[str, Any] | None = None) -> str:
    lead = lead or {}
    name = (lead.get("name") or "").strip()
    values = {
        "clinic_name": str(business.get("clinic_name") or ""),
        "city": str(business.get("city") or ""),
        "phone": str(lead.get("phone") or business.get("phone") or ""),
        "name": name,
    }
    text = template or ""
    if not name:
        text = text.replace("{name}", "")
        text = re.sub(r"\s+,", ",", text)
        text = re.sub(r"^(Hi|Hello|Hey)\s*,\s*", r"\1, ", text, flags=re.IGNORECASE)
        text = re.sub(r"^(Hi|Hello|Hey)\s+", r"\1 ", text, flags=re.IGNORECASE)
    for key, value in values.items():
        text = text.replace("{" + key + "}", value)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\s+([,.!?])", r"\1", text)
    text = re.sub(r",\s*,", ",", text)
    return text.strip()
