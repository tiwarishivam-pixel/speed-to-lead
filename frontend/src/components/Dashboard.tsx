"use client";

import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import {
  api,
  Booking,
  Business,
  Delivery,
  FaqItem,
  Integrations,
  Kpis,
  Lead,
  Message,
  ServiceItem,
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

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"] as const;

function statusTone(status: string) {
  if (status === "Booked") return "bg-pine text-paper";
  if (status === "Qualified") return "bg-clay text-paper";
  return "bg-mist text-ink";
}

function formatWhen(value?: string | null) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${date.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  })} IST`;
}

function formatAvg(kpis: Kpis | null) {
  if (!kpis) return "—";
  if (kpis.avg_response_label) return kpis.avg_response_label;
  if (kpis.avg_response_seconds < 60) return `${Math.round(kpis.avg_response_seconds)} sec`;
  return `${(kpis.avg_response_seconds / 60).toFixed(1)} min`;
}

function deliveryLabel(delivery: Delivery | null) {
  if (!delivery) return "No delivery yet";
  if (delivery.mode === "twilio" && delivery.sent) return "Twilio sent";
  if (delivery.mode === "twilio") return "Twilio failed";
  return "Simulator stored";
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

  const missingKeys = [
    integrations && !integrations.anthropic.configured ? "Anthropic" : null,
    integrations && !integrations.twilio.configured ? "Twilio" : null,
    integrations && !integrations.google_calendar.configured ? "Google Calendar" : null,
  ].filter(Boolean);
  const demoMode = missingKeys.length > 0;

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
        {demoMode ? (
          <div className="border-t border-mist bg-clay/10 px-4 py-2 text-sm font-semibold text-ink">
            Demo Mode is on because {missingKeys.join(", ")} {missingKeys.length === 1 ? "key is" : "keys are"} missing. The full missed-call flow still runs with no API keys.
          </div>
        ) : null}
        <nav className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 py-3">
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
        <div className={tab === "simulator" ? "block" : "hidden"}>
          <SimulatorTab onChanged={refreshMeta} />
        </div>
        {tab === "leads" ? <LeadsTab /> : null}
        {tab === "bookings" ? <BookingsTab /> : null}
        {tab === "settings" ? (
          <SettingsTab
            business={business}
            integrations={integrations}
            onSaved={(next) => {
              setBusiness(next);
            }}
            onReset={refreshMeta}
          />
        ) : null}
      </main>
    </div>
  );
}

function Badge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span className={`rounded-full px-3 py-1 text-xs font-bold ${ok ? "bg-pine text-paper" : "bg-mist text-ink"}`}>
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
  const [mode, setMode] = useState("demo");
  const [delivery, setDelivery] = useState<Delivery | null>(null);
  const [busy, setBusy] = useState(false);
  const [traceOpen, setTraceOpen] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const lookupSeq = useRef(0);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  useEffect(() => {
    let cancelled = false;
    const seq = ++lookupSeq.current;
    const handle = window.setTimeout(() => {
      if (!phone.trim()) return;
      void api
        .lookup(phone)
        .then((data) => {
          if (cancelled || seq !== lookupSeq.current) return;
          if (!data.lead) {
            setLead(null);
            setMessages([]);
            setTrace([]);
            return;
          }
          setLead(data.lead);
          setMessages(data.transcript);
          setTrace(data.latest_trace || []);
          setChannel(data.lead.channel === "sms" ? "sms" : "whatsapp");
        })
        .catch(() => undefined);
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(handle);
    };
  }, [phone]);

  async function simulateMissedCall(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.missedCall(phone, channel, name || undefined);
      lookupSeq.current += 1;
      setLead(result.lead);
      setMessages(result.transcript || []);
      setTrace(result.message.graph_trace || []);
      setDelivery(result.delivery);
      await onChanged();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Missed-call simulation failed");
    } finally {
      setBusy(false);
    }
  }

  async function sendText(text: string) {
    if (!text.trim()) return;
    setBusy(true);
    setNotice(null);
    try {
      const result = await api.sendMessage(phone, text.trim(), channel);
      lookupSeq.current += 1;
      setLead(result.lead);
      setMessages(result.transcript);
      setTrace(result.trace);
      setMode(result.mode);
      setDelivery(result.delivery);
      setDraft("");
      await onChanged();
    } catch (err) {
      setNotice(err instanceof Error ? err.message : "Could not send the message");
    } finally {
      setBusy(false);
    }
  }

  async function sendReply(event: FormEvent) {
    event.preventDefault();
    await sendText(draft);
  }

  const offered = lead?.offered_slots || [];

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.15fr)_minmax(20rem,0.85fr)]">
      <section className="rounded-2xl bg-paper p-4 shadow-panel md:p-5">
        <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
          <div>
            <h2 className="text-2xl font-extrabold">Live Simulator</h2>
            <p className="text-sm text-ink/75">Missed calls and replies go through the real webhook endpoints.</p>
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

        <div className="mt-3 flex flex-wrap gap-2">
          {["Hi, I need a dental cleaning. This is Meera.", "What are your hours?", "How much is whitening?", "Please reschedule", "Please cancel"].map(
            (quick) => (
              <button
                key={quick}
                type="button"
                disabled={!lead || busy}
                onClick={() => void sendText(quick)}
                className="rounded-full bg-porcelain px-3 py-1 text-xs font-bold disabled:opacity-50"
              >
                {quick}
              </button>
            ),
          )}
          {offered.length > 0
            ? offered.slice(0, 3).map((slot, index) => (
                <button
                  key={`quick-slot-${slot.slot_time}`}
                  type="button"
                  disabled={busy}
                  onClick={() => void sendText(String(index + 1))}
                  className="rounded-full bg-pine px-3 py-1 text-xs font-bold text-paper disabled:opacity-50"
                >
                  Slot {index + 1}
                </button>
              ))
            : null}
        </div>

        <div className="mt-5 flex h-[28rem] flex-col rounded-2xl border border-mist bg-porcelain">
          <div className="flex items-center justify-between border-b border-mist px-4 py-3">
            <div>
              <p className="text-sm font-bold">{lead?.name || lead?.phone || "No active caller"}</p>
              <p className="text-xs text-ink/70">
                {lead ? `${lead.channel} · ${lead.status} · ${deliveryLabel(delivery)}` : "Enter a phone to load an existing transcript"}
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
            {offered.length > 0 ? (
              <div className="flex flex-wrap gap-2">
                {offered.slice(0, 3).map((slot, index) => (
                  <button
                    key={slot.slot_time}
                    type="button"
                    disabled={busy}
                    onClick={() => void sendText(String(index + 1))}
                    className="rounded-xl border border-pine bg-paper px-3 py-2 text-xs font-bold text-pine"
                  >
                    {index + 1}. {slot.label}
                  </button>
                ))}
              </div>
            ) : null}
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
        <TracePanel lead={lead} trace={trace} mode={mode} />
      </aside>
    </div>
  );
}

function TracePanel({ lead, trace, mode }: { lead: Lead | null; trace: TraceStep[]; mode: string }) {
  return (
    <section className="rounded-2xl bg-ink p-4 text-paper shadow-panel md:p-5">
      <h2 className="text-2xl font-extrabold">LangGraph Trace</h2>
      <p className="mt-1 text-sm text-paper/75">
        Nodes and tool calls from the latest turn. Engine: {mode === "live" ? "Claude" : "demo"}.
      </p>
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
  const [selected, setSelected] = useState<{ lead: Lead; transcript: Message[]; latest_trace?: TraceStep[] | null } | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function load(search = q) {
    setLoading(true);
    try {
      const data = await api.leads({ status: status || undefined, channel: channel || undefined, q: search || undefined });
      setLeads(data.leads);
      setKpis(data.kpis);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load leads");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    const handle = window.setTimeout(() => {
      void load(q);
    }, 250);
    return () => window.clearTimeout(handle);
  }, [status, channel, q]);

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
        <Kpi label="Avg Response Time" value={formatAvg(kpis)} />
      </div>

      <div className="flex flex-col gap-3 rounded-2xl bg-paper p-4 shadow-panel md:flex-row">
        <input
          value={q}
          onChange={(event) => setQ(event.target.value)}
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
      {loading ? <p className="text-sm text-ink/70">Loading leads…</p> : null}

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
          {!loading && leads.length === 0 ? (
            <p className="px-4 py-6 text-sm text-ink/70">No leads match these filters. Clear search or simulate a missed call.</p>
          ) : null}
        </div>

        <section className="rounded-2xl bg-paper p-4 shadow-panel">
          {selected ? (
            <>
              <h2 className="text-xl font-extrabold">{selected.lead.name || selected.lead.phone}</h2>
              <dl className="mt-2 grid grid-cols-2 gap-2 text-sm">
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Phone</dt>
                  <dd>{selected.lead.phone}</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Channel</dt>
                  <dd>{selected.lead.channel}</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Status</dt>
                  <dd>{selected.lead.status}</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Service</dt>
                  <dd>{selected.lead.service_needed || "—"}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-xs font-bold uppercase text-ink/55">Booked slot</dt>
                  <dd>{selected.lead.booking_time ? formatWhen(selected.lead.booking_time) : "None"}</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Created</dt>
                  <dd>{formatWhen(selected.lead.created_at)}</dd>
                </div>
                <div>
                  <dt className="text-xs font-bold uppercase text-ink/55">Updated</dt>
                  <dd>{formatWhen(selected.lead.updated_at)}</dd>
                </div>
                <div className="col-span-2">
                  <dt className="text-xs font-bold uppercase text-ink/55">First response</dt>
                  <dd>{formatWhen(selected.lead.first_response_at)}</dd>
                </div>
              </dl>
              <div className="mt-4 max-h-[18rem] space-y-2 overflow-y-auto">
                {selected.transcript.map((message) => (
                  <div key={message.id} className="rounded-xl bg-porcelain px-3 py-2 text-sm">
                    <p className="text-xs font-bold uppercase text-ink/55">
                      {message.role} · {formatWhen(message.timestamp)}
                    </p>
                    <p>{message.content}</p>
                  </div>
                ))}
              </div>
              <div className="mt-4">
                <p className="text-sm font-bold">Latest graph trace</p>
                {(selected.latest_trace || []).length === 0 ? (
                  <p className="text-sm text-ink/70">No graph trace stored for this lead yet.</p>
                ) : (
                  <ol className="mt-2 space-y-2">
                    {(selected.latest_trace || []).map((step, index) => (
                      <li key={`${step.node}-${index}`} className="rounded-xl bg-porcelain px-3 py-2 text-xs">
                        <p className="font-bold">{step.node}</p>
                        <p>{step.detail}</p>
                        {(step.tools || []).map((tool, toolIndex) => (
                          <pre key={`${tool.name}-${toolIndex}`} className="mt-1 overflow-x-auto whitespace-pre-wrap text-ink/75">
                            {tool.name}: {JSON.stringify({ args: tool.args, result: tool.result })}
                          </pre>
                        ))}
                      </li>
                    ))}
                  </ol>
                )}
              </div>
            </>
          ) : (
            <p className="text-sm text-ink/70">Select a lead to open the transcript, extracted fields, booked slot, and latest trace.</p>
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
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    try {
      const [bookingData, slotData] = await Promise.all([api.bookings(), api.slots()]);
      setBookings([...bookingData.bookings].sort((a, b) => a.slot_time.localeCompare(b.slot_time)));
      setSlots(slotData.slots);
      setSource(slotData.source);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load bookings");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <p className="text-sm text-ink/70">{loading ? "Refreshing bookings…" : "Upcoming appointments first."}</p>
        <button type="button" onClick={() => void load()} className="rounded-xl bg-pine px-3 py-2 text-sm font-bold text-paper">
          Refresh
        </button>
      </div>
      {error ? <p className="text-sm text-clay">{error}</p> : null}
      <div className="grid gap-4 lg:grid-cols-2">
        <section className="rounded-2xl bg-paper p-4 shadow-panel">
          <h2 className="text-2xl font-extrabold">Confirmed appointments</h2>
          <div className="mt-4 space-y-3">
            {!loading && bookings.length === 0 ? <p className="text-sm text-ink/70">No bookings yet.</p> : null}
            {bookings.map((booking) => (
              <article key={booking.id} className="rounded-xl bg-porcelain px-4 py-3">
                <p className="font-bold">{booking.name || "Unknown patient"}</p>
                <p className="text-sm">
                  {booking.phone} · {booking.channel} · {booking.service}
                </p>
                <p className="text-sm">{formatWhen(booking.slot_time)}</p>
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
    </div>
  );
}

function SettingsTab({
  business,
  integrations,
  onSaved,
  onReset,
}: {
  business: Business | null;
  integrations: Integrations | null;
  onSaved: (business: Business) => void;
  onReset: () => Promise<void>;
}) {
  const [form, setForm] = useState<Business | null>(business);
  const [saved, setSaved] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const origin = useMemo(() => (typeof window === "undefined" ? "" : window.location.origin), []);

  useEffect(() => {
    if (business) {
      setForm({
        ...business,
        faq: business.faq || [],
        services: business.services || [],
      });
    }
  }, [business]);

  if (!form) {
    return <p className="text-sm text-ink/70">Loading clinic settings…</p>;
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    if (!form) return;
    setSaveError(null);
    try {
      const next = await api.saveSettings(form);
      onSaved(next);
      setForm(next);
      setSaved("Saved. The agent will use this profile on the next turn.");
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : "Could not save settings");
    }
  }

  function copy(value: string) {
    void navigator.clipboard.writeText(value);
    setSaved("Webhook URL copied.");
  }

  function updateService(index: number, patch: Partial<ServiceItem>) {
    if (!form) return;
    const services = form.services.map((item, i) => (i === index ? { ...item, ...patch } : item));
    setForm({ ...form, services });
  }

  function updateFaq(index: number, patch: Partial<FaqItem>) {
    if (!form) return;
    const faq = form.faq.map((item, i) => (i === index ? { ...item, ...patch } : item));
    setForm({ ...form, faq });
  }

  const missedUrl = `${origin}/api/webhooks/missed-call`;
  const replyUrl = `${origin}/api/webhooks/incoming-reply`;

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1.1fr)_minmax(18rem,0.9fr)]">
      <form onSubmit={save} className="space-y-4 rounded-2xl bg-paper p-4 shadow-panel">
        <h2 className="text-2xl font-extrabold">Clinic profile</h2>
        <Field label="Clinic name" value={form.clinic_name} onChange={(value) => setForm({ ...form, clinic_name: value })} />
        <Field label="City" value={form.city} onChange={(value) => setForm({ ...form, city: value })} />
        <Field label="Phone" value={form.phone} onChange={(value) => setForm({ ...form, phone: value })} />
        <Field label="Address" value={form.address} onChange={(value) => setForm({ ...form, address: value })} />
        <Field label="Timezone" value={form.timezone} onChange={(value) => setForm({ ...form, timezone: value })} />
        <label className="block text-sm font-semibold">
          Slot length (minutes)
          <input
            type="number"
            min={10}
            max={120}
            value={form.slot_minutes}
            onChange={(event) => setForm({ ...form, slot_minutes: Number(event.target.value) })}
            className="mt-1 w-full rounded-xl border border-mist px-3 py-2"
          />
        </label>

        <div>
          <p className="text-sm font-semibold">Weekly hours</p>
          <div className="mt-2 space-y-2">
            {DAYS.map((day) => {
              const window = form.hours?.[day];
              const closed = !window;
              return (
                <div key={day} className="grid grid-cols-2 items-center gap-2 text-sm sm:grid-cols-[6rem_auto_1fr_1fr]">
                  <span className="font-semibold capitalize">{day}</span>
                  <label className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={closed}
                      onChange={(event) =>
                        setForm({
                          ...form,
                          hours: {
                            ...form.hours,
                            [day]: event.target.checked ? null : { open: "09:00", close: "19:00" },
                          },
                        })
                      }
                    />
                    Closed
                  </label>
                  <input
                    type="time"
                    disabled={closed}
                    value={window?.open || "09:00"}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        hours: { ...form.hours, [day]: { open: event.target.value, close: window?.close || "19:00" } },
                      })
                    }
                    className="rounded-xl border border-mist px-2 py-1"
                  />
                  <input
                    type="time"
                    disabled={closed}
                    value={window?.close || "19:00"}
                    onChange={(event) =>
                      setForm({
                        ...form,
                        hours: { ...form.hours, [day]: { open: window?.open || "09:00", close: event.target.value } },
                      })
                    }
                    className="rounded-xl border border-mist px-2 py-1"
                  />
                </div>
              );
            })}
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold">Services</p>
            <button
              type="button"
              className="text-sm font-bold text-pine"
              onClick={() =>
                setForm({
                  ...form,
                  services: [...form.services, { name: "", price_inr: 0, duration_min: 30, aliases: [] }],
                })
              }
            >
              Add service
            </button>
          </div>
          <div className="mt-2 space-y-3">
            {form.services.map((service, index) => (
              <div key={`${service.name}-${index}`} className="grid gap-2 rounded-xl bg-porcelain p-3 md:grid-cols-4">
                <input
                  value={service.name}
                  placeholder="Name"
                  onChange={(event) => updateService(index, { name: event.target.value })}
                  className="rounded-xl border border-mist px-2 py-1"
                />
                <input
                  type="number"
                  value={service.price_inr}
                  placeholder="Price INR"
                  onChange={(event) => updateService(index, { price_inr: Number(event.target.value) })}
                  className="rounded-xl border border-mist px-2 py-1"
                />
                <input
                  type="number"
                  value={service.duration_min}
                  placeholder="Minutes"
                  onChange={(event) => updateService(index, { duration_min: Number(event.target.value) })}
                  className="rounded-xl border border-mist px-2 py-1"
                />
                <input
                  value={(service.aliases || []).join(", ")}
                  placeholder="Aliases, comma separated"
                  onChange={(event) =>
                    updateService(index, {
                      aliases: event.target.value
                        .split(",")
                        .map((item) => item.trim())
                        .filter(Boolean),
                    })
                  }
                  className="rounded-xl border border-mist px-2 py-1"
                />
              </div>
            ))}
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between">
            <p className="text-sm font-semibold">FAQ used by the agent</p>
            <button
              type="button"
              className="text-sm font-bold text-pine"
              onClick={() => setForm({ ...form, faq: [...form.faq, { question: "", answer: "", keywords: [] }] })}
            >
              Add FAQ
            </button>
          </div>
          <div className="mt-2 space-y-3">
            {form.faq.map((item, index) => (
              <div key={`faq-${index}`} className="space-y-2 rounded-xl bg-porcelain p-3">
                <input
                  value={item.question}
                  placeholder="Question"
                  onChange={(event) => updateFaq(index, { question: event.target.value })}
                  className="w-full rounded-xl border border-mist px-2 py-1"
                />
                <textarea
                  value={item.answer}
                  placeholder="Answer"
                  onChange={(event) => updateFaq(index, { answer: event.target.value })}
                  className="w-full rounded-xl border border-mist px-2 py-1"
                  rows={2}
                />
                <input
                  value={(item.keywords || []).join(", ")}
                  placeholder="Keywords, comma separated"
                  onChange={(event) =>
                    updateFaq(index, {
                      keywords: event.target.value
                        .split(",")
                        .map((part) => part.trim())
                        .filter(Boolean),
                    })
                  }
                  className="w-full rounded-xl border border-mist px-2 py-1"
                />
              </div>
            ))}
          </div>
        </div>

        <label className="block text-sm font-semibold">
          Missed-call greeting
          <textarea
            value={form.greeting_template}
            onChange={(event) => setForm({ ...form, greeting_template: event.target.value })}
            rows={4}
            className="mt-1 w-full rounded-xl border border-mist px-3 py-2"
          />
        </label>
        <p className="text-xs text-ink/70">
          Placeholders: {"{clinic_name}"}, {"{city}"}, {"{name}"}, {"{phone}"}. If the caller name is unknown, {"{name}"} is removed cleanly.
        </p>
        <button type="submit" className="rounded-xl bg-pine px-4 py-3 font-extrabold text-paper">
          Save settings
        </button>
        {saved ? <p className="text-sm text-pine">{saved}</p> : null}
        {saveError ? <p className="text-sm text-clay">{saveError}</p> : null}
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
            <li>
              Expose this machine with ngrok, for example `ngrok http 3000`, then use the https URL Twilio can reach. Localhost URLs are not public.
            </li>
            <li>Point the voice status callback or missed-call flow at `/api/webhooks/missed-call`. Missed statuses are no-answer, busy, and failed.</li>
            <li>Point the SMS or WhatsApp incoming webhook at `/api/webhooks/incoming-reply`.</li>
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
        </div>
        <div className="rounded-2xl bg-paper p-4 shadow-panel">
          <h2 className="text-xl font-extrabold">Reset demo data</h2>
          <p className="mt-2 text-sm text-ink/75">
            This reseeds SmileCare sample leads, bookings, FAQ, and the clinic profile. It does not delete `.env`.
          </p>
          {!confirmReset ? (
            <button type="button" onClick={() => setConfirmReset(true)} className="mt-3 rounded-xl bg-clay px-4 py-2 text-sm font-bold text-paper">
              Reset demo data
            </button>
          ) : (
            <div className="mt-3 flex gap-2">
              <button
                type="button"
                className="rounded-xl bg-clay px-4 py-2 text-sm font-bold text-paper"
                onClick={() => {
                  setSaveError(null);
                  void api
                    .resetDemo()
                    .then(async () => {
                      setConfirmReset(false);
                      setSaved("Demo data restored.");
                      await onReset();
                      const next = await api.settings();
                      setForm(next);
                    })
                    .catch((err: unknown) => {
                      setSaveError(err instanceof Error ? err.message : "Could not reset demo data");
                    });
                }}
              >
                Confirm reset
              </button>
              <button type="button" className="rounded-xl bg-mist px-4 py-2 text-sm font-bold" onClick={() => setConfirmReset(false)}>
                Keep current data
              </button>
            </div>
          )}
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
