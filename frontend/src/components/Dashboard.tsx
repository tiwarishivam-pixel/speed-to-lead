"use client";

import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  Booking,
  Business,
  Integrations,
  Kpis,
  Lead,
  Message,
  Slot,
  TraceStep,
} from "@/lib/api";

type Tab = "simulator" | "leads" | "bookings" | "settings";

const TABS: { id: Tab; label: string }[] = [
  { id: "simulator", label: "Live Simulator" },
  { id: "leads", label: "Leads Pipeline" },
  { id: "bookings", label: "Bookings" },
  { id: "settings", label: "Settings & Webhooks" },
];

function statusTone(status: string) {
  if (status === "Booked") return "bg-pine text-paper";
  if (status === "Qualified") return "bg-clay text-paper";
  return "bg-mist text-ink";
}

function formatWhen(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function Dashboard() {
  const [tab, setTab] = useState<Tab>("simulator");
  const [integrations, setIntegrations] = useState<Integrations | null>(null);
  const [business, setBusiness] = useState<Business | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function refreshMeta() {
    try {
      const [nextIntegrations, nextBusiness] = await Promise.all([api.integrations(), api.settings()]);
      setIntegrations(nextIntegrations);
      setBusiness(nextBusiness);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reach the API");
    }
  }

  useEffect(() => {
    void refreshMeta();
  }, []);

  return (
    <div className="min-h-screen">
      <header className="border-b border-mist bg-paper">
        <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 py-5 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="text-sm font-semibold text-pine">{business?.city || "Mumbai"} · IST</p>
            <h1 className="text-3xl font-extrabold tracking-tight text-ink md:text-4xl">
              {business?.clinic_name || "SmileCare Dental Clinic"}
            </h1>
            <p className="mt-1 max-w-2xl text-sm text-ink/80">
              Missed-call text-back, lead qualification, and appointment booking in one desk.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge ok={Boolean(integrations?.anthropic.configured)} label={integrations?.anthropic.label || "Anthropic"} />
            <Badge ok={Boolean(integrations?.twilio.configured)} label={integrations?.twilio.label || "Twilio"} />
            <Badge
              ok={Boolean(integrations?.google_calendar.configured)}
              label={integrations?.google_calendar.label || "Calendar"}
            />
          </div>
        </div>
        <nav className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 pb-3">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setTab(item.id)}
              className={`whitespace-nowrap rounded-full px-4 py-2 text-sm font-bold transition ${
                tab === item.id ? "bg-pine text-paper" : "bg-porcelain text-ink hover:bg-mist"
              }`}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6">
        {error ? (
          <div className="mb-4 rounded-xl bg-clay/10 px-4 py-3 text-sm text-clay">
            {error}. Start the backend, then refresh.
          </div>
        ) : null}
        {tab === "simulator" ? <SimulatorTab onChanged={refreshMeta} /> : null}
        {tab === "leads" ? <LeadsTab /> : null}
        {tab === "bookings" ? <BookingsTab /> : null}
        {tab === "settings" ? (
          <SettingsTab
            business={business}
            integrations={integrations}
            onSaved={(next) => {
              setBusiness(next);
            }}
          />
        ) : null}
      </main>
    </div>
  );
}

function Badge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`rounded-full px-3 py-1 text-xs font-bold ${ok ? "bg-pine text-paper" : "bg-mist text-ink"}`}
    >
      {label}
    </span>
  );
}

function SimulatorTab({ onChanged }: { onChanged: () => Promise<void> }) {
  const [phone, setPhone] = useState("+919811100099");
  const [channel, setChannel] = useState<"sms" | "whatsapp">("whatsapp");
  const [name, setName] = useState("");
  const [draft, setDraft] = useState("");
  const [lead, setLead] = useState<Lead | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [trace, setTrace] = useState<TraceStep[]>([]);
  const [busy, setBusy] = useState(false);
  const [traceOpen, setTraceOpen] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  async function simulateMissedCall(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.missedCall(phone, channel, name || undefined);
      setLead(result.lead);
      const detail = await api.lead(result.lead.id);
      setMessages(detail.transcript);
      setTrace(result.message.graph_trace || []);
      await onChanged();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Missed-call simulation failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendReply(event: FormEvent) {
    event.preventDefault();
    if (!draft.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.sendMessage(phone, draft.trim(), channel);
      setLead(result.lead);
      setMessages(result.transcript);
      setTrace(result.trace);
      setDraft("");
      await onChanged();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not send the message");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(20rem,0.85fr)]">
      <section className="rounded-2xl bg-paper p-4 shadow-panel md:p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 className="text-2xl font-extrabold">Live Simulator</h2>
            <p className="text-sm text-ink/75">Place a missed call, then reply as the patient.</p>
          </div>
          <button
            type="button"
            className="rounded-full bg-porcelain px-3 py-2 text-sm font-bold lg:hidden"
            onClick={() => setTraceOpen((value) => !value)}
          >
            {traceOpen ? "Hide graph trace" : "Show graph trace"}
          </button>
        </div>

        <form onSubmit={simulateMissedCall} className="mt-4 grid gap-3 md:grid-cols-4">
          <label className="text-sm font-semibold md:col-span-2">
            Phone
            <input
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              className="mt-1 w-full rounded-xl border border-mist bg-white px-3 py-2"
              placeholder="+91..."
            />
          </label>
          <label className="text-sm font-semibold">
            Channel
            <select
              value={channel}
              onChange={(event) => setChannel(event.target.value as "sms" | "whatsapp")}
              className="mt-1 w-full rounded-xl border border-mist bg-white px-3 py-2"
            >
              <option value="whatsapp">WhatsApp</option>
              <option value="sms">SMS</option>
            </select>
          </label>
          <label className="text-sm font-semibold">
            Name (optional)
            <input
              value={name}
              onChange={(event) => setName(event.target.value)}
              className="mt-1 w-full rounded-xl border border-mist bg-white px-3 py-2"
            />
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded-xl bg-clay px-4 py-3 text-sm font-extrabold text-paper disabled:opacity-60 md:col-span-4"
          >
            {busy ? "Working…" : "Simulate Missed Call"}
          </button>
        </form>

        <div className="mt-5 flex h-[28rem] flex-col rounded-2xl border border-mist bg-porcelain">
          <div className="flex items-center justify-between border-b border-mist px-4 py-3">
            <div>
              <p className="text-sm font-bold">{lead?.name || lead?.phone || "No active caller"}</p>
              <p className="text-xs text-ink/70">
                {lead ? `${lead.channel} · ${lead.status}` : "Simulate a missed call to start"}
              </p>
            </div>
            {lead ? <span className={`rounded-full px-3 py-1 text-xs font-bold ${statusTone(lead.status)}`}>{lead.status}</span> : null}
          </div>
          <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4">
            {messages.length === 0 ? (
              <p className="text-sm text-ink/70">The instant text-back will land here after a missed call.</p>
            ) : (
              messages.map((message) => (
                <div
                  key={message.id}
                  className={`max-w-[85%] rounded-2xl px-3 py-2 text-sm ${
                    message.role === "user" ? "ml-auto bg-pine text-paper" : "bg-paper text-ink shadow-sm"
                  }`}
                >
                  <p>{message.content}</p>
                  <p className={`mt-1 text-[11px] ${message.role === "user" ? "text-paper/80" : "text-ink/60"}`}>
                    {formatWhen(message.timestamp)}
                  </p>
                </div>
              ))
            )}
            <div ref={chatEndRef} />
          </div>
          <form onSubmit={sendReply} className="flex gap-2 border-t border-mist p-3">
            <input
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              disabled={!lead || busy}
              placeholder={lead ? "Reply as the patient…" : "Start with a missed call"}
              className="flex-1 rounded-xl border border-mist bg-white px-3 py-2"
            />
            <button
              type="submit"
              disabled={!lead || busy || !draft.trim()}
              className="rounded-xl bg-pine px-4 py-2 text-sm font-extrabold text-paper disabled:opacity-50"
            >
              Send
            </button>
          </form>
        </div>
        {notice ? <p className="mt-3 text-sm text-clay">{notice}</p> : null}
      </section>

      <aside className={`${traceOpen ? "block" : "hidden"} lg:block`}>
        <TracePanel lead={lead} trace={trace} />
      </aside>
    </div>
  );
}

function TracePanel({ lead, trace }: { lead: Lead | null; trace: TraceStep[] }) {
  return (
    <section className="rounded-2xl bg-ink p-4 text-paper shadow-panel md:p-5">
      <h2 className="text-2xl font-extrabold">LangGraph Trace</h2>
      <p className="mt-1 text-sm text-paper/75">Nodes and tool calls from the latest turn.</p>
      <div className="mt-4 rounded-xl bg-white/5 p-3 text-sm">
        <p className="font-bold">Current lead</p>
        {lead ? (
          <dl className="mt-2 grid grid-cols-2 gap-2 text-paper/85">
            <div>
              <dt className="text-xs uppercase tracking-wide text-paper/55">Status</dt>
              <dd>{lead.status}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-paper/55">Service</dt>
              <dd>{lead.service_needed || "—"}</dd>
            </div>
            <div className="col-span-2">
              <dt className="text-xs uppercase tracking-wide text-paper/55">Booking</dt>
              <dd>{lead.booking_time ? formatWhen(lead.booking_time) : "Not booked"}</dd>
            </div>
          </dl>
        ) : (
          <p className="mt-2 text-paper/70">No lead selected.</p>
        )}
      </div>
      <ol className="mt-4 space-y-3">
        {trace.length === 0 ? (
          <li className="text-sm text-paper/70">Send a patient reply to inspect load_context through generate_reply.</li>
        ) : (
          trace.map((step, index) => (
            <li key={`${step.node}-${index}`} className="rounded-xl bg-white/5 p-3">
              <p className="font-bold text-paper">{step.node}</p>
              <p className="mt-1 text-sm text-paper/80">{step.detail}</p>
              {(step.tools || []).map((tool, toolIndex) => (
                <div key={`${tool.name}-${toolIndex}`} className="mt-2 rounded-lg bg-black/20 p-2 text-xs">
                  <p className="font-bold text-[#9fe0d6]">{tool.name}</p>
                  <pre className="mt-1 overflow-x-auto whitespace-pre-wrap text-paper/75">
                    {JSON.stringify({ args: tool.args, result: tool.result }, null, 2)}
                  </pre>
                </div>
              ))}
            </li>
          ))
        )}
      </ol>
    </section>
  );
}

function LeadsTab() {
  const [status, setStatus] = useState("");
  const [channel, setChannel] = useState("");
  const [q, setQ] = useState("");
  const [leads, setLeads] = useState<Lead[]>([]);
  const [kpis, setKpis] = useState<Kpis | null>(null);
  const [selected, setSelected] = useState<{ lead: Lead; transcript: Message[] } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      const data = await api.leads({ status: status || undefined, channel: channel || undefined, q: q || undefined });
      setLeads(data.leads);
      setKpis(data.kpis);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load leads");
    }
  }

  useEffect(() => {
    void load();
  }, [status, channel]);

  async function openLead(id: number) {
    const data = await api.lead(id);
    setSelected(data);
  }

  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Kpi label="Total Missed Calls" value={kpis?.total_missed_calls ?? "—"} />
        <Kpi label="Qualified" value={kpis?.qualified ?? "—"} />
        <Kpi label="Booked" value={kpis?.booked ?? "—"} />
        <Kpi label="Avg Response Time" value={kpis ? `${kpis.avg_response_seconds}s` : "—"} />
      </div>

      <div className="flex flex-col gap-3 rounded-2xl bg-paper p-4 shadow-panel md:flex-row">
        <input
          value={q}
          onChange={(event) => setQ(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") void load();
          }}
          placeholder="Search name, phone, or service"
          className="flex-1 rounded-xl border border-mist px-3 py-2"
        />
        <select value={status} onChange={(event) => setStatus(event.target.value)} className="rounded-xl border border-mist px-3 py-2">
          <option value="">All statuses</option>
          <option>Contacted</option>
          <option>Qualified</option>
          <option>Booked</option>
        </select>
        <select value={channel} onChange={(event) => setChannel(event.target.value)} className="rounded-xl border border-mist px-3 py-2">
          <option value="">All channels</option>
          <option value="sms">SMS</option>
          <option value="whatsapp">WhatsApp</option>
        </select>
        <button type="button" onClick={() => void load()} className="rounded-xl bg-pine px-4 py-2 font-bold text-paper">
          Filter
        </button>
      </div>

      {error ? <p className="text-sm text-clay">{error}</p> : null}

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(18rem,0.9fr)]">
        <div className="overflow-hidden rounded-2xl bg-paper shadow-panel">
          <table className="w-full text-left text-sm">
            <thead className="bg-porcelain text-xs uppercase tracking-wide text-ink/60">
              <tr>
                <th className="px-4 py-3">Lead</th>
                <th className="px-4 py-3">Status</th>
                <th className="hidden px-4 py-3 md:table-cell">Service</th>
                <th className="hidden px-4 py-3 lg:table-cell">Updated</th>
              </tr>
            </thead>
            <tbody>
              {leads.map((lead) => (
                <tr
                  key={lead.id}
                  className="cursor-pointer border-t border-mist hover:bg-porcelain"
                  onClick={() => void openLead(lead.id)}
                >
                  <td className="px-4 py-3">
                    <p className="font-bold">{lead.name || "Unknown caller"}</p>
                    <p className="text-xs text-ink/65">
                      {lead.phone} · {lead.channel}
                    </p>
                  </td>
                  <td className="px-4 py-3">
                    <span className={`rounded-full px-2 py-1 text-xs font-bold ${statusTone(lead.status)}`}>{lead.status}</span>
                  </td>
                  <td className="hidden px-4 py-3 md:table-cell">{lead.service_needed || "—"}</td>
                  <td className="hidden px-4 py-3 tabular lg:table-cell">{formatWhen(lead.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {leads.length === 0 ? <p className="px-4 py-6 text-sm text-ink/70">No leads match these filters.</p> : null}
        </div>

        <section className="rounded-2xl bg-paper p-4 shadow-panel">
          {selected ? (
            <>
              <h2 className="text-xl font-extrabold">{selected.lead.name || selected.lead.phone}</h2>
              <p className="text-sm text-ink/70">
                {selected.lead.status} · {selected.lead.service_needed || "No service yet"}
              </p>
              <p className="mt-2 text-sm">Booked slot: {selected.lead.booking_time ? formatWhen(selected.lead.booking_time) : "None"}</p>
              <div className="mt-4 max-h-[28rem] space-y-2 overflow-y-auto">
                {selected.transcript.map((message) => (
                  <div key={message.id} className="rounded-xl bg-porcelain px-3 py-2 text-sm">
                    <p className="text-xs font-bold uppercase text-ink/55">{message.role}</p>
                    <p>{message.content}</p>
                  </div>
                ))}
              </div>
            </>
          ) : (
            <p className="text-sm text-ink/70">Select a lead to open the transcript, extracted fields, and booked slot.</p>
          )}
        </section>
      </div>
    </div>
  );
}

function Kpi({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-2xl bg-paper px-4 py-4 shadow-panel">
      <p className="text-sm font-semibold text-ink/65">{label}</p>
      <p className="mt-1 text-3xl font-extrabold tabular">{value}</p>
    </div>
  );
}

function BookingsTab() {
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [slots, setSlots] = useState<Slot[]>([]);
  const [source, setSource] = useState("");

  useEffect(() => {
    void Promise.all([api.bookings(), api.slots()]).then(([bookingData, slotData]) => {
      setBookings(bookingData.bookings);
      setSlots(slotData.slots);
      setSource(slotData.source);
    });
  }, []);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section className="rounded-2xl bg-paper p-4 shadow-panel">
        <h2 className="text-2xl font-extrabold">Confirmed appointments</h2>
        <div className="mt-4 space-y-3">
          {bookings.length === 0 ? <p className="text-sm text-ink/70">No bookings yet.</p> : null}
          {bookings.map((booking) => (
            <article key={booking.id} className="rounded-xl bg-porcelain px-4 py-3">
              <p className="font-bold">{booking.name || booking.phone}</p>
              <p className="text-sm">
                {booking.service} · {formatWhen(booking.slot_time)}
              </p>
              <p className="text-xs text-ink/65">{booking.notes}</p>
            </article>
          ))}
        </div>
      </section>
      <section className="rounded-2xl bg-paper p-4 shadow-panel">
        <h2 className="text-2xl font-extrabold">Open IST slots</h2>
        <p className="text-sm text-ink/70">Source: {source || "loading"}</p>
        <ul className="mt-4 grid gap-2 sm:grid-cols-2">
          {slots.map((slot) => (
            <li key={slot.slot_time} className="rounded-xl border border-mist px-3 py-2 text-sm font-semibold">
              {slot.label}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function SettingsTab({
  business,
  integrations,
  onSaved,
}: {
  business: Business | null;
  integrations: Integrations | null;
  onSaved: (business: Business) => void;
}) {
  const [form, setForm] = useState<Business | null>(business);
  const [saved, setSaved] = useState<string | null>(null);
  const origin = useMemo(() => (typeof window === "undefined" ? "" : window.location.origin), []);

  useEffect(() => {
    setForm(business);
  }, [business]);

  if (!form) {
    return <p className="text-sm text-ink/70">Loading clinic settings…</p>;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    const next = await api.saveSettings(form);
    onSaved(next);
    setForm(next);
    setSaved("Saved. The agent will use this profile on the next turn.");
  }

  function copy(value: string) {
    void navigator.clipboard.writeText(value);
    setSaved("Webhook URL copied.");
  }

  const missedUrl = `${origin}/api/webhooks/missed-call`;
  const replyUrl = `${origin}/api/webhooks/incoming-reply`;

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(18rem,0.9fr)]">
      <form onSubmit={save} className="space-y-3 rounded-2xl bg-paper p-4 shadow-panel">
        <h2 className="text-2xl font-extrabold">Clinic profile</h2>
        <Field label="Clinic name" value={form.clinic_name} onChange={(value) => setForm({ ...form, clinic_name: value })} />
        <Field label="City" value={form.city} onChange={(value) => setForm({ ...form, city: value })} />
        <Field label="Phone" value={form.phone} onChange={(value) => setForm({ ...form, phone: value })} />
        <Field label="Address" value={form.address} onChange={(value) => setForm({ ...form, address: value })} />
        <label className="block text-sm font-semibold">
          Missed-call greeting
          <textarea
            value={form.greeting_template}
            onChange={(event) => setForm({ ...form, greeting_template: event.target.value })}
            rows={4}
            className="mt-1 w-full rounded-xl border border-mist px-3 py-2"
          />
        </label>
        <label className="block text-sm font-semibold">
          Services JSON
          <textarea
            value={JSON.stringify(form.services, null, 2)}
            onChange={(event) => {
              try {
                setForm({ ...form, services: JSON.parse(event.target.value) });
              } catch {
                setSaved("Services JSON is not valid yet.");
              }
            }}
            rows={8}
            className="mt-1 w-full rounded-xl border border-mist px-3 py-2 font-mono text-xs"
          />
        </label>
        <button type="submit" className="rounded-xl bg-pine px-4 py-3 font-extrabold text-paper">
          Save settings
        </button>
        {saved ? <p className="text-sm text-pine">{saved}</p> : null}
      </form>

      <section className="space-y-4">
        <div className="rounded-2xl bg-paper p-4 shadow-panel">
          <h2 className="text-xl font-extrabold">Webhook URLs</h2>
          <WebhookRow label="Missed call" value={missedUrl} onCopy={copy} />
          <WebhookRow label="Incoming reply" value={replyUrl} onCopy={copy} />
        </div>
        <div className="rounded-2xl bg-paper p-4 shadow-panel">
          <h2 className="text-xl font-extrabold">Twilio setup</h2>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-ink/80">
            <li>Buy or use a Twilio number that can send SMS, and optionally enable WhatsApp.</li>
            <li>Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER, and TWILIO_WHATSAPP_FROM in `.env`.</li>
            <li>Point the voice status callback or missed-call flow at the missed-call URL. Missed statuses are no-answer, busy, and failed.</li>
            <li>Point the SMS or WhatsApp incoming webhook at the incoming-reply URL.</li>
            <li>Restart `npm run dev` after changing environment variables.</li>
          </ol>
        </div>
        <div className="rounded-2xl bg-paper p-4 shadow-panel">
          <h2 className="text-xl font-extrabold">Integrations</h2>
          <ul className="mt-3 space-y-2 text-sm">
            <li>Anthropic: {integrations?.anthropic.label}</li>
            <li>Twilio: {integrations?.twilio.label}</li>
            <li>Google Calendar: {integrations?.google_calendar.label}</li>
          </ul>
          <p className="mt-3 text-sm text-ink/70">
            Demo Mode stays on until keys exist. Add ANTHROPIC_API_KEY to switch qualification and replies to Claude.
          </p>
        </div>
      </section>
    </div>
  );
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  return (
    <label className="block text-sm font-semibold">
      {label}
      <input value={value || ""} onChange={(event) => onChange(event.target.value)} className="mt-1 w-full rounded-xl border border-mist px-3 py-2" />
    </label>
  );
}

function WebhookRow({ label, value, onCopy }: { label: string; value: string; onCopy: (value: string) => void }) {
  return (
    <div className="mt-3">
      <p className="text-sm font-semibold">{label}</p>
      <div className="mt-1 flex gap-2">
        <input readOnly value={value} className="flex-1 rounded-xl border border-mist bg-porcelain px-3 py-2 text-xs" />
        <button type="button" onClick={() => onCopy(value)} className="rounded-xl bg-ink px-3 py-2 text-xs font-bold text-paper">
          Copy
        </button>
      </div>
    </div>
  );
}
