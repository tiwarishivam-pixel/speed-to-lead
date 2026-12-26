from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from .database import db, dumps, init_schema, utcnow

IST = ZoneInfo("Asia/Kolkata")

DEFAULT_HOURS = {
    "monday": {"open": "09:00", "close": "19:00"},
    "tuesday": {"open": "09:00", "close": "19:00"},
    "wednesday": {"open": "09:00", "close": "19:00"},
    "thursday": {"open": "09:00", "close": "19:00"},
    "friday": {"open": "09:00", "close": "19:00"},
    "saturday": {"open": "09:00", "close": "17:00"},
    "sunday": None,
}

DEFAULT_SERVICES = [
    {"name": "Dental Cleaning", "price_inr": 1500, "duration_min": 30, "aliases": ["cleaning", "scale", "scaling", "polish"]},
    {"name": "Root Canal", "price_inr": 6000, "duration_min": 60, "aliases": ["root canal", "rct", "root-canal"]},
    {"name": "Teeth Whitening", "price_inr": 8000, "duration_min": 45, "aliases": ["whitening", "bleach", "bleaching"]},
    {"name": "Braces Consultation", "price_inr": 500, "duration_min": 30, "aliases": ["braces", "ortho", "orthodontic"]},
    {"name": "Dental Implant Consultation", "price_inr": 1000, "duration_min": 30, "aliases": ["implant", "implants"]},
    {"name": "Tooth Extraction", "price_inr": 2500, "duration_min": 30, "aliases": ["extraction", "remove tooth", "tooth removal"]},
    {"name": "General Checkup", "price_inr": 400, "duration_min": 20, "aliases": ["checkup", "check-up", "consultation", "consult"]},
]

DEFAULT_FAQ = [
    {
        "question": "Do you accept walk-ins?",
        "answer": "Walk-ins are welcome if a chair is free, but booked patients are seen first. Reply with the treatment you need and we will offer IST slots.",
        "keywords": ["walk-in", "walk in", "walkin"],
    },
    {
        "question": "Where is the clinic?",
        "answer": "SmileCare Dental Clinic is at 14 Linking Road, Bandra West, Mumbai 400050.",
        "keywords": ["where", "address", "location", "bandra"],
    },
    {
        "question": "Do you take insurance?",
        "answer": "We share a printed invoice for reimbursement. Please confirm your insurer at the visit.",
        "keywords": ["insurance", "reimburse", "claim"],
    },
]

DEFAULT_GREETING = (
    "Hi {name}, this is {clinic_name} in {city}. Sorry we missed your call from {phone}! "
    "Reply with the treatment you need and we will book you in. "
    "We are open Mon-Sat, 9am-7pm IST (Saturday until 5pm)."
)


def _ist_slot(days_ahead: int, hour: int, minute: int = 0) -> str:
    now = datetime.now(IST)
    target = (now + timedelta(days=days_ahead)).replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target = target + timedelta(days=1)
    while target.weekday() == 6:
        target = target + timedelta(days=1)
    return target.isoformat()


def _sample_trace(status: str, service: str | None, slot: str | None) -> list[dict]:
    tools = [
        {"name": "log_lead", "args": {"status": status, "service_needed": service}, "result": {"status": status}},
    ]
    if slot:
        tools.append({"name": "check_availability", "args": {"limit": 3}, "result": [slot]})
        tools.append({"name": "book_appointment", "args": {"slot_time": slot, "service": service}, "result": {"slot_time": slot}})
    return [
        {"node": "load_context", "detail": "Seeded SmileCare context.", "tools": []},
        {"node": "qualify_lead", "detail": f"Seeded qualification for {service or 'unknown service'}.", "tools": [tools[0]]},
        {"node": "check_availability", "detail": "Seeded slot check.", "tools": tools[1:2]},
        {"node": "book_appointment", "detail": "Seeded booking step.", "tools": tools[2:]},
        {"node": "update_lead", "detail": f"Lead status is now {status}.", "tools": [tools[0]]},
        {"node": "generate_reply", "detail": "Reply generated via demo. Turn used demo.", "tools": []},
    ]


def prepare_db() -> None:
    with db() as conn:
        init_schema(conn)
    seed_if_empty()
    backfill_faq()


def backfill_faq() -> None:
    with db() as conn:
        row = conn.execute("SELECT faq_json FROM business_settings WHERE id = 1").fetchone()
        if row and not row["faq_json"]:
            conn.execute(
                "UPDATE business_settings SET faq_json = ?, updated_at = ? WHERE id = 1",
                (dumps(DEFAULT_FAQ), utcnow()),
            )


def reset_demo_data() -> None:
    with db() as conn:
        init_schema(conn)
        conn.execute("DELETE FROM messages")
        conn.execute("DELETE FROM bookings")
        conn.execute("DELETE FROM leads")
        conn.execute("DELETE FROM business_settings")
    seed_if_empty()


def seed_if_empty() -> None:
    with db() as conn:
        init_schema(conn)
        existing = conn.execute("SELECT id FROM business_settings WHERE id = 1").fetchone()
        if existing:
            return

        now = utcnow()
        conn.execute(
            """
            INSERT INTO business_settings (
                id, clinic_name, city, timezone, phone, address,
                hours_json, services_json, faq_json, greeting_template, slot_minutes, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "SmileCare Dental Clinic",
                "Mumbai",
                "Asia/Kolkata",
                "+912261234500",
                "14 Linking Road, Bandra West, Mumbai 400050",
                dumps(DEFAULT_HOURS),
                dumps(DEFAULT_SERVICES),
                dumps(DEFAULT_FAQ),
                DEFAULT_GREETING,
                30,
                now,
            ),
        )

        samples = [
            {
                "phone": "+919820011001",
                "name": "Priya Sharma",
                "channel": "whatsapp",
                "status": "Booked",
                "service": "Dental Cleaning",
                "slot": _ist_slot(1, 11, 0),
                "created_offset_min": 180,
                "response_offset_sec": 8,
                "messages": [
                    ("assistant", "Hi Priya Sharma, this is SmileCare Dental Clinic in Mumbai. Sorry we missed your call from +919820011001! Reply with the treatment you need and we will book you in."),
                    ("user", "Hi, I need a dental cleaning this week."),
                    ("assistant", "Priya Sharma, Dental Cleaning (Rs 1500) is available. Open IST slots: 1) tomorrow 11:00 AM IST  2) tomorrow 4:00 PM IST. Reply with 1 or 2."),
                    ("user", "1"),
                    ("assistant", "Priya Sharma, you are booked for Dental Cleaning at the chosen IST slot. SmileCare Dental Clinic, 14 Linking Road, Bandra West, Mumbai 400050."),
                ],
            },
            {
                "phone": "+919811122233",
                "name": "Rahul Mehta",
                "channel": "sms",
                "status": "Qualified",
                "service": "Root Canal",
                "slot": None,
                "created_offset_min": 95,
                "response_offset_sec": 11,
                "messages": [
                    ("assistant", "Hi Rahul Mehta, this is SmileCare Dental Clinic in Mumbai. Sorry we missed your call! Reply with the treatment you need."),
                    ("user", "I missed your call. I have severe tooth pain, maybe a root canal."),
                    ("assistant", "Rahul Mehta, Root Canal (Rs 6000) is available. Reply with 1, 2, or 3 to confirm an IST slot."),
                ],
            },
            {
                "phone": "+919833344455",
                "name": "Ananya Iyer",
                "channel": "whatsapp",
                "status": "Contacted",
                "service": None,
                "slot": None,
                "created_offset_min": 40,
                "response_offset_sec": 6,
                "messages": [
                    ("assistant", "Hi Ananya Iyer, this is SmileCare Dental Clinic in Mumbai. Sorry we missed your call from +919833344455! Reply with the treatment you need."),
                ],
            },
            {
                "phone": "+919844455566",
                "name": "Vikram Shah",
                "channel": "sms",
                "status": "Booked",
                "service": "Teeth Whitening",
                "slot": _ist_slot(2, 16, 0),
                "created_offset_min": 260,
                "response_offset_sec": 9,
                "messages": [
                    ("assistant", "Hi Vikram Shah, this is SmileCare Dental Clinic in Mumbai. Sorry we missed your call! Reply with the treatment you need."),
                    ("user", "Whitening appointment please. This is Vikram."),
                    ("assistant", "Vikram Shah, Teeth Whitening (Rs 8000) is available. Reply 1 for the next open afternoon slot."),
                    ("user", "1"),
                    ("assistant", "Vikram Shah, you are booked for Teeth Whitening. See you at SmileCare Dental Clinic."),
                ],
            },
        ]

        base = datetime.now(timezone.utc)
        for sample in samples:
            created = (base - timedelta(minutes=sample["created_offset_min"])).replace(microsecond=0).isoformat()
            first_response = (
                base - timedelta(minutes=sample["created_offset_min"]) + timedelta(seconds=sample["response_offset_sec"])
            ).replace(microsecond=0).isoformat()
            cur = conn.execute(
                """
                INSERT INTO leads (
                    phone, name, channel, status, service_needed, booking_time,
                    first_response_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    sample["phone"],
                    sample["name"],
                    sample["channel"],
                    sample["status"],
                    sample["service"],
                    sample["slot"],
                    first_response,
                    created,
                    now,
                ),
            )
            lead_id = cur.lastrowid
            last_index = len(sample["messages"]) - 1
            for index, (role, content) in enumerate(sample["messages"]):
                ts = (
                    base
                    - timedelta(minutes=sample["created_offset_min"])
                    + timedelta(seconds=sample["response_offset_sec"] + index * 45)
                ).replace(microsecond=0).isoformat()
                trace = None
                if sample["status"] == "Booked" and role == "assistant" and index == last_index:
                    trace = dumps(_sample_trace(sample["status"], sample["service"], sample["slot"]))
                conn.execute(
                    """
                    INSERT INTO messages (lead_id, role, content, graph_trace_json, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (lead_id, role, content, trace, ts),
                )
            if sample["slot"]:
                conn.execute(
                    """
                    INSERT INTO bookings (lead_id, slot_time, service, notes, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (lead_id, sample["slot"], sample["service"], "Seeded demo booking", now),
                )
