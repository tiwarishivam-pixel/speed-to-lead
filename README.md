# SmileCare Speed-to-Lead

Local missed-call recovery app for SmileCare Dental Clinic, Mumbai. A missed call triggers an instant text-back. Patient replies run through a LangGraph agent that qualifies the lead, checks IST calendar slots, books, reschedules, or cancels, and updates lead status.

The UI and webhooks share one URL. Next.js proxies `/api/*` to FastAPI.

## Features

- Live Simulator that posts to the real webhook endpoints
- Demo Mode with no API keys; Claude, Twilio, and Google Calendar switch on when configured
- LangGraph nodes: `load_context`, `qualify_lead`, `check_availability`, `book_appointment`, `update_lead`, `generate_reply`
- Strict slot booking, reschedule, and cancel
- Leads pipeline with KPIs, search, filters, and transcript detail
- Bookings plus open IST slots
- Structured clinic settings, FAQ, greeting placeholders, webhook URLs, and demo reset

## Demo Mode

The app runs end to end with no API keys. Sample clinic data, leads, bookings, and FAQ entries are seeded into SQLite. LangGraph still executes every node using a deterministic fallback.

When keys are present, the same nodes switch to live services:

- `ANTHROPIC_API_KEY` → Claude via `langchain-anthropic`
- Twilio vars → live SMS / WhatsApp
- Google Calendar vars → live free/busy and event create

If Claude fails, the turn falls back to the deterministic reply and records that in the trace.

## Requirements

- Windows 10/11
- Python 3.11+ (`py` or `python`)
- Node.js 20+

## Setup (PowerShell)

```powershell
cd "C:\Users\Manish Tiwari\Desktop\Projects FullStack-Ai\automation"
copy .env.example .env
npm run setup
```

`npm run setup` creates `backend\.venv`, installs Python requirements, and runs `npm install` in `frontend`.

## Start

```powershell
npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). If port 3000 is already taken, `npm run dev` uses 3001 or 3002 and prints the URL.

- FastAPI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- UI and webhooks: the URL printed by `npm run dev`

## Demo script

1. Open **Live Simulator**. Confirm the Demo Mode banner.
2. Use a fresh phone such as `+919700012345`, channel WhatsApp, name Meera.
3. Click **Simulate Missed Call**. The greeting appears and the lead is Contacted.
4. Send `Hi, I need a dental cleaning. This is Meera.` The lead becomes Qualified and the trace shows every node plus `check_availability` and `log_lead`.
5. Click slot `1` or reply `1`. The lead becomes Booked. **Qualified** KPI does not drop.
6. Open **Bookings** and confirm the appointment.
7. In the simulator send `Please reschedule`, then pick another offered slot. The old slot is released.
8. Send `Please cancel`. The booking disappears and the lead is no longer Booked.
9. In **Settings**, change a service price or the greeting, save, then run another missed call or price question.
10. Use **Leads Pipeline** search and open a transcript.

## Reset demo data

Open **Settings & Webhooks**, choose **Reset demo data**, then **Confirm reset**. This reseeds SmileCare sample leads and bookings. It does not delete `.env`.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

## Environment

Copy `.env.example` to `.env`. Every variable is optional.

| Variable | Purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | Live Claude replies and qualification |
| `TWILIO_ACCOUNT_SID` | Twilio account |
| `TWILIO_AUTH_TOKEN` | Twilio auth and signature checks |
| `TWILIO_FROM_NUMBER` | SMS sender, E.164 |
| `TWILIO_WHATSAPP_FROM` | WhatsApp sender, with or without `whatsapp:` |
| `GOOGLE_CALENDAR_ID` | Calendar to read and book |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Raw JSON or path to the service-account key |

Never commit `.env`.

## Webhooks

- `POST /api/webhooks/missed-call` — Twilio-style `From`, `DialCallStatus`, `CallStatus`. Missed when status is `no-answer`, `busy`, or `failed`. Answered calls are ignored. JSON simulator requests with `Accept: application/json` return JSON.
- `POST /api/webhooks/incoming-reply` — Twilio SMS/WhatsApp `From` and `Body`. `whatsapp:` prefixes are stripped. Missing `From` or `Body` returns HTTP 400.
- `/api/simulate/missed-call` and `/api/simulate/message` remain aliases.
- If `TWILIO_AUTH_TOKEN` is set and the request includes `X-Twilio-Signature`, the signature is validated. Demo JSON requests without that header still work.
- For a public Twilio URL on this machine, run `ngrok http 3000` (or the port printed by `npm run dev`) and paste the https webhook URLs into Twilio.

Greeting placeholders: `{clinic_name}`, `{city}`, `{name}`, `{phone}`.

## Project layout

- `backend/` FastAPI, LangGraph, SQLite, pytest
- `frontend/` Next.js dashboard
- `scripts/dev.mjs` starts both servers on Windows
