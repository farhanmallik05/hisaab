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
  chosen_id: string | NoneOrStr;
  confidence: number | null;
  method: "phone" | "dense" | "dense+rerank" | "none";
  outcome: "accepted" | "ambiguous" | "no_match";
  candidates: Candidate[];
}

type NoneOrStr = string | null;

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

export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const MUNIM_TOKEN = process.env.NEXT_PUBLIC_MUNIM_TOKEN || "dev-munim-secret";

function authHeaders(): HeadersInit {
  return {
    Authorization: `Bearer ${MUNIM_TOKEN}`,
  };
}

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

export async function fetchHealth(): Promise<{ status: string; rules_version: string; cache_only: boolean }> {
  const res = await fetch(`${API_URL}/health`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Health check failed: ${res.status}`);
  return res.json();
}

export async function fetchCases(status?: string): Promise<CaseOutput[]> {
  const qs = status && status !== "ALL" ? `?status=${encodeURIComponent(status)}` : "";
  const res = await fetch(`${API_URL}/cases${qs}`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Failed to fetch cases (${res.status})`);
  return res.json();
}

export async function fetchCaseDetail(caseId: string): Promise<CaseDetailResponse> {
  const res = await fetch(`${API_URL}/cases/${encodeURIComponent(caseId)}`, {
    headers: authHeaders(),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Failed to fetch case ${caseId} (${res.status})`);
  return res.json();
}

export async function approveCase(caseId: string, note = ""): Promise<CaseOutput> {
  const res = await fetch(`${API_URL}/cases/${encodeURIComponent(caseId)}/approve`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", note }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Approve failed (${res.status})`);
  }
  return res.json();
}

export async function rejectCase(caseId: string, note = ""): Promise<CaseOutput> {
  const res = await fetch(`${API_URL}/cases/${encodeURIComponent(caseId)}/reject`, {
    method: "POST",
    headers: { ...authHeaders(), "Content-Type": "application/json" },
    body: JSON.stringify({ decided_by: "munim-console", note }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reject failed (${res.status})`);
  }
  return res.json();
}

export async function runFixture(fid: string): Promise<CaseOutput> {
  const res = await fetch(`${API_URL}/admin/run-fixture/${encodeURIComponent(fid)}`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Fixture ${fid} failed (${res.status})`);
  }
  return res.json();
}

export async function resetDemo(): Promise<void> {
  const res = await fetch(`${API_URL}/admin/reset`, {
    method: "POST",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Reset failed (${res.status})`);
  }
}

export async function fetchUploadBlobUrl(slipImageUrl: string): Promise<string> {
  const res = await fetch(`${API_URL}${slipImageUrl}`, {
    headers: authHeaders(),
  });
  if (!res.ok) throw new Error(`Image fetch failed (${res.status})`);
  const blob = await res.blob();
  return URL.createObjectURL(blob);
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
