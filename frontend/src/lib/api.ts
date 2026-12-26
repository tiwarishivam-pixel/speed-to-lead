export type Lead = {
  id: number;
  phone: string;
  name: string | null;
  channel: string;
  status: "Contacted" | "Qualified" | "Booked" | string;
  service_needed: string | null;
  booking_time: string | null;
  created_at: string;
  updated_at: string;
  first_response_at?: string | null;
  offered_slots?: Slot[];
};

export type Message = {
  id: number;
  lead_id: number;
  role: string;
  content: string;
  timestamp: string;
  graph_trace?: TraceStep[] | null;
};

export type TraceStep = {
  node: string;
  detail: string;
  tools?: { name: string; args?: unknown; result?: unknown }[];
};

export type Slot = {
  slot_time: string;
  label: string;
  date: string;
  time: string;
};

export type Booking = {
  id: number;
  lead_id: number;
  slot_time: string;
  service: string | null;
  notes: string | null;
  phone?: string;
  name?: string | null;
  channel?: string;
  status?: string;
};

export type FaqItem = {
  question: string;
  answer: string;
  keywords?: string[];
};

export type ServiceItem = {
  name: string;
  price_inr: number;
  duration_min: number;
  aliases?: string[];
};

export type Business = {
  clinic_name: string;
  city: string;
  timezone: string;
  phone: string;
  address: string;
  hours: Record<string, { open: string; close: string } | null>;
  services: ServiceItem[];
  faq: FaqItem[];
  greeting_template: string;
  slot_minutes: number;
};

export type Integrations = {
  demo_mode: boolean;
  anthropic: { configured: boolean; model: string | null; label: string };
  twilio: { configured: boolean; sms: boolean; whatsapp: boolean; label: string };
  google_calendar: { configured: boolean; label: string };
};

export type Kpis = {
  total_missed_calls: number;
  qualified: number;
  booked: number;
  avg_response_seconds: number;
  avg_response_label?: string;
};

export type Delivery = {
  sent?: boolean;
  mode?: string;
  detail?: string;
  reason?: string;
  error?: unknown;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!response.ok) {
    let detail = `Request failed: ${response.status}`;
    try {
      const payload = await response.json();
      detail = payload.detail || payload.error || JSON.stringify(payload);
    } catch {
      const text = await response.text();
      if (text) detail = text;
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export const api = {
  integrations: () => request<Integrations>("/api/integrations"),
  settings: () => request<Business>("/api/settings"),
  saveSettings: (body: Partial<Business>) =>
    request<Business>("/api/settings", { method: "PUT", body: JSON.stringify(body) }),
  leads: (params?: { status?: string; channel?: string; q?: string }) => {
    const search = new URLSearchParams();
    if (params?.status) search.set("status", params.status);
    if (params?.channel) search.set("channel", params.channel);
    if (params?.q) search.set("q", params.q);
    const suffix = search.toString() ? `?${search}` : "";
    return request<{ leads: Lead[]; kpis: Kpis }>(`/api/leads${suffix}`);
  },
  lead: (id: number) =>
    request<{ lead: Lead; transcript: Message[]; latest_trace?: TraceStep[] | null }>(`/api/leads/${id}`),
  lookup: (phone: string) =>
    request<{ lead: Lead | null; transcript: Message[]; latest_trace?: TraceStep[] | null }>(
      `/api/leads/lookup?phone=${encodeURIComponent(phone)}`,
    ),
  bookings: () => request<{ bookings: Booking[] }>("/api/bookings"),
  slots: () => request<{ source: string; slots: Slot[] }>("/api/slots"),
  missedCall: (phone: string, channel: string, name?: string) =>
    request<{ lead: Lead; reply: string; message: Message; delivery: Delivery; transcript: Message[] }>(
      "/api/webhooks/missed-call",
      {
        method: "POST",
        body: JSON.stringify({
          From: channel === "whatsapp" ? `whatsapp:${phone}` : phone,
          phone,
          channel,
          name,
          CallStatus: "no-answer",
          DialCallStatus: "no-answer",
        }),
      },
    ),
  sendMessage: (phone: string, body: string, channel: string) =>
    request<{
      lead: Lead;
      reply: string;
      trace: TraceStep[];
      transcript: Message[];
      booking: Booking | null;
      extracted: Record<string, unknown>;
      mode: string;
      delivery: Delivery;
      slots: Slot[];
    }>("/api/webhooks/incoming-reply", {
      method: "POST",
      body: JSON.stringify({
        From: channel === "whatsapp" ? `whatsapp:${phone}` : phone,
        phone,
        Body: body,
        channel,
      }),
    }),
  resetDemo: () =>
    request<{ ok: boolean }>("/api/demo/reset", {
      method: "POST",
      body: JSON.stringify({ confirm: true }),
    }),
};
