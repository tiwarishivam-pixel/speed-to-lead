from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    lead_id: int
    phone: str
    channel: str
    user_message: str
    business: dict[str, Any]
    lead: dict[str, Any]
    history: list[dict[str, Any]]
    extracted: dict[str, Any]
    slots: list[dict[str, Any]]
    booking: dict[str, Any] | None
    reply: str
    trace: list[dict[str, Any]]
    mode: str
    skip_booking: bool
    cancelled: bool
