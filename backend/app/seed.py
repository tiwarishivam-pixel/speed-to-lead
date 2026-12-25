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

DEFAULT_GREETING = (
    "Hi, this is SmileCare Dental Clinic in Mumbai. Sorry we missed your call! "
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
                hours_json, services_json, greeting_template, slot_minutes, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "SmileCare Dental Clinic",
                "Mumbai",
                "Asia/Kolkata",
                "+912261234500",
                "14 Linking Road, Bandra West, Mumbai 400050",
                dumps(DEFAULT_HOURS),
                dumps(DEFAULT_SERVICES),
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
                    ("assistant", DEFAULT_GREETING),
                    ("user", "Hi, I need a dental cleaning this week."),
                    ("assistant", "Priya, we can do a Dental Cleaning (Rs 1,500). Open slots: 1) tomorrow 11:00 AM IST  2) tomorrow 4:00 PM IST. Reply with 1 or 2."),
                    ("user", "1 please"),
                    ("assistant", "Booked: Dental Cleaning for Priya Sharma at the chosen IST slot. See you at SmileCare, Bandra West."),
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
                    ("assistant", DEFAULT_GREETING),
                    ("user", "I missed your call. I have severe tooth pain, maybe a root canal."),
                    ("assistant", "Rahul, a Root Canal is Rs 6,000. I can hold a slot today evening or tomorrow morning. Reply with a time that works."),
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
                    ("assistant", DEFAULT_GREETING),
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
                    ("assistant", DEFAULT_GREETING),
                    ("user", "Whitening appointment please. This is Vikram."),
                    ("assistant", "Vikram, Teeth Whitening is Rs 8,000. Reply 1 for the next open afternoon slot."),
                    ("user", "1"),
                    ("assistant", "Confirmed Teeth Whitening for Vikram Shah. We will see you at SmileCare Dental Clinic."),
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
            for index, (role, content) in enumerate(sample["messages"]):
                ts = (
                    base
                    - timedelta(minutes=sample["created_offset_min"])
                    + timedelta(seconds=sample["response_offset_sec"] + index * 45)
                ).replace(microsecond=0).isoformat()
                conn.execute(
                    """
                    INSERT INTO messages (lead_id, role, content, graph_trace_json, timestamp)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (lead_id, role, content, None, ts),
                )
            if sample["slot"]:
                conn.execute(
                    """
                    INSERT INTO bookings (lead_id, slot_time, service, notes, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (lead_id, sample["slot"], sample["service"], "Seeded demo booking", now),
                )
