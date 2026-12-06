"use client";

import { motion, useScroll, useSpring } from "framer-motion";
import { ArrowRight, CheckCircle2, Cpu, Database, Lock, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { Badge } from "@/components/ui/primitives";
import type { EvalPayload } from "@/lib/demo-fixtures";

export function NavbarAndHero({ evalData }: { evalData: EvalPayload }) {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 260, damping: 32, restDelta: 0.001 });

  const rr = evalData.eval.dense_rerank;
  const draftPct = ((100 * rr.draft_exact) / rr.draft_total).toFixed(1);

  const kpis = [
    {
      num: "01",
      title: `${rr.silent_wrong}/${rr.n_lots} Silent Wrong Answers`,
      sub: "Fail-closed ASK & HOLD gates before ledger mutation",
      icon: ShieldCheck,
      tone: "text-[#10B981]",
      badge: "VERIFIED TEST SPLIT",
    },
    {
      num: "02",
      title: "100% Decimal Math",
      sub: `${rr.draft_exact}/${rr.draft_total} (${draftPct}%) exact ±₹1 · zero floats, rule_id-tagged`,
      icon: CheckCircle2,
      tone: "text-[#EAB308]",
      badge: "DFPD RMS 2025-26",
    },
    {
      num: "03",
      title: `${evalData.models.length} SIE Models`,
      sub: "Whisper, GLM-OCR, Docling, GLiNER, bge-m3, R3-rerank, Qwen3Guard",
      icon: Cpu,
      tone: "text-slate-100",
      badge: "482 ms WARM P50",
    },
    {
      num: "04",
      title: "Atomic SQL Gate",
      sub: "BEGIN IMMEDIATE lock; double-click returns 409 Conflict",
      icon: Database,
      tone: "text-[#10B981]",
      badge: "ZERO DOUBLE-PAY",
    },
  ];

  return (
    <>
      {/* Fixed 2px Wheat Gold Top Scroll Progress */}
      <motion.div
        aria-hidden="true"
        className="fixed top-0 left-0 right-0 z-50 h-[2px] origin-left bg-[#EAB308]"
        style={{ scaleX }}
      />

      {/* Sticky Glass Header */}
      <header className="sticky top-0 z-40 border-b border-[#1E293B] bg-[#090B10]/85 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <a href="#" className="flex items-center gap-2.5 focus-visible:outline-2 focus-visible:outline-[#EAB308]">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-amber-500/40 bg-[#171D29] font-mono text-base font-bold text-[#EAB308]">
                ₹
              </span>
              <span className="text-sm font-semibold tracking-tight text-white">Hisaab</span>
            </a>
            <Badge variant="obsidian" className="hidden sm:inline-flex font-mono text-[10px]">
              Infer-a-Thon · Track 1
            </Badge>
          </div>

          <nav aria-label="Landing sections" className="hidden items-center gap-6 text-xs font-medium text-slate-300 md:flex">
            <a href="#xray-pipeline" className="transition hover:text-white">
              X-Ray Pipeline
            </a>
            <a href="#judge-sandbox" className="transition hover:text-white">
              Live Judge Sandbox
            </a>
            <a href="#sie-proof" className="transition hover:text-white">
              SIE Proof &amp; Rivals
            </a>
          </nav>

          <div className="flex items-center gap-2">
            <a
              href="#judge-sandbox"
              className="hidden rounded-lg border border-[#1E293B] bg-[#11151E] px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:text-white sm:inline-flex"
            >
              Launch C1–C5 Demo
            </a>
            <Link
              href="/console"
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#EAB308] px-3.5 py-1.5 text-xs font-semibold text-[#090B10] transition hover:bg-amber-400"
            >
              Open Main Console
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      </header>

      {/* Compact Proof-First Hero */}
      <section className="relative border-b border-[#1E293B] bg-[#090B10] pb-12 pt-12 sm:pb-14 sm:pt-16">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-64 bg-[radial-gradient(ellipse_at_top,rgba(234,179,8,0.08),transparent_65%)]"
        />

        <div className="relative mx-auto max-w-7xl px-4 sm:px-6">
          <div className="flex flex-wrap items-center gap-2.5">
            <Badge variant="gold" className="font-mono">
              <Lock className="h-3 w-3" />
              7 SIE Specialist Models · Zero LLM Math · DFPD RMS 2025–26 Rules
            </Badge>
            <Badge variant={evalData.source === "live" ? "emerald" : "neutral"} className="font-mono text-[10px]">
              {evalData.source === "live" ? "EVAL API LIVE" : "VERIFIED 70-LOT SNAPSHOT"}
            </Badge>
          </div>

          <h1 className="mt-5 max-w-4xl text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl lg:text-6xl">
            <span className="block">Messy mandi voice &amp; slips in.</span>
            <span className="mt-1 block text-[#EAB308]">Rule-verified rupees out.</span>
          </h1>

          <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-300 sm:text-base">
            Field runners snap smudged <em className="not-italic text-slate-100">kanta parchis</em> and farmers send WhatsApp Hindi voice notes. SIE handles ASR, OCR, reranking, and safety guards while deterministic <code className="rounded bg-[#171D29] px-1.5 py-0.5 font-mono text-xs text-amber-300">Decimal</code> Python computes every rupee and fails closed on ambiguity.
          </p>

          <div className="mt-6 flex flex-wrap items-center gap-3">
            <a
              href="#judge-sandbox"
              className="inline-flex items-center gap-2 rounded-lg bg-[#EAB308] px-4 py-2.5 text-xs font-semibold text-[#090B10] transition hover:bg-amber-400"
            >
              Launch C1–C5 Demo
              <ArrowRight className="h-3.5 w-3.5" />
            </a>
            <a
              href="#xray-pipeline"
              className="inline-flex items-center gap-2 rounded-lg border border-[#1E293B] bg-[#11151E] px-4 py-2.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:text-white"
            >
              Inspect X-Ray Trace (C1)
            </a>
          </div>

          {/* 4 Live KPI Proof Cards */}
          <div className="mt-10 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {kpis.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.num}
                  className="group relative rounded-xl border border-[#1E293B] bg-[#11151E] p-4 transition-colors hover:border-slate-700"
                >
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-medium tracking-wider text-slate-400">
                      <Icon className={`h-3.5 w-3.5 ${item.tone}`} />
                      {item.badge}
                    </span>
                    <span className="font-mono text-[11px] text-slate-600">{item.num}</span>
                  </div>
                  <div className={`mt-2.5 font-mono-num text-lg font-semibold tracking-tight ${item.tone}`}>
                    {item.title}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{item.sub}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>
    </>
  );
}
