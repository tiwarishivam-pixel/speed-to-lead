from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from ..config import get_settings
from . import store

IST = ZoneInfo("Asia/Kolkata")
DAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _parse_hhmm(value: str) -> tuple[int, int]:
    hour, minute = value.split(":")
    return int(hour), int(minute)


def generate_local_slots(days: int = 6, limit: int = 18) -> list[dict[str, Any]]:
    business = store.get_business()
    hours = business.get("hours") or {}
    slot_minutes = int(business.get("slot_minutes") or 30)
    booked = store.booked_slot_times()
    now = datetime.now(IST)
    slots: list[dict[str, Any]] = []
    for day_offset in range(0, days + 1):
        day = (now + timedelta(days=day_offset)).replace(second=0, microsecond=0)
        window = hours.get(DAY_NAMES[day.weekday()])
        if not window:
            continue
        open_h, open_m = _parse_hhmm(window["open"])
        close_h, close_m = _parse_hhmm(window["close"])
        cursor = day.replace(hour=open_h, minute=open_m)
        close_at = day.replace(hour=close_h, minute=close_m)
        while cursor + timedelta(minutes=slot_minutes) <= close_at:
            iso = cursor.isoformat()
            if cursor > now + timedelta(minutes=20) and iso not in booked:
                slots.append(_slot_payload(cursor))
                if len(slots) >= limit:
                    return slots
            cursor += timedelta(minutes=slot_minutes)
    return slots


def _slot_payload(when: datetime) -> dict[str, Any]:
    local = when.astimezone(IST)
    return {
        "slot_time": local.isoformat(),
        "label": local.strftime("%a %d %b, %I:%M %p IST").replace(" 0", " "),
        "date": local.strftime("%Y-%m-%d"),
        "time": local.strftime("%H:%M"),
    }


def google_busy_windows(start: datetime, end: datetime) -> list[tuple[datetime, datetime]]:
    settings = get_settings()
    info = settings.service_account_info()
    if not settings.google_calendar_configured or not info:
        return []
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        return []
    creds = service_account.Credentials.from_service_account_info(
        info,
        scopes=["https://www.googleapis.com/auth/calendar"],
    )
    service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    body = {
        "timeMin": start.astimezone(ZoneInfo("UTC")).isoformat(),
        "timeMax": end.astimezone(ZoneInfo("UTC")).isoformat(),
        "timeZone": "Asia/Kolkata",
        "items": [{"id": settings.google_calendar_id}],
    }
    result = service.freebusy().query(body=body).execute()
    busy = result.get("calendars", {}).get(settings.google_calendar_id, {}).get("busy", [])
    windows = []
    for item in busy:
        windows.append(
            (
                datetime.fromisoformat(item["start"].replace("Z", "+00:00")),
                datetime.fromisoformat(item["end"].replace("Z", "+00:00")),
            )
        )
    return windows


def check_availability(limit: int = 6) -> dict[str, Any]:
    settings = get_settings()
    slots = generate_local_slots(limit=24)
    source = "local_ist"
    if settings.google_calendar_configured:
        try:
            now = datetime.now(IST)
            busy = google_busy_windows(now, now + timedelta(days=7))
            filtered = []
            for slot in slots:
                start = datetime.fromisoformat(slot["slot_time"])
                end = start + timedelta(minutes=int(store.get_business().get("slot_minutes") or 30))
                overlap = any(start < busy_end and end > busy_start for busy_start, busy_end in busy)
                if not overlap:
                    filtered.append(slot)
            slots = filtered
            source = "google_calendar"
        except Exception as exc:  # noqa: BLE001
            source = f"local_ist_fallback:{exc.__class__.__name__}"
    return {"source": source, "slots": slots[:limit]}


def create_calendar_event(slot_time: str, summary: str, description: str) -> dict[str, Any]:
    settings = get_settings()
    info = settings.service_account_info()
    if not settings.google_calendar_configured or not info:
        return {"created": False, "mode": "local"}
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
    except ImportError:
        return {"created": False, "mode": "local"}
    start = datetime.fromisoformat(slot_time)
    minutes = int(store.get_business().get("slot_minutes") or 30)
    end = start + timedelta(minutes=minutes)
    creds = service_account.Credentials.from_service_account_info(
        info,
        scopes=["https://www.googleapis.com/auth/calendar"],
    )
    service = build("calendar", "v3", credentials=creds, cache_discovery=False)
    event = (
        service.events()
        .insert(
            calendarId=settings.google_calendar_id,
            body={
                "summary": summary,
                "description": description,
                "start": {"dateTime": start.isoformat(), "timeZone": "Asia/Kolkata"},
                "end": {"dateTime": end.isoformat(), "timeZone": "Asia/Kolkata"},
            },
        )
        .execute()
    )
    return {"created": True, "mode": "google_calendar", "event_id": event.get("id")}


def match_slot(text: str, offered: list[dict[str, Any]], available: list[dict[str, Any]]) -> dict[str, Any] | None:
    raw = (text or "").strip().lower()
    pool = offered or available
    if not raw or not pool:
        return None
    if raw in {"1", "one", "first", "option 1", "slot 1"} and len(pool) >= 1:
        return pool[0]
    if raw in {"2", "two", "second", "option 2", "slot 2"} and len(pool) >= 2:
        return pool[1]
    if raw in {"3", "three", "third", "option 3", "slot 3"} and len(pool) >= 3:
        return pool[2]
    for slot in pool:
        label = str(slot.get("label") or "").lower()
        time = str(slot.get("time") or "")
        date = str(slot.get("date") or "")
        if time and time in raw:
            return slot
        if date and date in raw:
            return slot
        hour = time.split(":")[0] if time else ""
        if hour and (f"{int(hour)}am" in raw.replace(" ", "") or f"{int(hour)}pm" in raw.replace(" ", "")):
            return slot
        if label and label in raw:
            return slot
        # "11 am" / "4pm"
        if time:
            h, m = time.split(":")
            h12 = int(h) % 12 or 12
            suffix = "am" if int(h) < 12 else "pm"
            compact = raw.replace(" ", "")
            if f"{h12}{suffix}" in compact or f"{h12}:{m}{suffix}" in compact:
                return slot
    if any(word in raw for word in ["yes", "book", "confirm", "ok", "okay", "please book"]) and pool:
        return pool[0]
    return None
