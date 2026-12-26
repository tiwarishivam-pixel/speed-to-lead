from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

from ..services.conversation import handle_incoming_reply, handle_missed_call
from ..services.phones import clip_message, detect_channel, is_missed_call, is_valid_phone, normalize_phone
from ..services.twilio_auth import validate_twilio_request

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


async def _payload(request: Request) -> dict[str, Any]:
    content_type = (request.headers.get("content-type") or "").lower()
    if "application/json" in content_type:
        data = await request.json()
        return data if isinstance(data, dict) else {}
    form = await request.form()
    return {key: form.get(key) for key in form.keys()}


def _twiml(message: str | None = None) -> Response:
    if not message:
        xml = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'
    else:
        safe = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        xml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{safe}</Message></Response>'
    return Response(content=xml, media_type="application/xml")


def _wants_json(request: Request) -> bool:
    accept = (request.headers.get("accept") or "").lower()
    content_type = (request.headers.get("content-type") or "").lower()
    return "application/json" in accept or "application/json" in content_type


def _guard(request: Request, payload: dict[str, Any]) -> None:
    if not validate_twilio_request(request, payload):
        raise HTTPException(status_code=403, detail="Invalid Twilio signature.")


@router.post("/missed-call")
async def missed_call(request: Request):
    payload = await _payload(request)
    _guard(request, payload)
    raw_from = str(payload.get("From") or payload.get("from") or payload.get("phone") or "")
    phone = normalize_phone(raw_from)
    channel = detect_channel(raw_from, str(payload.get("channel") or payload.get("Channel") or "sms"))
    if not is_valid_phone(phone):
        raise HTTPException(status_code=400, detail="From/phone is required and must be a valid number.")
    status_present = any(payload.get(key) for key in ("DialCallStatus", "CallStatus", "dial_call_status", "call_status"))
    if status_present and not is_missed_call(payload):
        ignored = {"ok": True, "ignored": True, "reason": "Call was answered or not a missed status"}
        return ignored if _wants_json(request) else _twiml()
    result = handle_missed_call(phone, channel=channel, caller_name=payload.get("CallerName") or payload.get("name"))
    if _wants_json(request):
        return {"ok": True, **result}
    return _twiml()


@router.post("/incoming-reply")
async def incoming_reply(request: Request):
    payload = await _payload(request)
    _guard(request, payload)
    raw_from = str(payload.get("From") or payload.get("from") or payload.get("phone") or "")
    body = clip_message(str(payload.get("Body") or payload.get("body") or payload.get("message") or ""))
    phone = normalize_phone(raw_from)
    channel = detect_channel(raw_from, str(payload.get("channel") or "sms"))
    if not is_valid_phone(phone) or not body:
        raise HTTPException(status_code=400, detail="From and Body are required.")
    result = handle_incoming_reply(phone, body, channel=channel)
    if _wants_json(request):
        return {"ok": True, **result}
    return _twiml(result.get("reply"))
