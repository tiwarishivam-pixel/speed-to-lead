from __future__ import annotations

from typing import Any

from ..database import db, dumps, loads, row_to_dict, rows_to_dicts, utcnow
from .phones import normalize_phone


def get_business() -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM business_settings WHERE id = 1").fetchone()
    data = row_to_dict(row) or {}
    data["hours"] = loads(data.pop("hours_json", None), {})
    data["services"] = loads(data.pop("services_json", None), [])
    return data


def update_business(payload: dict[str, Any]) -> dict[str, Any]:
    current = get_business()
    clinic_name = payload.get("clinic_name", current.get("clinic_name"))
    city = payload.get("city", current.get("city"))
    timezone = payload.get("timezone", current.get("timezone"))
    phone = payload.get("phone", current.get("phone"))
    address = payload.get("address", current.get("address"))
    hours = payload.get("hours", current.get("hours"))
    services = payload.get("services", current.get("services"))
    greeting = payload.get("greeting_template", current.get("greeting_template"))
    slot_minutes = int(payload.get("slot_minutes", current.get("slot_minutes") or 30))
    with db() as conn:
        conn.execute(
            """
            UPDATE business_settings SET
                clinic_name = ?, city = ?, timezone = ?, phone = ?, address = ?,
                hours_json = ?, services_json = ?, greeting_template = ?,
                slot_minutes = ?, updated_at = ?
            WHERE id = 1
            """,
            (
                clinic_name,
                city,
                timezone,
                phone,
                address,
                dumps(hours),
                dumps(services),
                greeting,
                slot_minutes,
                utcnow(),
            ),
        )
    return get_business()


def get_lead_by_phone(phone: str) -> dict[str, Any] | None:
    phone = normalize_phone(phone)
    with db() as conn:
        row = conn.execute("SELECT * FROM leads WHERE phone = ?", (phone,)).fetchone()
    return _lead(row_to_dict(row))


def get_lead(lead_id: int) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
    return _lead(row_to_dict(row))


def list_leads(status: str | None = None, channel: str | None = None, q: str | None = None) -> list[dict[str, Any]]:
    clauses = []
    args: list[Any] = []
    if status:
        clauses.append("status = ?")
        args.append(status)
    if channel:
        clauses.append("channel = ?")
        args.append(channel)
    if q:
        clauses.append("(phone LIKE ? OR IFNULL(name, '') LIKE ? OR IFNULL(service_needed, '') LIKE ?)")
        like = f"%{q}%"
        args.extend([like, like, like])
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with db() as conn:
        rows = conn.execute(
            f"SELECT * FROM leads {where} ORDER BY updated_at DESC, id DESC",
            args,
        ).fetchall()
    return [_lead(row_to_dict(row)) or {} for row in rows]


def upsert_lead(phone: str, channel: str, status: str = "Contacted") -> dict[str, Any]:
    phone = normalize_phone(phone)
    existing = get_lead_by_phone(phone)
    now = utcnow()
    if existing:
        with db() as conn:
            conn.execute(
                "UPDATE leads SET channel = ?, updated_at = ? WHERE id = ?",
                (channel or existing["channel"], now, existing["id"]),
            )
        return get_lead(existing["id"]) or existing
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO leads (phone, name, channel, status, created_at, updated_at)
            VALUES (?, NULL, ?, ?, ?, ?)
            """,
            (phone, channel, status, now, now),
        )
        lead_id = cur.lastrowid
    return get_lead(lead_id) or {}


def update_lead(lead_id: int, **fields: Any) -> dict[str, Any]:
    allowed = {
        "name",
        "channel",
        "status",
        "service_needed",
        "booking_time",
        "offered_slots_json",
        "first_response_at",
    }
    sets = []
    args: list[Any] = []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            args.append(value)
    sets.append("updated_at = ?")
    args.append(utcnow())
    args.append(lead_id)
    with db() as conn:
        conn.execute(f"UPDATE leads SET {', '.join(sets)} WHERE id = ?", args)
    return get_lead(lead_id) or {}


def add_message(lead_id: int, role: str, content: str, trace: Any = None) -> dict[str, Any]:
    now = utcnow()
    with db() as conn:
        cur = conn.execute(
            """
            INSERT INTO messages (lead_id, role, content, graph_trace_json, timestamp)
            VALUES (?, ?, ?, ?, ?)
            """,
            (lead_id, role, content, dumps(trace) if trace is not None else None, now),
        )
        message_id = cur.lastrowid
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return _message(row_to_dict(row)) or {}


def list_messages(lead_id: int) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE lead_id = ? ORDER BY id ASC",
            (lead_id,),
        ).fetchall()
    return [_message(row_to_dict(row)) or {} for row in rows]


def list_bookings() -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            """
            SELECT b.*, l.phone, l.name, l.channel, l.status
            FROM bookings b
            JOIN leads l ON l.id = b.lead_id
            ORDER BY b.slot_time ASC
            """
        ).fetchall()
    return rows_to_dicts(rows)


def booked_slot_times() -> set[str]:
    with db() as conn:
        rows = conn.execute("SELECT slot_time FROM bookings").fetchall()
    return {row["slot_time"] for row in rows}


def create_booking(lead_id: int, slot_time: str, service: str | None, notes: str | None) -> dict[str, Any]:
    now = utcnow()
    with db() as conn:
        existing = conn.execute(
            "SELECT id FROM bookings WHERE slot_time = ?",
            (slot_time,),
        ).fetchone()
        if existing:
            raise ValueError("That slot is already booked.")
        cur = conn.execute(
            """
            INSERT INTO bookings (lead_id, slot_time, service, notes, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (lead_id, slot_time, service, notes, now),
        )
        booking_id = cur.lastrowid
        row = conn.execute("SELECT * FROM bookings WHERE id = ?", (booking_id,)).fetchone()
    return row_to_dict(row) or {}


def kpis() -> dict[str, Any]:
    with db() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM leads").fetchone()["n"]
        qualified = conn.execute("SELECT COUNT(*) AS n FROM leads WHERE status = 'Qualified'").fetchone()["n"]
        booked = conn.execute("SELECT COUNT(*) AS n FROM leads WHERE status = 'Booked'").fetchone()["n"]
        rows = conn.execute(
            """
            SELECT created_at, first_response_at FROM leads
            WHERE first_response_at IS NOT NULL
            """
        ).fetchall()
    deltas = []
    from datetime import datetime

    for row in rows:
        try:
            start = datetime.fromisoformat(row["created_at"])
            end = datetime.fromisoformat(row["first_response_at"])
            deltas.append(max(0.0, (end - start).total_seconds()))
        except ValueError:
            continue
    avg = round(sum(deltas) / len(deltas), 1) if deltas else 0.0
    return {
        "total_missed_calls": total,
        "qualified": qualified,
        "booked": booked,
        "avg_response_seconds": avg,
    }


def _lead(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not data:
        return None
    data["offered_slots"] = loads(data.get("offered_slots_json"), [])
    return data


def _message(data: dict[str, Any] | None) -> dict[str, Any] | None:
    if not data:
        return None
    data["graph_trace"] = loads(data.get("graph_trace_json"), None)
    return data
