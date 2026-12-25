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

export type Business = {
  clinic_name: string;
  city: string;
  timezone: string;
  phone: string;
  address: string;
  hours: Record<string, { open: string; close: string } | null>;
  services: { name: string; price_inr: number; duration_min: number; aliases?: string[] }[];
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
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Request failed: ${response.status}`);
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
  lead: (id: number) => request<{ lead: Lead; transcript: Message[] }>(`/api/leads/${id}`),
  bookings: () => request<{ bookings: Booking[] }>("/api/bookings"),
  slots: () => request<{ source: string; slots: Slot[] }>("/api/slots"),
  missedCall: (phone: string, channel: string, name?: string) =>
    request<{ lead: Lead; reply: string; message: Message }>("/api/simulate/missed-call", {
      method: "POST",
      body: JSON.stringify({ phone, channel, name }),
    }),
  sendMessage: (phone: string, body: string, channel: string) =>
    request<{
      lead: Lead;
      reply: string;
      trace: TraceStep[];
      transcript: Message[];
      booking: Booking | null;
      extracted: Record<string, unknown>;
      mode: string;
    }>("/api/simulate/message", {
      method: "POST",
      body: JSON.stringify({ phone, body, channel }),
    }),
};
