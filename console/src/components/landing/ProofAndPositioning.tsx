"use client";

import { ArrowUpRight, BarChart3, Building2, Check, Cpu } from "lucide-react";
import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge, Tabs } from "@/components/ui/primitives";
import { fmtInr } from "@/lib/api";
import type { EvalPayload } from "@/lib/demo-fixtures";

type ChartMode = "uplift" | "c1";

const RIVALS = [
  {
    name: "MandiGrow",
    role: "Offline Gate & Weighbridge ERP",
    strength: "Hardware serial weighbridge capture, farmer pattis, 6R/J-Form GST compliance.",
    gap: "Requires structured app/PC entry; cannot process WhatsApp Hindi voice notes or smudged parchi photos with calibrated abstention.",
  },
  {
    name: "CropBiz",
    role: "Cloud Mandi Accounting",
    strength: "Sauda entry, J-Form/I-Form billing, advance recovery, bank payouts.",
    gap: "Relies on clean clerk data entry; lacks OCR-to-arithmetic verification or rule-traceable Hindi dispute Q&A.",
  },
  {
    name: "Marg ERP",
    role: "Desktop SME Billing Incumbent",
    strength: "1M+ SME footprint (₹5,550–₹26,000), commission-agent sale bills, Excel/PDF import.",
    gap: "Legacy desktop workflow with zero voice-first farmer interaction, zero fuzzy variety matching, and zero automated deduction explanations.",
  },
  {
    name: "e-NAM (SFAC)",
    role: "Pan-India Electronic Auction Portal",
    strength: "APMC electronic bidding, assaying, and direct e-payment rail.",
    gap: "Public auction marketplace, not an arhtiya's private advance/interest ledger or WhatsApp dispute assistant.",
  },
];

export function ProofAndPositioning({ evalData }: { evalData: EvalPayload }) {
  const [chartMode, setChartMode] = useState<ChartMode>("uplift");
  const mounted = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false
  );

  const rr = evalData.eval.dense_rerank;
  const dn = evalData.eval.dense_only;

  const upliftChartData = [
    {
      metric: "Variety Top-1 %",
      Dense: Number(((100 * dn.variety_top1_correct) / dn.variety_eval_total).toFixed(1)),
      Reranked: Number(((100 * rr.variety_top1_correct) / rr.variety_eval_total).toFixed(1)),
    },
    {
      metric: "Accepted Prec %",
      Dense: Number(((100 * dn.variety_accepted_correct) / dn.variety_accepted).toFixed(1)),
      Reranked: Number(((100 * rr.variety_accepted_correct) / rr.variety_accepted).toFixed(1)),
    },
    {
      metric: "Draft Exact %",
      Dense: Number(((100 * dn.draft_exact) / dn.draft_total).toFixed(1)),
      Reranked: Number(((100 * rr.draft_exact) / rr.draft_total).toFixed(1)),
    },
  ];

  const c1ChartData = evalData.c1_candidates.map((c) => ({
    metric: c.id,
    Dense: Number((c.dense * 100).toFixed(1)),
    Reranked: Number((c.rerank * 100).toFixed(1)),
  }));

  const chartData = chartMode === "uplift" ? upliftChartData : c1ChartData;

  return (
    <>
      <section
        id="sie-proof"
        className="scroll-mt-20 border-b border-[#1E293B] bg-[#090B10] py-16 sm:py-24"
      >
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#1E293B] pb-6">
            <div>
              <span className="font-mono text-[11px] font-medium uppercase tracking-widest text-[#EAB308]">
                03 · Empirical Proof &amp; Market Wedge
              </span>
              <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
                Ablation Telemetry &amp; ERP Complementarity
              </h2>
            </div>
            <Badge variant="emerald" className="font-mono text-[10px]">
              {evalData.eval.guard.tampered_caught}/{evalData.eval.guard.tampered_total} Number Tamper · {evalData.eval.guard.abusive_blocked}/{evalData.eval.guard.abusive_total} Guard Block
            </Badge>
          </div>

          <div className="mt-8 grid grid-cols-1 gap-8 lg:grid-cols-12">
            {/* LEFT: Recharts Bar Chart + LLM Baseline Proof */}
            <div className="flex flex-col justify-between rounded-2xl border border-[#1E293B] bg-[#11151E] p-5 lg:col-span-6">
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <BarChart3 className="h-4 w-4 text-[#EAB308]" />
                    <h3 className="text-sm font-semibold text-white">
                      bge-m3 vs. bge-m3 + tencent/R3-rerank-0.6b
                    </h3>
                  </div>
                  <Tabs<ChartMode>
                    ariaLabel="Select SIE benchmark chart view"
                    value={chartMode}
                    onChange={setChartMode}
                    items={[
                      { id: "uplift", label: "70-Lot Test Uplift" },
                      { id: "c1", label: "C1 Candidates" },
                    ]}
                  />
                </div>
                <p className="mt-2 text-xs text-slate-400">
                  {chartMode === "uplift"
                    ? `Measured on the held-out ${rr.n_lots}-lot synthetic test split (R3-rerank-0.6b runs live on SIE Serverless where bge-reranker-v2-m3 returned 404).`
                    : 'Live Case C1 ("WHT SHARBATI FAQ") retrieval separation across top-3 catalog matches (%).' }
                </p>

                <div className="mt-5 h-[290px] w-full">
                  {mounted ? (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={chartData} margin={{ top: 10, right: 10, left: -16, bottom: 0 }}>
                        <CartesianGrid stroke="#1E293B" strokeDasharray="3 3" vertical={false} />
                        <XAxis
                          dataKey="metric"
                          tick={{ fill: "#94A3B8", fontSize: 11 }}
                          axisLine={{ stroke: "#1E293B" }}
                          tickLine={false}
                        />
                        <YAxis
                          domain={[0, 100]}
                          tick={{ fill: "#94A3B8", fontSize: 11 }}
                          axisLine={false}
                          tickLine={false}
                        />
                        <Tooltip
                          cursor={{ fill: "rgba(255,255,255,0.03)" }}
                          contentStyle={{
                            backgroundColor: "#0D111A",
                            borderColor: "#1E293B",
                            borderRadius: "0.75rem",
                            color: "#F8FAFC",
                            fontSize: "12px",
                          }}
                          formatter={(val) => [`${val ?? 0}%`, undefined]}
                        />
                        <Legend wrapperStyle={{ fontSize: "11px", paddingTop: "8px" }} />
                        <Bar dataKey="Dense" name="bge-m3 Dense" fill="#64748B" radius={[6, 6, 0, 0]} />
                        <Bar
                          dataKey="Reranked"
                          name="bge-m3 + R3-rerank-0.6b"
                          fill="#10B981"
                          radius={[6, 6, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  ) : (
                    <div className="flex h-full items-center justify-center rounded-xl border border-[#1E293B] bg-[#0D111A] font-mono text-xs text-slate-500">
                      Loading SIE chart...
                    </div>
                  )}
                </div>
              </div>

              {/* Single-Prompt Frontier LLM Baseline Callout */}
              <div className="mt-6 rounded-xl border border-[#1E293B] bg-[#0D111A] p-4">
                <div className="flex items-center justify-between text-xs">
                  <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-[#EAB308]">
                    <Cpu className="h-3.5 w-3.5" /> FRONTIER LLM BASELINE ({evalData.baseline.model})
                  </span>
                  <Badge variant="crimson" className="font-mono text-[10px]">
                    {evalData.baseline.exact_match}/{evalData.baseline.n_lots} EXACT
                  </Badge>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">
                  Given full rate tables and ledger rules in one prompt, <code className="font-mono text-slate-200">{evalData.baseline.model}</code> hit <strong className="text-[#EF4444]">{evalData.baseline.silent_wrong}/{evalData.baseline.n_lots} silent wrong answers</strong> (max error <strong className="font-mono-num text-[#EF4444]">{fmtInr(evalData.baseline.max_abs_err_inr)}</strong>, avg {evalData.baseline.avg_ms} ms) vs. Hisaab&apos;s <strong className="text-[#10B981]">{rr.draft_exact}/{rr.draft_total} (98.0%)</strong> and <strong className="text-[#10B981]">₹0.00</strong> arithmetic error.
                </p>
              </div>
            </div>

            {/* RIGHT: Competitive Positioning Cards */}
            <div className="flex flex-col justify-between gap-4 lg:col-span-6">
              <div className="rounded-2xl border border-[#1E293B] bg-[#11151E] p-5">
                <div className="flex items-center gap-2 text-xs">
                  <Building2 className="h-4 w-4 text-[#EAB308]" />
                  <h3 className="text-sm font-semibold text-white">
                    Strategic Wedge: Front-Office Layer Ahead of Incumbent ERPs
                  </h3>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-300">
                  Munims will not rip out desktop billing during peak harvest. Hisaab sits upstream of existing ledgers—turning WhatsApp voice + smudged slips into Tally/Marg-ready CSV rows via <code className="font-mono text-amber-300">/cases/{`{id}`}/export.csv</code>.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {RIVALS.map((rival) => (
                  <div
                    key={rival.name}
                    className="rounded-xl border border-[#1E293B] bg-[#11151E] p-4 transition-colors hover:border-slate-700"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-white">{rival.name}</span>
                      <span className="font-mono text-[10px] text-slate-400">{rival.role}</span>
                    </div>
                    <p className="mt-2 text-xs leading-relaxed text-slate-400">
                      <strong className="text-slate-300">Does well:</strong> {rival.strength}
                    </p>
                    <p className="mt-2 flex items-start gap-1.5 text-xs leading-relaxed text-emerald-300/90">
                      <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#10B981]" />
                      <span>
                        <strong className="text-[#10B981]">Hisaab adds:</strong> {rival.gap}
                      </span>
                    </p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Architecture & Regulatory Footer */}
      <footer className="bg-[#090B10] py-10">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-6 px-4 text-xs text-slate-400 sm:flex-row sm:items-center sm:px-6">
          <div className="space-y-1.5">
            <p className="font-medium text-slate-200">
              Hisaab — Deterministic Grain Settlement &amp; WhatsApp Dispute Resolution Agent.
            </p>
            <p className="text-[11px] text-slate-400">
              Grounded in DFPD Uniform Specifications for Indian Wheat (RMS 2025–26: ≤12% clean, 12–14% cut, &gt;14% HOLD). Fee percentages &amp; market schedules in <code className="font-mono text-slate-300">config/rules.yaml</code> are explicitly synthetic and configurable per APMC.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3 shrink-0">
            <Badge variant="obsidian" className="font-mono text-[10px]">
              MIT LICENSE
            </Badge>
            <a
              href="https://github.com/farhanmallik05/hisaab"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded-lg border border-[#1E293B] bg-[#11151E] px-3 py-1.5 font-mono text-[11px] text-slate-200 hover:border-slate-600"
            >
              GitHub Repo
              <ArrowUpRight className="h-3.5 w-3.5" />
            </a>
            <Link
              href="/console"
              className="inline-flex items-center gap-1 rounded-lg bg-[#EAB308] px-3 py-1.5 font-mono text-[11px] font-semibold text-[#090B10] hover:bg-amber-400"
            >
              Munim Console →
            </Link>
          </div>
        </div>
      </footer>
    </>
  );
}
