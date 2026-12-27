export const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers || {}),
    },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore non-json
    }
    throw new ApiError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

export interface OverviewMetrics {
  total_ndr_events: number;
  eligible_shipments: number;
  customers_contacted: number;
  active_conversations: number;
  resolved_conversations: number;
  rescued_shipments: number;
  rto_confirmed: number;
  pending_tms_writes: number;
  human_handoffs: number;
  contact_rate_pct: number;
  resolution_rate_pct: number;
  rescue_rate_pct: number;
  reattempt_success_pct: number | null;
  avg_time_to_resolve_min: number | null;
  median_time_to_resolve_min: number | null;
  assumed_rto_cost_inr: number;
  estimated_rto_cost_avoided_inr: number;
  estimated_cost_per_rescued_inr: number | null;
  cod_value_at_risk_inr: number;
}

export interface NDRRow {
  shipment_id: string;
  awb: string;
  customer_name: string;
  customer_phone_masked: string | null;
  brand_id: string | null;
  brand: string;
  city: string | null;
  pincode: string | null;
  cod_amount: number | null;
  payment_mode: string;
  ndr_reason: string;
  language: string;
  conversation_id: string | null;
  conversation_status: string;
  current_state: string;
  human_takeover: boolean;
  opt_out: boolean;
  outcome: string | null;
  tms_sync_status: string;
  assigned_agent_id: string | null;
  last_activity: string;
}

export interface ConversationSummary {
  id: string;
  shipment_id: string;
  awb: string;
  customer_name: string;
  brand: string;
  ndr_reason: string;
  language: string;
  status: string;
  current_state: string;
  human_takeover: boolean;
  opt_out: boolean;
  unread_count: number;
  assigned_agent_id: string | null;
  last_message_preview: string;
  last_message_at: string;
  started_at: string;
  closed_at: string | null;
}

export interface ConversationDetail extends ConversationSummary {
  reminder_sent_at: string | null;
  shipment: {
    id: string;
    awb: string;
    brand: string;
    customer_name: string;
    customer_phone_masked: string | null;
    address: Record<string, string>;
    city: string | null;
    pincode: string | null;
    payment_mode: string;
    cod_amount: number | null;
    product_summary: string | null;
    shipment_status: string;
    ndr_reason: string;
  } | null;
  messages: Array<{
    id: string;
    sender_type: "customer" | "ai" | "human" | "system";
    message_text: string;
    detected_language: string | null;
    intent: string | null;
    delivery_status: string;
    created_at: string;
  }>;
  outcomes: Array<{
    id: string;
    outcome_type: string;
    structured_payload: Record<string, unknown>;
    customer_confirmed: boolean;
    validation_status: string;
    tms_sync_status: string;
    confidence: number;
    created_at: string;
  }>;
  tms_operations: Array<{
    id: string;
    operation_type: string;
    idempotency_key: string;
    status: string;
    attempts: number;
    last_error: string | null;
    created_at: string;
    completed_at: string | null;
  }>;
  timeline: Array<{
    id: string;
    event_type: string;
    description: string;
    verification_tier: string;
    actor: string;
    metadata: Record<string, unknown>;
    timestamp: string;
  }>;
}

export interface AnalyticsData {
  ndr_by_reason: Array<{ reason: string; total: number; rescued: number; rescue_rate_pct: number }>;
  resolution_by_language: Array<{ language: string; total: number; resolved: number; resolution_rate_pct: number }>;
  daily_volume: Array<{ date: string; ndrs: number; conversations: number; rescued: number; rto: number }>;
  action_breakdown: Array<{ outcome: string; count: number }>;
  by_brand: Array<{ brand: string; total: number; rescued: number; rescue_rate_pct: number }>;
  total_rto_confirmed: number;
}

export interface MonitoringData {
  agent_executions: number;
  successful_executions: number;
  failed_or_fallback_executions: number;
  avg_llm_latency_ms: number;
  prompt_tokens: number;
  completion_tokens: number;
  providers: Record<string, number>;
  tms_operations_by_status: Record<string, number>;
  pending_operations: number;
  total_tms_retries: number;
  recent_executions: Array<{
    id: string;
    conversation_id: string | null;
    provider: string;
    model: string;
    language: string | null;
    intent: string | null;
    latency_ms: number;
    tokens: number;
    status: string;
    error: string | null;
    created_at: string;
  }>;
  recent_operations: Array<{
    id: string;
    awb: string;
    operation_type: string;
    idempotency_key: string;
    status: string;
    attempts: number;
    last_error: string | null;
    created_at: string;
    completed_at: string | null;
  }>;
}

export interface BrandItem {
  id: string;
  name: string;
  communication_tone: string;
  supported_languages: string[];
  allowed_actions: string[];
  reminder_delay_minutes: number;
  rto_cost_inr: number;
  escalation_rules: Record<string, unknown>;
  created_at: string;
}

export const api = {
  getOverview: (params?: { start_date?: string; end_date?: string; brand_id?: string }) => {
    const qs = new URLSearchParams();
    if (params?.start_date) qs.set("start_date", params.start_date);
    if (params?.end_date) qs.set("end_date", params.end_date);
    if (params?.brand_id) qs.set("brand_id", params.brand_id);
    const s = qs.toString();
    return request<OverviewMetrics>(`/api/overview${s ? `?${s}` : ""}`);
  },
  getAnalytics: () => request<AnalyticsData>("/api/analytics"),
  getMonitoring: () => request<MonitoringData>("/api/monitoring"),
  getNdrs: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== "" && v !== null) qs.set(k, String(v));
    });
    return request<{ items: NDRRow[]; page: number; per_page: number; total: number; total_pages: number }>(
      `/api/ndrs?${qs.toString()}`
    );
  },
  getShipment: (awb: string) => request<Record<string, unknown>>(`/api/shipments/${encodeURIComponent(awb)}`),
  syncTms: (max_pages = 2) =>
    request<{ pages_fetched: number; events_fetched: number; inserted: number; deduplicated: number }>("/api/tms/sync", {
      method: "POST",
      body: JSON.stringify({ max_pages, status: "open" }),
    }),
  createSandboxNdr: (payload: { reason_code: string; language: string; customer_name: string }) =>
    request<{ awb: string; conversation_id: string | null }>("/api/tms/sandbox-ndr", {
      method: "POST",
      body: JSON.stringify({ ...payload, start_conversation: true }),
    }),
  getConversations: (params?: { status?: string; language?: string; search?: string }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.language) qs.set("language", params.language);
    if (params?.search) qs.set("search", params.search);
    const s = qs.toString();
    return request<{ items: ConversationSummary[]; total: number }>(`/api/conversations${s ? `?${s}` : ""}`);
  },
  openConversation: (awb: string) =>
    request<ConversationDetail>("/api/conversations", { method: "POST", body: JSON.stringify({ awb }) }),
  getConversation: (id: string) => request<ConversationDetail>(`/api/conversations/${id}`),
  takeover: (id: string, agent_name = "Gurugram Ops Lead") =>
    request<ConversationDetail>(`/api/conversations/${id}/takeover`, {
      method: "POST",
      body: JSON.stringify({ agent_id: "ops-lead", agent_name }),
    }),
  resume: (id: string) =>
    request<ConversationDetail>(`/api/conversations/${id}/resume`, { method: "POST" }),
  sendManualReply: (id: string, text: string) =>
    request<ConversationDetail>(`/api/conversations/${id}/reply`, {
      method: "POST",
      body: JSON.stringify({ text, operator_name: "Gurugram Ops Lead" }),
    }),
  closeConversation: (id: string) =>
    request<ConversationDetail>(`/api/conversations/${id}/close`, { method: "POST" }),
  getBrands: () => request<{ items: BrandItem[] }>("/api/brands"),
  updateBrand: (id: string, patch: Partial<BrandItem>) =>
    request<BrandItem>(`/api/brands/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  getPublicChat: (id: string) =>
    request<{
      conversation_id: string;
      brand: string;
      awb: string;
      customer_name: string;
      ndr_reason: string;
      language: string;
      status: string;
      current_state: string;
      opt_out: boolean;
      human_takeover: boolean;
      messages: Array<{ id: string; sender_type: string; message_text: string; delivery_status: string; created_at: string }>;
    }>(`/api/chat/${id}`),
  sendPublicChatMessage: (id: string, text: string) =>
    request<{ replies: Array<{ text: string }>; status: string; opt_out: boolean; human_takeover: boolean }>(
      `/api/chat/${id}/messages`,
      { method: "POST", body: JSON.stringify({ text }) }
    ),
};
