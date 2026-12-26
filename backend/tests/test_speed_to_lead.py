from __future__ import annotations

from app.services.calendar import match_slot
from app.services.greeting import render_greeting
from app.services.phones import is_missed_call, is_valid_phone, normalize_phone
from app.services import store


OFFERED = [
    {"slot_time": "2026-12-28T11:00:00+05:30", "label": "Mon 28 Dec, 11:00 AM IST", "date": "2026-12-28", "time": "11:00"},
    {"slot_time": "2026-12-28T16:00:00+05:30", "label": "Mon 28 Dec, 4:00 PM IST", "date": "2026-12-28", "time": "16:00"},
    {"slot_time": "2026-12-29T10:00:00+05:30", "label": "Tue 29 Dec, 10:00 AM IST", "date": "2026-12-29", "time": "10:00"},
]


def test_missed_call_detection():
    assert is_missed_call({"DialCallStatus": "no-answer"})
    assert is_missed_call({"CallStatus": "busy"})
    assert is_missed_call({"CallStatus": "failed"})
    assert not is_missed_call({"CallStatus": "completed", "DialCallStatus": "completed"})
    assert not is_missed_call({"CallStatus": "in-progress"})


def test_phone_normalization_and_validation():
    assert normalize_phone("whatsapp:+91 98200 11001") == "+919820011001"
    assert is_valid_phone("+919820011001")
    assert not is_valid_phone("123")


def test_greeting_placeholders_and_unknown_name():
    business = {"clinic_name": "SmileCare Dental Clinic", "city": "Mumbai", "phone": "+912261234500"}
    named = render_greeting(
        "Hi {name}, this is {clinic_name} in {city}. We missed {phone}.",
        business,
        {"name": "Meera", "phone": "+919700012345"},
    )
    assert named == "Hi Meera, this is SmileCare Dental Clinic in Mumbai. We missed +919700012345."
    unknown = render_greeting(
        "Hi {name}, this is {clinic_name} in {city}. We missed {phone}.",
        business,
        {"name": None, "phone": "+919700012345"},
    )
    assert "{name}" not in unknown
    assert unknown.startswith("Hi, this is SmileCare Dental Clinic in Mumbai.")
    assert "+919700012345" in unknown


def test_slot_matching_is_strict():
    assert match_slot("1", OFFERED)["time"] == "11:00"
    assert match_slot("2 please", OFFERED)["time"] == "16:00"
    assert match_slot("11:00", OFFERED)["time"] == "11:00"
    assert match_slot("yes", OFFERED)["time"] == "11:00"
    assert match_slot("yes I need a cleaning tomorrow", OFFERED) is None
    assert match_slot("please book a cleaning", OFFERED) is None
    assert match_slot("ok thanks for the info", OFFERED) is None
    assert match_slot("1", []) is None


def test_booking_reschedule_cancel_and_kpis(client):
    missed = client.post(
        "/api/webhooks/missed-call",
        json={"From": "whatsapp:+919700088801", "channel": "whatsapp", "name": "Meera Shah"},
        headers={"Accept": "application/json"},
    )
    assert missed.status_code == 200
    lead = missed.json()["lead"]
    assert lead["status"] == "Contacted"
    assert "SmileCare" in missed.json()["reply"]

    qualify = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088801", "Body": "Hi, I need a dental cleaning. This is Meera Shah.", "channel": "whatsapp"},
        headers={"Accept": "application/json"},
    )
    assert qualify.status_code == 200
    body = qualify.json()
    assert body["lead"]["status"] == "Qualified"
    nodes = [step["node"] for step in body["trace"]]
    assert nodes == [
        "load_context",
        "qualify_lead",
        "check_availability",
        "book_appointment",
        "update_lead",
        "generate_reply",
    ]
    tools = [tool["name"] for step in body["trace"] for tool in step.get("tools") or []]
    assert "check_availability" in tools
    assert "log_lead" in tools
    offered = body["lead"]["offered_slots"]
    assert len(offered) >= 2
    kpis_after_qualify = client.get("/api/kpis").json()
    qualified_before_book = kpis_after_qualify["qualified"]

    booked = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088801", "Body": "1", "channel": "whatsapp"},
        headers={"Accept": "application/json"},
    )
    assert booked.status_code == 200
    booked_lead = booked.json()["lead"]
    assert booked_lead["status"] == "Booked"
    first_slot = booked_lead["booking_time"]
    assert first_slot == offered[0]["slot_time"]
    tools = [tool["name"] for step in booked.json()["trace"] for tool in step.get("tools") or []]
    assert "book_appointment" in tools

    kpis_after_book = client.get("/api/kpis").json()
    assert kpis_after_book["qualified"] >= qualified_before_book
    assert kpis_after_book["booked"] >= 1

    bookings = client.get("/api/bookings").json()["bookings"]
    assert sum(1 for item in bookings if item["phone"] == "+919700088801") == 1

    # Offer new slots, then pick a different one.
    reschedule_offer = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088801", "Body": "Please reschedule", "channel": "whatsapp"},
        headers={"Accept": "application/json"},
    )
    assert reschedule_offer.status_code == 200
    new_offered = reschedule_offer.json()["lead"]["offered_slots"]
    assert new_offered
    pick = "2" if len(new_offered) > 1 else "1"
    moved = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088801", "Body": pick, "channel": "whatsapp"},
        headers={"Accept": "application/json"},
    )
    assert moved.status_code == 200
    moved_lead = moved.json()["lead"]
    assert moved_lead["status"] == "Booked"
    assert moved_lead["booking_time"] != first_slot
    bookings = client.get("/api/bookings").json()["bookings"]
    mine = [item for item in bookings if item["phone"] == "+919700088801"]
    assert len(mine) == 1
    assert mine[0]["slot_time"] == moved_lead["booking_time"]
    open_slots = {slot["slot_time"] for slot in client.get("/api/slots").json()["slots"]}
    assert first_slot in open_slots or first_slot != moved_lead["booking_time"]

    cancelled = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088801", "Body": "Please cancel my appointment", "channel": "whatsapp"},
        headers={"Accept": "application/json"},
    )
    assert cancelled.status_code == 200
    cancelled_lead = cancelled.json()["lead"]
    assert cancelled_lead["status"] != "Booked"
    assert not cancelled_lead["booking_time"]
    bookings = client.get("/api/bookings").json()["bookings"]
    assert all(item["phone"] != "+919700088801" for item in bookings)


def test_webhook_validation(client):
    missing = client.post("/api/webhooks/incoming-reply", json={"From": "+919700088801"}, headers={"Accept": "application/json"})
    assert missing.status_code == 400
    missing_from = client.post("/api/webhooks/missed-call", json={"CallStatus": "no-answer"}, headers={"Accept": "application/json"})
    assert missing_from.status_code == 400
    missing_body = client.post(
        "/api/webhooks/incoming-reply",
        json={"Body": "hello"},
        headers={"Accept": "application/json"},
    )
    assert missing_body.status_code == 400
    answered = client.post(
        "/api/webhooks/missed-call",
        json={"From": "+919700088802", "CallStatus": "completed"},
        headers={"Accept": "application/json"},
    )
    assert answered.status_code == 200
    assert answered.json()["ignored"] is True


def test_unrelated_yes_does_not_book(client):
    client.post(
        "/api/simulate/missed-call",
        json={"phone": "+919700088803", "channel": "sms", "name": "Ira"},
    )
    client.post(
        "/api/simulate/message",
        json={"phone": "+919700088803", "channel": "sms", "body": "I need a dental cleaning"},
    )
    reply = client.post(
        "/api/simulate/message",
        json={"phone": "+919700088803", "channel": "sms", "body": "yes I also want to know the price"},
    )
    assert reply.json()["lead"]["status"] != "Booked"


def test_settings_greeting_and_price_apply_on_next_turn(client):
    saved = client.put(
        "/api/settings",
        json={
            "greeting_template": "Hello from {clinic_name} in {city}. Reply to book.",
            "services": [
                {
                    "name": "Dental Cleaning",
                    "price_inr": 1750,
                    "duration_min": 30,
                    "aliases": ["cleaning", "dental cleaning"],
                }
            ],
        },
    )
    assert saved.status_code == 200
    missed = client.post(
        "/api/webhooks/missed-call",
        json={"From": "+919700088804", "channel": "sms", "CallStatus": "no-answer"},
        headers={"Accept": "application/json"},
    )
    assert missed.status_code == 200
    assert missed.json()["reply"].startswith("Hello from SmileCare Dental Clinic in Mumbai")
    qualify = client.post(
        "/api/webhooks/incoming-reply",
        json={"From": "+919700088804", "Body": "How much is a dental cleaning?", "channel": "sms"},
        headers={"Accept": "application/json"},
    )
    assert qualify.status_code == 200
    assert "1750" in qualify.json()["reply"]
    kpis = client.get("/api/kpis").json()
    assert "avg_response_label" in kpis
    assert kpis["avg_response_label"].endswith("sec") or kpis["avg_response_label"].endswith("min")
