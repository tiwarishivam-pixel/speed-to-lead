# Speed-to-Lead

## Platform
web

## Users
Clinic front-desk and operations staff at SmileCare Dental Clinic in Mumbai. They work daytime hours at a desk, often with a phone nearby, and need to recover missed callers before those patients book elsewhere.

Facts in this section are inferred from the product brief because this is a background build with a complete specification.

## Purpose
Recover missed calls with an instant text-back, qualify the patient, and book an appointment. The distinctive mechanism is a stateful LangGraph agent that keeps per-caller history, inspectable node traces, and calendar booking in one local dashboard.

## Workflows
- Simulate or receive a missed call, then continue the conversation in the Live Simulator.
- Review the leads pipeline, transcripts, extracted fields, and booked slots.
- Inspect confirmed bookings and upcoming IST openings.
- Edit the clinic profile and copy webhook URLs for Twilio.

## Constraints
- Runs locally on Windows as one web app.
- Demo Mode must work with no external API keys.
- Live path uses Anthropic Claude, Twilio, and Google Calendar when those env vars exist.
- Stack is specified: Next.js App Router, TypeScript, Tailwind, FastAPI, LangGraph, SQLite.

## Voice
Clear clinic-operations language. Short, specific, no hype.

## Open decisions
Visual identity was not specified in the brief and is recorded in DESIGN.md after the build.
