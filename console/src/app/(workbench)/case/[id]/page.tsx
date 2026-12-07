"use client";

import Image from "next/image";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  CaseDetailResponse,
  Match,
  STATUS_COLORS,
  VarietyOption,
  approveCase,
  exportCsvUrl,
  fetchCaseDetail,
  fetchVarieties,
  fmtInr,
  issueAdvance,
  rejectCase,
  replyToCase,
  resolveCase,
  slipProxyUrl,
} from "@/lib/api";

function CandidateBars({ title, match }: { title: string; match: Match | null }) {
  if (!match) return null;
  const outcomeTone =
    match.outcome === "accepted"
      ? "bg-emerald-50 text-emerald-900 border-emerald-200"
      : match.outcome === "ambiguous"
      ? "bg-amber-50 text-amber-900 border-amber-200"
      : "bg-rose-50 text-rose-900 border-rose-200";

  return (
    <div className="rounded-lg border border-zinc-200 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-zinc-700">{title}</span>
        <div className="flex items-center gap-1.5">
          <span className="rounded bg-zinc-100 px-1.5 py-0.5 font-mono text-[11px] text-zinc-700">
            {match.method}
          </span>
          <span className={`rounded border px-2 py-0.5 text-[11px] font-medium ${outcomeTone}`}>
            {match.outcome}
          </span>
        </div>
      </div>
      {match.candidates.length === 0 ? (
        <p className="text-xs text-zinc-600">No candidates matched.</p>
      ) : (
        <div className="space-y-2">
          {match.candidates.slice(0, 3).map((cand, idx) => {
            const score = cand.rerank ?? cand.dense;
            const pct = Math.max(0, Math.min(100, Math.round(score * 100)));
            return (
              <div key={cand.id} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className={idx === 0 ? "font-medium text-zinc-900" : "text-zinc-700"}>
                    {cand.id} · {cand.label}
                  </span>
                  <span className="font-mono text-[11px] text-zinc-600">
                    dense {cand.dense.toFixed(2)}
                    {cand.rerank !== null ? ` · rerank ${cand.rerank.toFixed(2)}` : ""}
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100">
                  <div
                    className={`h-full rounded-full ${
                      idx === 0 && match.outcome === "accepted" ? "bg-emerald-600" : "bg-amber-500"
                    }`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default function CaseWorkbenchPage() {
  const params = useParams<{ id: string }>();
  const caseId = params.id;

  const [detail, setDetail] = useState<CaseDetailResponse | null>(null);
  const [varieties, setVarieties] = useState<VarietyOption[]>([]);
  const [note, setNote] = useState("");
  const [replyText, setReplyText] = useState("");
  const [overrideNetKg, setOverrideNetKg] = useState("");
  const [overrideVariety, setOverrideVariety] = useState("");
  const [overrideMoisture, setOverrideMoisture] = useState("");
  const [overridePartialRecovery, setOverridePartialRecovery] = useState("");
  const [copiedSmsIdx, setCopiedSmsIdx] = useState<number | null>(null);
  const [advanceAmount, setAdvanceAmount] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await fetchCaseDetail(caseId);
      setDetail(data);
      setError(null);
      if (data.case.resolved_overrides?.net_kg) {
        setOverrideNetKg((prev) => prev || String(data.case.resolved_overrides?.net_kg ?? ""));
      } else if (data.case.slip) {
        const s = data.case.slip;
        setOverrideNetKg((prev) =>
          prev || String(s.gross_kg && s.tare_kg ? s.gross_kg - s.tare_kg : s.net_kg ?? "")
        );
      }
      if (data.case.resolved_overrides?.moisture_pct) {
        setOverrideMoisture((prev) => prev || (data.case.resolved_overrides?.moisture_pct ?? ""));
      } else if (data.case.slip) {
        setOverrideMoisture((prev) => prev || (data.case.slip?.moisture_pct ?? ""));
      }
      if (data.case.resolved_overrides?.variety_code) {
        setOverrideVariety((prev) => prev || data.case.resolved_overrides?.variety_code || "");
      } else if (data.case.variety?.chosen_id) {
        setOverrideVariety((prev) => prev || data.case.variety?.chosen_id || "");
      }
      if (data.case.voice?.advance_claimed) {
        setAdvanceAmount((prev) => prev || data.case.voice?.advance_claimed || "");
      }
      if (data.case.resolved_overrides?.partial_recovery_inr) {
        setOverridePartialRecovery((prev) => prev || (data.case.resolved_overrides?.partial_recovery_inr ?? ""));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load case");
    }
  }, [caseId]);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const data = await fetchCaseDetail(caseId);
        if (!active) return;
        setDetail(data);
        setError(null);
        if (data.case.resolved_overrides?.net_kg) {
          setOverrideNetKg((prev) => prev || String(data.case.resolved_overrides?.net_kg ?? ""));
        } else if (data.case.slip) {
          const s = data.case.slip;
          setOverrideNetKg((prev) =>
            prev || String(s.gross_kg && s.tare_kg ? s.gross_kg - s.tare_kg : s.net_kg ?? "")
          );
        }
        if (data.case.resolved_overrides?.moisture_pct) {
          setOverrideMoisture((prev) => prev || (data.case.resolved_overrides?.moisture_pct ?? ""));
        } else if (data.case.slip) {
          setOverrideMoisture((prev) => prev || (data.case.slip?.moisture_pct ?? ""));
        }
        if (data.case.resolved_overrides?.variety_code) {
          setOverrideVariety((prev) => prev || data.case.resolved_overrides?.variety_code || "");
        } else if (data.case.variety?.chosen_id) {
          setOverrideVariety((prev) => prev || data.case.variety?.chosen_id || "");
        }
        if (data.case.voice?.advance_claimed) {
          setAdvanceAmount((prev) => prev || data.case.voice?.advance_claimed || "");
        }
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load case");
      }
    };
    void poll();
    fetchVarieties().then((v) => active && setVarieties(v)).catch(() => {});
    const timer = setInterval(() => void poll(), 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [caseId]);

  const handleApprove = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await approveCase(caseId, note);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approve failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReject = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await rejectCase(caseId, note);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reject failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleResolve = async () => {
    setSubmitting(true);
    setError(null);
    try {
      await resolveCase(caseId, {
        note: note || "Munim verified and resolved exception",
        net_kg: overrideNetKg ? Number(overrideNetKg) : undefined,
        variety_code: overrideVariety || undefined,
        moisture_pct: overrideMoisture || undefined,
        partial_recovery_inr: overridePartialRecovery.trim() || undefined,
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Resolve failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleFarmerReply = async () => {
    if (!replyText.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await replyToCase(caseId, replyText.trim());
      setReplyText("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reply failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleIssueAdvance = async () => {
    if (!advanceAmount.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      await issueAdvance(caseId, {
        amount_inr: advanceAmount.trim(),
        note: note || "Approved farmer advance request",
      });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Issue advance failed");
    } finally {
      setSubmitting(false);
    }
  };

  if (!detail) {
    return (
      <div className="space-y-4">
        <Link href="/console" className="text-xs font-medium text-amber-800 hover:underline">
          ← Back to Queue
        </Link>
        {error ? (
          <div role="alert" className="rounded-lg border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
            {error}
          </div>
        ) : (
          <div className="rounded-xl border border-[var(--border)] bg-white p-8 text-center text-sm text-zinc-600">
            Loading case {caseId}...
          </div>
        )}
      </div>
    );
  }

  const c = detail.case;
  const isAdvanceRequest = c.status === "HELD" && c.decision?.message_kind === "ADVANCE_STATUS";
  const canDecide = c.status === "PENDING_APPROVAL";
  const canResolve = (c.status === "NEEDS_INFO" || c.status === "HELD") && !isAdvanceRequest;
  const imgSrc = slipProxyUrl(c.slip_image_url);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <Link
            href="/console"
            className="rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
          >
            ← Queue
          </Link>
          <div>
            <h1 className="text-lg font-semibold text-zinc-900">{c.slip?.slip_no || c.case_id}</h1>
            <p className="font-mono text-xs text-zinc-600">
              {c.case_id} · Phone {c.sender_phone} · {c.rules_version}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <a
            href={exportCsvUrl(c.case_id)}
            className="rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-50"
          >
            Export Ledger CSV
          </a>
          <span
            className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-semibold ${STATUS_COLORS[c.status]}`}
          >
            {c.status}
          </span>
        </div>
      </div>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* LEFT COLUMN */}
        <div className="space-y-5 lg:col-span-5">
          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <div className="mb-3 flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-zinc-900">Weighbridge Slip (Kanta Parchi)</h2>
              <span className="rounded bg-zinc-100 px-2 py-0.5 font-mono text-[10px] font-medium text-zinc-700">
                RAW OCR (Immutable)
              </span>
            </div>
            {imgSrc ? (
              <Image
                src={imgSrc}
                alt={`Weighbridge slip for ${c.case_id}`}
                width={800}
                height={600}
                unoptimized
                className="h-auto w-full rounded-lg border border-zinc-200 object-contain"
              />
            ) : (
              <div className="flex h-44 items-center justify-center rounded-lg border border-dashed border-zinc-300 bg-zinc-50 text-xs text-zinc-600">
                No slip image attached
              </div>
            )}

            {c.slip && (
              <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-2 border-t border-zinc-100 pt-3 text-xs">
                <div>
                  <dt className="text-zinc-600">Slip No.</dt>
                  <dd className="font-mono font-medium text-zinc-900">{c.slip.slip_no || "—"}</dd>
                </div>
                <div>
                  <dt className="text-zinc-600">Date</dt>
                  <dd className="font-mono font-medium text-zinc-900">{c.slip.date || "—"}</dd>
                </div>
                <div>
                  <dt className="text-zinc-600">Commodity OCR</dt>
                  <dd className="font-medium text-zinc-900">{c.slip.commodity_text || "—"}</dd>
                </div>
                <div>
                  <dt className="text-zinc-600">Vehicle</dt>
                  <dd className="font-mono text-zinc-900">{c.slip.vehicle_no || "—"}</dd>
                </div>
                <div>
                  <dt className="text-zinc-600">Gross / Tare</dt>
                  <dd className="font-mono-num text-zinc-900">
                    {c.slip.gross_kg ?? "—"} / {c.slip.tare_kg ?? "—"} kg
                  </dd>
                </div>
                <div>
                  <dt className="text-zinc-600">Net Wt / Moisture</dt>
                  <dd className="font-mono-num font-semibold text-zinc-900">
                    {c.slip.net_kg ?? "—"} kg · {c.slip.moisture_pct ?? "—"}%
                  </dd>
                </div>
              </dl>
            )}

            {c.resolved_overrides && (
              <div className="mt-3 rounded-lg border border-amber-200 bg-amber-50/60 p-3 text-xs">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <span className="font-semibold text-amber-950">Verified Overrides</span>
                  <span className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-[10px] text-amber-900">
                    {c.resolved_overrides.source} · {c.resolved_overrides.resolved_by}
                  </span>
                </div>
                <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-amber-950">
                  {c.resolved_overrides.net_kg !== null && (
                    <div>
                      <dt className="opacity-75">Override Net Wt</dt>
                      <dd className="font-mono font-semibold">{c.resolved_overrides.net_kg} kg</dd>
                    </div>
                  )}
                  {(c.resolved_overrides.variety_code || c.resolved_overrides.commodity_text) && (
                    <div>
                      <dt className="opacity-75">Override Variety</dt>
                      <dd className="font-mono font-semibold">
                        {c.resolved_overrides.variety_code || c.resolved_overrides.commodity_text}
                      </dd>
                    </div>
                  )}
                  {c.resolved_overrides.moisture_pct !== null && (
                    <div>
                      <dt className="opacity-75">Override Moisture</dt>
                      <dd className="font-mono font-semibold">{c.resolved_overrides.moisture_pct}%</dd>
                    </div>
                  )}
                  {c.resolved_overrides.partial_recovery_inr && (
                    <div>
                      <dt className="opacity-75">Partial Advance Cap</dt>
                      <dd className="font-mono font-semibold">
                        {fmtInr(c.resolved_overrides.partial_recovery_inr)}
                      </dd>
                    </div>
                  )}
                  {c.resolved_overrides.note && (
                    <div className="col-span-2">
                      <dt className="opacity-75">Audit Note</dt>
                      <dd>{c.resolved_overrides.note}</dd>
                    </div>
                  )}
                </dl>
              </div>
            )}
          </section>

          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <h2 className="mb-3 text-sm font-semibold text-zinc-900">Deterministic Gate Checks</h2>
            {c.checks.length === 0 ? (
              <p className="text-xs text-zinc-600">No slip checks recorded.</p>
            ) : (
              <ul className="space-y-2">
                {c.checks.map((chk) => (
                  <li
                    key={chk.id}
                    className={`rounded-lg border px-3 py-2 text-xs ${
                      chk.ok
                        ? "border-emerald-200 bg-emerald-50/70 text-emerald-950"
                        : "border-rose-200 bg-rose-50/80 text-rose-950"
                    }`}
                  >
                    <div className="flex items-center justify-between font-semibold">
                      <span className="font-mono">{chk.id}</span>
                      <span>{chk.ok ? "PASS" : "FAIL"}</span>
                    </div>
                    <p className="mt-0.5 text-[11px] opacity-90">{chk.detail}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        {/* RIGHT COLUMN */}
        <div className="space-y-5 lg:col-span-7">
          {c.voice && (
            <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <h2 className="text-sm font-semibold text-zinc-900">
                  Farmer Input ({c.voice.source === "voice" ? "Whisper ASR" : "Text"})
                </h2>
                <div className="flex gap-1.5 text-xs">
                  <span className="rounded bg-zinc-100 px-2 py-0.5 font-mono text-zinc-800">
                    lang={c.voice.detected_lang}
                  </span>
                  <span className="rounded bg-indigo-50 px-2 py-0.5 font-mono text-indigo-900">
                    intent={c.voice.intent}
                  </span>
                </div>
              </div>
              <p className="rounded-lg bg-zinc-50 p-3 text-sm leading-relaxed text-zinc-900">
                {c.voice.transcript || "—"}
              </p>
            </section>
          )}

          <section className="grid grid-cols-1 gap-4 rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs sm:grid-cols-2">
            <CandidateBars title="Farmer Match" match={c.farmer} />
            <CandidateBars title="Variety Match" match={c.variety} />
          </section>

          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-900">Rule-Tagged Settlement</h2>
              {c.settlement && (
                <span className="font-mono text-xs text-zinc-700">
                  {c.settlement.rate_row_id} @ {fmtInr(c.settlement.rate_per_qtl)}/qtl ·{" "}
                  {c.settlement.net_qtl} qtl
                </span>
              )}
            </div>

            {!c.settlement ? (
              <div className="rounded-lg border border-dashed border-zinc-300 bg-zinc-50 p-4 text-xs text-zinc-700">
                No settlement drafted ({c.decision?.message_kind || c.status}). Zero amounts calculated.
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="min-w-full divide-y divide-zinc-200 text-xs">
                  <thead className="bg-zinc-50 text-zinc-600">
                    <tr>
                      <th scope="col" className="px-3 py-2 text-left">Rule ID</th>
                      <th scope="col" className="px-3 py-2 text-left">Description &amp; Basis</th>
                      <th scope="col" className="px-3 py-2 text-right">Amount</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-100">
                    <tr className="bg-zinc-50/40 font-medium">
                      <td className="px-3 py-2 font-mono text-zinc-800">GROSS</td>
                      <td className="px-3 py-2 text-zinc-900">
                        {c.settlement.net_qtl} qtl × {fmtInr(c.settlement.rate_per_qtl)}
                      </td>
                      <td className="font-mono-num px-3 py-2 text-right text-zinc-900">
                        {fmtInr(c.settlement.gross_value)}
                      </td>
                    </tr>
                    {c.settlement.lines.map((line) => (
                      <tr key={line.rule_id}>
                        <td className="px-3 py-2 font-mono text-[11px] text-zinc-700">{line.rule_id}</td>
                        <td className="px-3 py-2">
                          <div className="font-medium text-zinc-900">{line.label_hi}</div>
                          <div className="text-[11px] text-zinc-600">
                            {line.label_en} · {line.basis}
                          </div>
                        </td>
                        <td
                          className={`font-mono-num px-3 py-2 text-right font-medium ${
                            line.sign === "-"
                              ? "text-rose-800"
                              : line.sign === "info"
                              ? "text-zinc-500"
                              : "text-emerald-800"
                          }`}
                        >
                          {line.sign === "-" ? "-" : line.sign === "info" ? "(info) " : "+"}
                          {fmtInr(line.amount)}
                        </td>
                      </tr>
                    ))}
                    <tr className="bg-amber-50/70 text-sm font-bold">
                      <td className="px-3 py-2.5 font-mono text-amber-950">NET_PAYABLE</td>
                      <td className="px-3 py-2.5 text-amber-950">शुद्ध देय राशि (Net Payable)</td>
                      <td className="font-mono-num px-3 py-2.5 text-right text-amber-950">
                        {fmtInr(c.settlement.net_payable)}
                      </td>
                    </tr>
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <h2 className="mb-3 text-sm font-semibold text-zinc-900">Outbound Messages &amp; Guardrails</h2>
            <div className="space-y-3">
              {c.messages.map((m, idx) => (
                <div key={idx} className="rounded-lg border border-zinc-200 bg-zinc-50/70 p-3">
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-zinc-900 px-2 py-0.5 font-mono text-[11px] text-white">
                        {m.kind}
                      </span>
                      <span className="text-zinc-700">
                        to:{m.to} · lang:{m.lang}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                          m.number_check_ok
                            ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                            : "border-rose-200 bg-rose-50 text-rose-900"
                        }`}
                      >
                        number_check: {m.number_check_ok ? "OK" : "FAIL"}
                      </span>
                      {m.guard && (
                        <span
                          className={`rounded border px-2 py-0.5 text-[11px] font-medium ${
                            m.guard.allow
                              ? "border-emerald-200 bg-emerald-50 text-emerald-900"
                              : "border-rose-200 bg-rose-50 text-rose-900"
                          }`}
                        >
                          Qwen3Guard: {m.guard.verdict}
                        </span>
                      )}
                      <span className="rounded border border-zinc-300 bg-white px-2 py-0.5 font-mono text-[11px] text-zinc-800">
                        {m.state}
                      </span>
                    </div>
                  </div>
                  {(m.delivery_mode && m.delivery_mode !== "none") || m.template_name ? (
                    <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[11px]">
                      {m.delivery_mode && m.delivery_mode !== "none" && (
                        <span
                          className={`rounded border px-1.5 py-0.5 font-mono ${
                            m.delivery_status === "blocked_unapproved" || m.delivery_status === "failed"
                              ? "border-rose-200 bg-rose-50 text-rose-900"
                              : "border-emerald-200 bg-emerald-50 text-emerald-900"
                          }`}
                        >
                          WA {m.delivery_mode}: {m.delivery_status || "sent"}
                        </span>
                      )}
                      {m.template_name && (
                        <span className="rounded border border-zinc-200 bg-white px-1.5 py-0.5 font-mono text-zinc-700">
                          {m.template_name} ({m.template_status || "APPROVED"})
                        </span>
                      )}
                      {m.external_msg_id && (
                        <span className="font-mono text-zinc-500">{m.external_msg_id}</span>
                      )}
                      {m.delivery_error && (
                        <span className="text-rose-800">{m.delivery_error}</span>
                      )}
                    </div>
                  ) : null}
                  <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed text-zinc-900">
                    {m.text}
                  </pre>
                  {(m.sms_fallback_text || m.delivery_status === "blocked_unapproved") && (
                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950">
                      <div className="min-w-0 flex-1">
                        <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-amber-800">
                          SMS / Manual Fallback Ready
                        </span>
                        <p className="mt-0.5 truncate font-mono text-[11px]">
                          {m.sms_fallback_text || `[Hisaab ${c.case_id}] ${m.text}`}
                        </p>
                      </div>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            const txt = m.sms_fallback_text || `[Hisaab ${c.case_id}] ${m.text}`;
                            navigator.clipboard?.writeText(txt).catch(() => {});
                            setCopiedSmsIdx(idx);
                            window.setTimeout(() => setCopiedSmsIdx((curr) => (curr === idx ? null : curr)), 2000);
                          }}
                          className="cursor-pointer rounded border border-amber-400 bg-white px-2.5 py-1 text-[11px] font-medium text-amber-950 hover:bg-amber-100"
                        >
                          {copiedSmsIdx === idx ? "Copied SMS" : "Copy SMS"}
                        </button>
                        <a
                          href={`sms:${encodeURIComponent(c.sender_phone)}?body=${encodeURIComponent(
                            m.sms_fallback_text || `[Hisaab ${c.case_id}] ${m.text}`
                          )}`}
                          className="rounded bg-amber-800 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-amber-900"
                        >
                          Open SMS
                        </a>
                      </div>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* Issue Farmer Advance Action on ADVANCE_STATUS cases */}
          {isAdvanceRequest && (
            <section className="space-y-3 rounded-xl border border-emerald-200 bg-emerald-50/40 p-4 shadow-xs">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">Issue Farmer Advance</h2>
                <p className="text-xs text-zinc-700">
                  Approve a new ledger advance row for this farmer. Future wheat lots will automatically recover principal + 1.5%/mo simple interest.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="adv-amt">
                    Advance Principal (INR)
                  </label>
                  <input
                    id="adv-amt"
                    type="number"
                    min="1"
                    step="0.01"
                    value={advanceAmount}
                    onChange={(e) => setAdvanceAmount(e.target.value)}
                    placeholder="e.g., 20000"
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="adv-note">
                    Audit Note
                  </label>
                  <input
                    id="adv-note"
                    type="text"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Optional disbursement note..."
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                  />
                </div>
                <div className="flex items-end gap-2">
                  <button
                    type="button"
                    onClick={handleIssueAdvance}
                    disabled={submitting || !advanceAmount.trim()}
                    className="flex-1 cursor-pointer rounded-lg bg-emerald-700 px-3 py-2 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                  >
                    Issue Advance
                  </button>
                  <button
                    type="button"
                    onClick={handleReject}
                    disabled={submitting}
                    className="cursor-pointer rounded-lg border border-rose-300 bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-900 hover:bg-rose-100 disabled:opacity-50"
                  >
                    Decline
                  </button>
                </div>
              </div>
            </section>
          )}

          {/* Farmer Reply & Munim Exception Resolution (eliminates NEEDS_INFO/HELD dead ends) */}
          {canResolve && (
            <section className="space-y-4 rounded-xl border border-sky-200 bg-sky-50/40 p-4 shadow-xs">
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">Exception Resolution</h2>
                <p className="text-xs text-zinc-700">
                  Simulate a farmer WhatsApp reply or manually confirm corrected slip fields to recalculate deterministically.
                </p>
              </div>

              {c.status === "NEEDS_INFO" && (
                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    aria-label="Farmer clarification reply"
                    value={replyText}
                    onChange={(e) => setReplyText(e.target.value)}
                    placeholder="Simulate farmer reply (e.g., 4180 or Sharbati FAQ)..."
                    className="flex-1 rounded-lg border border-zinc-300 bg-white px-3 py-2 text-sm text-zinc-900"
                  />
                  <button
                    type="button"
                    onClick={handleFarmerReply}
                    disabled={submitting || !replyText.trim()}
                    className="cursor-pointer rounded-lg bg-sky-800 px-4 py-2 text-xs font-semibold text-white hover:bg-sky-900 disabled:opacity-50"
                  >
                    Send Farmer Reply
                  </button>
                </div>
              )}

              <div className="grid grid-cols-1 gap-3 border-t border-sky-200 pt-3 sm:grid-cols-5">
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="override-net">
                    Verified Net (kg)
                  </label>
                  <input
                    id="override-net"
                    type="number"
                    value={overrideNetKg}
                    onChange={(e) => setOverrideNetKg(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="override-variety">
                    Variety Code
                  </label>
                  <select
                    id="override-variety"
                    value={overrideVariety}
                    onChange={(e) => setOverrideVariety(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 text-xs text-zinc-900"
                  >
                    <option value="">Keep detected</option>
                    {varieties.map((v) => (
                      <option key={v.code} value={v.code}>
                        {v.code} · {v.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="override-moist">
                    Moisture (%)
                  </label>
                  <input
                    id="override-moist"
                    type="text"
                    value={overrideMoisture}
                    onChange={(e) => setOverrideMoisture(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-zinc-700" htmlFor="override-partial-adv">
                    Partial Advance Cap (INR)
                  </label>
                  <input
                    id="override-partial-adv"
                    type="number"
                    min="0"
                    step="0.01"
                    placeholder="Full recovery"
                    value={overridePartialRecovery}
                    onChange={(e) => setOverridePartialRecovery(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-zinc-300 bg-white px-2.5 py-1.5 font-mono text-xs text-zinc-900"
                  />
                </div>
                <div className="flex items-end">
                  <button
                    type="button"
                    onClick={handleResolve}
                    disabled={submitting}
                    className="w-full cursor-pointer rounded-lg bg-amber-800 px-3 py-2 text-xs font-semibold text-white hover:bg-amber-900 disabled:opacity-50"
                  >
                    Resolve &amp; Recalculate
                  </button>
                </div>
              </div>
            </section>
          )}

          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-900">Munim Human-in-the-Loop Gate</h2>
              {c.approval && (
                <span className="font-mono text-xs text-emerald-800">
                  {c.approval.decision.toUpperCase()} by {c.approval.decided_by}
                  {c.approval.tx_id ? ` · ${c.approval.tx_id}` : ""}
                </span>
              )}
            </div>
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
              <input
                type="text"
                aria-label="Munim audit note"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                disabled={(!canDecide && !canResolve) || submitting}
                placeholder="Optional munim audit note..."
                className="flex-1 rounded-lg border border-zinc-300 px-3 py-2 text-sm text-zinc-900 focus:border-amber-700 focus:outline-none disabled:bg-zinc-100"
              />
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={handleApprove}
                  disabled={!canDecide || submitting}
                  className="cursor-pointer rounded-lg bg-emerald-700 px-4 py-2 text-sm font-semibold text-white transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {submitting ? "Processing..." : "Approve & Pay"}
                </button>
                <button
                  type="button"
                  onClick={handleReject}
                  disabled={!canDecide || submitting}
                  className="cursor-pointer rounded-lg border border-rose-300 bg-rose-50 px-4 py-2 text-sm font-semibold text-rose-900 transition hover:bg-rose-100 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Reject
                </button>
              </div>
            </div>
          </section>

          <section className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <h2 className="mb-3 text-sm font-semibold text-zinc-900">Audit Timeline</h2>
            <ol className="space-y-2 text-xs">
              {detail.events.map((ev) => (
                <li key={ev.id} className="flex items-start justify-between gap-3 border-b border-zinc-100 pb-2">
                  <div>
                    <span className="font-mono font-semibold text-zinc-800">{ev.node}</span>
                    <span className="mx-1.5 text-zinc-400">·</span>
                    <span className="font-medium text-amber-900">{ev.kind}</span>
                    <div className="mt-0.5 font-mono text-[11px] text-zinc-600">
                      {JSON.stringify(ev.data)}
                    </div>
                  </div>
                  <span className="shrink-0 font-mono text-[11px] text-zinc-500">
                    {ev.ts.slice(11, 19)}
                  </span>
                </li>
              ))}
            </ol>
          </section>

          <details className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
            <summary className="cursor-pointer text-sm font-semibold text-zinc-900">
              Inspect Persisted CaseOutput JSON
            </summary>
            <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-zinc-950 p-3 font-mono text-[11px] leading-relaxed text-zinc-100">
              {JSON.stringify(c, null, 2)}
            </pre>
          </details>
        </div>
      </div>
    </div>
  );
}
