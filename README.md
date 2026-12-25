# SmileCare Speed-to-Lead

Local missed-call recovery app for SmileCare Dental Clinic, Mumbai. A missed call triggers an instant text-back. Patient replies run through a LangGraph agent that qualifies the lead, checks IST calendar slots, books the chosen time, and updates lead status.

The UI and webhooks share one URL. Next.js proxies `/api/*` to FastAPI.

## Demo Mode

The app runs end to end with no API keys. Sample clinic data, leads, and bookings are seeded into SQLite. LangGraph still executes `load_context`, `qualify_lead`, `check_availability`, `book_appointment`, `update_lead`, and `generate_reply` using a deterministic fallback.

When keys are present, the same nodes switch to live services:

- `ANTHROPIC_API_KEY` → Claude via `langchain-anthropic`
- Twilio vars → live SMS / WhatsApp
- Google Calendar vars → live free/busy and event create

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

Manual equivalent:

```powershell
py -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd frontend
npm install
cd ..
```

## Start

```powershell
npm run dev
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). If port 3000 is already taken, `npm run dev` uses 3001 or 3002 and prints the URL.

- FastAPI: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- UI and webhooks: the URL printed by `npm run dev`

## Demo flow

1. Open **Live Simulator**.
2. Click **Simulate Missed Call**.
3. Reply as the patient, for example: `Hi, I need a dental cleaning. This is Meera.`
4. Reply with `1` to book the first offered slot.
5. Check **Leads Pipeline** for status `Booked` and **Bookings** for the appointment.

## Environment

Copy `.env.example` to `.env`. Every variable is optional.

| Variable | Purpose |
| --- | --- |
| `ANTHROPIC_API_KEY` | Live Claude replies and qualification |
| `TWILIO_ACCOUNT_SID` | Twilio account |
| `TWILIO_AUTH_TOKEN` | Twilio auth |
| `TWILIO_FROM_NUMBER` | SMS sender, E.164 |
| `TWILIO_WHATSAPP_FROM` | WhatsApp sender, with or without `whatsapp:` |
| `GOOGLE_CALENDAR_ID` | Calendar to read and book |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | Raw JSON or path to the service-account key |

Never commit `.env`.

## Webhooks

- `POST /api/webhooks/missed-call` — Twilio-style `From`, `DialCallStatus`, `CallStatus`. Missed when status is `no-answer`, `busy`, or `failed`.
- `POST /api/webhooks/incoming-reply` — Twilio SMS/WhatsApp `From` and `Body`. `whatsapp:` prefixes are stripped.

## Project layout

- `backend/` FastAPI, LangGraph, SQLite
- `frontend/` Next.js dashboard
- `scripts/dev.mjs` starts both servers on Windows
