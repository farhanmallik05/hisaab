export type CaseStatus =
  | "NEW"
  | "NEEDS_INFO"
  | "HELD"
  | "PENDING_APPROVAL"
  | "EXPLAINED"
  | "PAID"
  | "REJECTED"
  | "FAILED";

export interface Candidate {
  id: string;
  label: string;
  dense: number;
  rerank: number | null;
}

export interface Match {
  kind: "variety" | "farmer";
  chosen_id: string | null;
  confidence: number | null;
  method: "phone" | "dense" | "dense+rerank" | "none";
  outcome: "accepted" | "ambiguous" | "no_match";
  candidates: Candidate[];
}

export interface SlipFields {
  slip_no: string | null;
  date: string | null;
  vehicle_no: string | null;
  commodity_text: string | null;
  gross_kg: number | null;
  tare_kg: number | null;
  net_kg: number | null;
  moisture_pct: string | null;
  raw_markdown: string;
}

export interface VoiceFacts {
  transcript: string;
  source: "voice" | "text";
  detected_lang: "hi" | "en";
  intent: string;
  qty_qtl_claimed: string | null;
  advance_claimed: string | null;
  variety_mention: string | null;
  farmer_mention: string | null;
}

export interface Check {
  id: string;
  ok: boolean;
  detail: string;
}

export interface RuleLine {
  rule_id: string;
  label_en: string;
  label_hi: string;
  basis: string;
  amount: string;
  sign: "+" | "-" | "info";
}

export interface Settlement {
  rate_row_id: string;
  rate_per_qtl: string;
  net_qtl: string;
  gross_value: string;
  lines: RuleLine[];
  net_payable: string;
}

export interface Decision {
  action: "DRAFT_SETTLEMENT" | "ASK" | "HOLD" | "EXPLAIN";
  message_kind: string;
  reasons: string[];
  rules_fired: string[];
}

export interface GuardResult {
  model: string;
  verdict: "Safe" | "Unsafe" | "Controversial" | "Unparsed";
  allow: boolean;
  raw: string;
}

export interface Message {
  to: "farmer" | "munim";
  lang: "hi" | "en";
  kind: string;
  text: string;
  requires_approval: boolean;
  number_check_ok: boolean;
  guard: GuardResult | null;
  state: "queued" | "sent" | "blocked";
  external_msg_id?: string | null;
  delivery_mode?: "simulated" | "live" | "none";
  delivery_status?: "pending" | "sent" | "delivered" | "read" | "failed" | "blocked_unapproved";
  template_name?: string | null;
  template_status?: "APPROVED" | "PENDING" | "REJECTED" | "FREEFORM_WINDOW" | null;
  delivery_error?: string | null;
  sms_fallback_text?: string | null;
}

export interface ManualOverride {
  net_kg: number | null;
  gross_kg: number | null;
  tare_kg: number | null;
  commodity_text: string | null;
  variety_code: string | null;
  moisture_pct: string | null;
  farmer_id: string | null;
  partial_recovery_inr?: string | null;
  note: string;
  resolved_by: string;
  source: "farmer_reply" | "munim_override";
  resolved_at: string;
}

export interface ApmcPreset {
  preset_id: string;
  label_en: string;
  label_hi: string;
  crop: string;
  crop_hi: string;
  msp_or_ref_rate_inr: string;
  sample_rate_inr: string;
  moisture_ok_max_pct: string;
  moisture_cut_max_pct: string;
  moisture_cut_pct_per_pct: string;
  commission_pct: string;
  hamali_per_qtl: string;
  tulai_per_qtl: string;
  market_fee_pct: string;
  interest_pct_per_month: string;
  note: string;
}

export interface RulePresetsResponse {
  active_rules_version: string;
  active_crop: string;
  presets: ApmcPreset[];
}

export interface OperatorSessionState {
  auth_required: boolean;
  authenticated: boolean;
  mode: "protected" | "open_demo";
}

export interface WhatsAppTemplateInfo {
  kind: string;
  template_name: string;
  category: string;
  approval_status: "APPROVED" | "PENDING" | "REJECTED";
  reason: string;
  updated_at: string;
}

export interface IssueAdvanceResponse {
  advance_id: string;
  farmer_id: string;
  amount_inr: string;
  date: string;
  case: CaseOutput;
}

export interface ApprovalRecord {
  decision: "approve" | "reject";
  decided_by: string;
  note: string;
  tx_id: string | null;
  ts: string;
}

export interface CaseOutput {
  case_id: string;
  status: CaseStatus;
  sender_phone: string;
  rules_version: string;
  slip_image_url: string | null;
  voice: VoiceFacts | null;
  slip: SlipFields | null;
  resolved_overrides: ManualOverride | null;
  farmer: Match | null;
  variety: Match | null;
  checks: Check[];
  decision: Decision | null;
  settlement: Settlement | null;
  messages: Message[];
  approval: ApprovalRecord | null;
}

export interface CaseEvent {
  id: number;
  case_id: string;
  ts: string;
  node: string;
  kind: string;
  data: Record<string, unknown>;
}

export interface CaseDetailResponse {
  case: CaseOutput;
  events: CaseEvent[];
}

export interface VarietyOption {
  code: string;
  label: string;
  label_hi: string;
}

const BFF_BASE = "/api/hisaab";

export function fmtInr(val: string | number | null | undefined): string {
  if (val === null || val === undefined || val === "") return "—";
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  const neg = num < 0;
  const fixed = Math.abs(num).toFixed(2);
  const [whole, frac] = fixed.split(".");
  let grouped = whole;
  if (whole.length > 3) {
    const last3 = whole.slice(-3);
    let rest = whole.slice(0, -3);
    const parts: string[] = [];
    while (rest.length > 2) {
      parts.unshift(rest.slice(-2));
      rest = rest.slice(0, -2);
    }
    if (rest) parts.unshift(rest);
    grouped = `${parts.join(",")},${last3}`;
  }
  return `${neg ? "-" : ""}₹${grouped}.${frac}`;
}

export function slipProxyUrl(slipImageUrl: string | null): string | null {
  if (!slipImageUrl) return null;
  const clean = slipImageUrl.startsWith("/") ? slipImageUrl : `/${slipImageUrl}`;
  return `${BFF_BASE}${clean}`;
}

export function exportCsvUrl(caseId: string): string {
  return `${BFF_BASE}/cases/${encodeURIComponent(caseId)}/export.csv`;
}

export async function fetchCases(status?: string): Promise<CaseOutput[]> {
  const qs = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${BFF_BASE}/cases${qs}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to fetch cases (${res.status})`);
  return res.json();
}

export async function fetchCaseDetail(caseId: string): Promise<CaseDetailResponse> {
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Failed to fetch case ${caseId} (${res.status})`);
  return res.json();
}

export async function fetchVarieties(): Promise<VarietyOption[]> {
  const res = await fetch(`${BFF_BASE}/varieties`, { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export async function approveCase(caseId: string, note = ""): Promise<CaseOutput> {
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", note }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Approve failed (${res.status})`);
  }
  return res.json();
}

export async function rejectCase(caseId: string, note = ""): Promise<CaseOutput> {
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}/reject`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", note }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reject failed (${res.status})`);
  }
  return res.json();
}

export async function resolveCase(
  caseId: string,
  payload: {
    note?: string;
    net_kg?: number;
    variety_code?: string;
    moisture_pct?: string;
    partial_recovery_inr?: string;
  }
): Promise<CaseOutput> {
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", ...payload }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Resolve failed (${res.status})`);
  }
  return res.json();
}

export async function replyToCase(caseId: string, text: string): Promise<CaseOutput> {
  const form = new FormData();
  form.append("text", text);
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}/reply`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reply failed (${res.status})`);
  }
  return res.json();
}

export async function issueAdvance(
  caseId: string,
  payload: { amount_inr: string; note?: string }
): Promise<IssueAdvanceResponse> {
  const res = await fetch(`${BFF_BASE}/cases/${encodeURIComponent(caseId)}/issue-advance`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", ...payload }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Issue advance failed (${res.status})`);
  }
  return res.json();
}

export async function fetchWaTemplates(): Promise<WhatsAppTemplateInfo[]> {
  const res = await fetch(`${BFF_BASE}/whatsapp/templates`, { cache: "no-store" });
  if (!res.ok) return [];
  return res.json();
}

export async function updateWaTemplateStatus(
  kind: string,
  approval_status: "APPROVED" | "PENDING" | "REJECTED",
  reason = ""
): Promise<WhatsAppTemplateInfo> {
  const res = await fetch(`${BFF_BASE}/whatsapp/templates/${encodeURIComponent(kind)}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ approval_status, reason }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Template update failed (${res.status})`);
  }
  return res.json();
}

export async function simulateWhatsApp(payload: {
  from_phone: string;
  text?: string;
  fixture_id?: string;
}): Promise<{ processed: Array<{ case_id: string; status: string; message_id: string }> }> {
  const res = await fetch(`${BFF_BASE}/whatsapp/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `WhatsApp simulate failed (${res.status})`);
  }
  return res.json();
}

export async function runFixture(fid: string): Promise<CaseOutput> {
  const res = await fetch(`${BFF_BASE}/admin/run-fixture/${encodeURIComponent(fid)}`, {
    method: "POST",
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Fixture ${fid} failed (${res.status})`);
  }
  return res.json();
}

export async function resetDemo(): Promise<void> {
  const res = await fetch(`${BFF_BASE}/admin/reset`, { method: "POST" });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reset failed (${res.status})`);
  }
}

export async function fetchRulePresets(): Promise<RulePresetsResponse | null> {
  const res = await fetch(`${BFF_BASE}/rules/presets`, { cache: "no-store" });
  if (!res.ok) return null;
  return res.json();
}

export async function fetchOperatorSession(): Promise<OperatorSessionState> {
  const res = await fetch("/api/auth/session", { cache: "no-store" });
  if (!res.ok) {
    return { auth_required: false, authenticated: true, mode: "open_demo" };
  }
  return res.json();
}

export async function loginOperator(password: string): Promise<OperatorSessionState> {
  const res = await fetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ password }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Login failed (${res.status})`);
  }
  return res.json();
}

export async function logoutOperator(): Promise<void> {
  await fetch("/api/auth/logout", { method: "POST" });
}

export const STATUS_COLORS: Record<CaseStatus, string> = {
  NEW: "bg-slate-100 text-slate-700 border-slate-300",
  PENDING_APPROVAL: "bg-amber-50 text-amber-800 border-amber-300",
  NEEDS_INFO: "bg-sky-50 text-sky-800 border-sky-300",
  HELD: "bg-rose-50 text-rose-800 border-rose-300",
  EXPLAINED: "bg-indigo-50 text-indigo-800 border-indigo-300",
  PAID: "bg-emerald-50 text-emerald-800 border-emerald-300",
  REJECTED: "bg-zinc-200 text-zinc-700 border-zinc-400",
  FAILED: "bg-red-100 text-red-900 border-red-400",
};
