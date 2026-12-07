"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { OperatorAuthBanner } from "@/components/workbench/OperatorAuthBanner";
import {
  CaseOutput,
  STATUS_COLORS,
  WhatsAppTemplateInfo,
  fetchCases,
  fetchWaTemplates,
  fmtInr,
  resetDemo,
  runFixture,
  simulateWhatsApp,
  updateWaTemplateStatus,
} from "@/lib/api";

const TABS = ["ALL", "PENDING_APPROVAL", "NEEDS_INFO", "HELD", "EXPLAINED", "PAID"] as const;

const FIXTURES = [
  { id: "c1", label: "C1: Clean Draft (Ramesh)" },
  { id: "c2", label: "C2: Messy + Moisture Cut" },
  { id: "c3", label: "C3: Smudged Weight ASK" },
  { id: "c4", label: "C4: High Moisture HOLD" },
  { id: "c5", label: "C5: Hinglish EXPLAIN" },
] as const;

export default function QueuePage() {
  const [activeTab, setActiveTab] = useState<(typeof TABS)[number]>("ALL");
  const [cases, setCases] = useState<CaseOutput[]>([]);
  const [templates, setTemplates] = useState<WhatsAppTemplateInfo[]>([]);
  const [waOpen, setWaOpen] = useState(false);
  const [waPhone, setWaPhone] = useState("9826012345");
  const [waText, setWaText] = useState("मुझे बीस हज़ार रुपये पेशगी चाहिए");
  const [waFixture, setWaFixture] = useState("");
  const [waStatusNote, setWaStatusNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [busyFixture, setBusyFixture] = useState<string | null>(null);
  const [lastCreated, setLastCreated] = useState<CaseOutput | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await fetchCases(activeTab);
      setCases(data);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load queue");
    } finally {
      setLoading(false);
    }
  }, [activeTab]);

  useEffect(() => {
    let active = true;
    const poll = async () => {
      try {
        const data = await fetchCases(activeTab);
        if (!active) return;
        setCases(data);
        setError(null);
      } catch (err) {
        if (active) setError(err instanceof Error ? err.message : "Failed to load queue");
      } finally {
        if (active) setLoading(false);
      }
    };
    void poll();
    fetchWaTemplates().then((t) => active && setTemplates(t)).catch(() => {});
    const timer = setInterval(() => void poll(), 3000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [activeTab]);

  const handleSimulateWa = async () => {
    setBusyFixture("wa-sim");
    setError(null);
    setWaStatusNote(null);
    try {
      const res = await simulateWhatsApp({
        from_phone: waPhone.trim(),
        text: waText.trim() || undefined,
        fixture_id: waFixture || undefined,
      });
      if (res.processed.length > 0) {
        const first = res.processed[0];
        setWaStatusNote(`Webhook queued ${first.case_id} (${first.status}) via ${first.message_id}`);
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "WhatsApp simulate failed");
    } finally {
      setBusyFixture(null);
    }
  };

  const handleToggleTemplate = async (kind: string, status: "APPROVED" | "PENDING" | "REJECTED") => {
    try {
      await updateWaTemplateStatus(kind, status, `Updated from console (${status})`);
      setTemplates(await fetchWaTemplates());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Template toggle failed");
    }
  };

  const handleFixture = async (fid: string) => {
    setBusyFixture(fid);
    setError(null);
    try {
      const created = await runFixture(fid);
      setLastCreated(created);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fixture trigger failed");
    } finally {
      setBusyFixture(null);
    }
  };

  const handleReset = async () => {
    setBusyFixture("reset");
    setError(null);
    try {
      await resetDemo();
      setLastCreated(null);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reset failed");
    } finally {
      setBusyFixture(null);
    }
  };

  const handleAuthChange = useCallback(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <OperatorAuthBanner onAuthChange={handleAuthChange} />
      <section aria-label="Demo fixture triggers" className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-sm font-semibold text-zinc-900">Run Demo Fixture (C1–C5)</h1>
            <p className="text-xs text-zinc-600">
              Approve C1 in the workbench before running C5 to verify multi-lot EXPLAIN recomputation.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {FIXTURES.map((fx) => (
              <button
                key={fx.id}
                type="button"
                onClick={() => handleFixture(fx.id)}
                disabled={busyFixture !== null}
                className="cursor-pointer rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 text-xs font-medium text-amber-950 transition hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-amber-800 disabled:opacity-50"
              >
                {busyFixture === fx.id ? "Running..." : fx.label}
              </button>
            ))}
            <button
              type="button"
              onClick={handleReset}
              disabled={busyFixture !== null}
              className="cursor-pointer rounded-lg border border-zinc-300 bg-zinc-50 px-3 py-1.5 text-xs font-medium text-zinc-800 transition hover:bg-zinc-100 focus-visible:outline-2 focus-visible:outline-zinc-700 disabled:opacity-50"
            >
              {busyFixture === "reset" ? "Resetting..." : "Reset Demo DB"}
            </button>
          </div>
        </div>
      </section>

      <section aria-label="WhatsApp Cloud simulator and template approvals" className="rounded-xl border border-[var(--border)] bg-white p-4 shadow-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-zinc-900">WhatsApp Cloud Transport &amp; Template Approvals</h2>
            <p className="text-xs text-zinc-600">
              Send simulated Meta Cloud webhook payloads or toggle template approval state to verify fail-closed delivery gating.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setWaOpen((v) => !v)}
            className="cursor-pointer rounded-lg border border-zinc-300 bg-zinc-50 px-3 py-1.5 text-xs font-medium text-zinc-800 hover:bg-zinc-100"
          >
            {waOpen ? "Hide WhatsApp Panel" : "Open WhatsApp Panel"}
          </button>
        </div>

        {waOpen && (
          <div className="mt-4 space-y-4 border-t border-zinc-200 pt-4">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-4">
              <input
                type="text"
                aria-label="WhatsApp sender phone"
                value={waPhone}
                onChange={(e) => setWaPhone(e.target.value)}
                placeholder="Sender phone"
                className="rounded-lg border border-zinc-300 px-3 py-1.5 font-mono text-xs text-zinc-900"
              />
              <input
                type="text"
                aria-label="WhatsApp message text"
                value={waText}
                onChange={(e) => setWaText(e.target.value)}
                placeholder="Hindi/Hinglish text..."
                className="rounded-lg border border-zinc-300 px-3 py-1.5 text-xs text-zinc-900 sm:col-span-2"
              />
              <div className="flex gap-2">
                <select
                  aria-label="Optional media fixture"
                  value={waFixture}
                  onChange={(e) => setWaFixture(e.target.value)}
                  className="rounded-lg border border-zinc-300 px-2 py-1.5 text-xs text-zinc-900"
                >
                  <option value="">Text only</option>
                  <option value="c1">Fixture c1 media</option>
                  <option value="c2">Fixture c2 media</option>
                  <option value="c3">Fixture c3 media</option>
                  <option value="c4">Fixture c4 media</option>
                </select>
                <button
                  type="button"
                  onClick={handleSimulateWa}
                  disabled={busyFixture !== null || !waPhone.trim()}
                  className="cursor-pointer rounded-lg bg-emerald-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
                >
                  Send Webhook
                </button>
              </div>
            </div>

            {waStatusNote && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-900">
                {waStatusNote}
              </div>
            )}

            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {templates.slice(0, 8).map((tpl) => (
                <div key={tpl.kind} className="flex items-center justify-between gap-2 rounded-lg border border-zinc-200 bg-zinc-50 px-2.5 py-2 text-[11px]">
                  <div className="min-w-0">
                    <div className="truncate font-mono font-semibold text-zinc-800">{tpl.kind}</div>
                    <div className="truncate text-zinc-600">{tpl.template_name}</div>
                  </div>
                  <select
                    aria-label={`Approval status for ${tpl.kind}`}
                    value={tpl.approval_status}
                    onChange={(e) =>
                      handleToggleTemplate(tpl.kind, e.target.value as "APPROVED" | "PENDING" | "REJECTED")
                    }
                    className={`rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                      tpl.approval_status === "APPROVED"
                        ? "border-emerald-300 bg-emerald-50 text-emerald-900"
                        : tpl.approval_status === "PENDING"
                        ? "border-amber-300 bg-amber-50 text-amber-900"
                        : "border-rose-300 bg-rose-50 text-rose-900"
                    }`}
                  >
                    <option value="APPROVED">APPROVED</option>
                    <option value="PENDING">PENDING</option>
                    <option value="REJECTED">REJECTED</option>
                  </select>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {error && (
        <div role="alert" className="rounded-lg border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-900">
          {error}
        </div>
      )}

      {lastCreated && (
        <div
          aria-live="polite"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-950"
        >
          <span>
            Processed <strong className="font-mono">{lastCreated.case_id}</strong> ({lastCreated.status}
            {lastCreated.decision ? ` · ${lastCreated.decision.message_kind}` : ""})
          </span>
          <Link
            href={`/case/${lastCreated.case_id}`}
            className="rounded-md bg-emerald-800 px-3 py-1 font-semibold text-white hover:bg-emerald-900"
          >
            Open Workbench →
          </Link>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div
          role="tablist"
          aria-label="Filter cases by status"
          className="flex flex-wrap gap-1.5 rounded-lg border border-[var(--border)] bg-white p-1"
        >
          {TABS.map((tab) => {
            const active = activeTab === tab;
            return (
              <button
                key={tab}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setActiveTab(tab)}
                className={`cursor-pointer rounded-md px-3 py-1.5 text-xs font-medium transition focus-visible:outline-2 focus-visible:outline-zinc-900 ${
                  active ? "bg-zinc-900 text-white" : "text-zinc-700 hover:bg-zinc-100"
                }`}
              >
                {tab}
              </button>
            );
          })}
        </div>
        <span className="text-xs text-zinc-600">Auto-polling every 3s · {cases.length} cases</span>
      </div>

      <div className="overflow-x-auto rounded-xl border border-[var(--border)] bg-white shadow-xs">
        <table className="min-w-full divide-y divide-zinc-200 text-left text-sm">
          <thead className="bg-zinc-50 text-xs font-semibold uppercase tracking-wide text-zinc-600">
            <tr>
              <th scope="col" className="px-4 py-3">Slip No. / Case</th>
              <th scope="col" className="px-4 py-3">Farmer</th>
              <th scope="col" className="px-4 py-3">Variety</th>
              <th scope="col" className="px-4 py-3 text-right">Net Payable</th>
              <th scope="col" className="px-4 py-3">Decision / Status</th>
              <th scope="col" className="px-4 py-3 text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100">
            {loading && cases.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-zinc-600">
                  Loading settlement queue...
                </td>
              </tr>
            ) : cases.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-10 text-center text-zinc-600">
                  No cases in this filter. Trigger a C1–C5 fixture above or POST to <code className="font-mono">/cases</code>.
                </td>
              </tr>
            ) : (
              cases.map((c) => {
                const slipNo = c.slip?.slip_no || c.case_id;
                const farmerLabel = c.farmer?.candidates?.[0]?.label || c.sender_phone;
                const varietyLabel =
                  c.variety?.candidates?.[0]?.label || c.slip?.commodity_text || "—";
                const netPayable = c.settlement ? fmtInr(c.settlement.net_payable) : "—";
                return (
                  <tr key={c.case_id} className="transition hover:bg-amber-50/40">
                    <td className="px-4 py-3">
                      <div className="font-medium text-zinc-900">{slipNo}</div>
                      <div className="font-mono text-xs text-zinc-600">{c.case_id}</div>
                    </td>
                    <td className="px-4 py-3">
                      <div className="text-zinc-900">{farmerLabel}</div>
                      <div className="text-xs text-zinc-600">{c.sender_phone}</div>
                    </td>
                    <td className="px-4 py-3 text-zinc-800">{varietyLabel}</td>
                    <td className="font-mono-num px-4 py-3 text-right font-semibold text-zinc-900">
                      {netPayable}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${STATUS_COLORS[c.status]}`}
                      >
                        {c.status}
                      </span>
                      {c.decision && (
                        <div className="mt-1 text-xs text-zinc-600">{c.decision.message_kind}</div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <Link
                        href={`/case/${c.case_id}`}
                        className="inline-flex items-center rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-xs font-medium text-zinc-900 hover:bg-zinc-50"
                      >
                        Inspect →
                      </Link>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
