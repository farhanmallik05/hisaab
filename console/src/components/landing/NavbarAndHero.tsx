"use client";

import { AnimatePresence, motion, useReducedMotion, useScroll, useSpring } from "framer-motion";
import {
  ArrowRight,
  AudioWaveform,
  CheckCircle2,
  Compass,
  Cpu,
  Database,
  Lock,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Badge } from "@/components/ui/primitives";
import type { EvalPayload } from "@/lib/demo-fixtures";

interface HeroTelemetrySample {
  id: string;
  chip: string;
  farmer: string;
  slipNo: string;
  voiceHi: string;
  ocrSummary: string;
  statusLabel: string;
  statusTone: "emerald" | "gold" | "crimson";
  outcomeHeadline: string;
  subRule: string;
}

const HERO_SAMPLES: HeroTelemetrySample[] = [
  {
    id: "c1",
    chip: "C1 · Clear Settlement",
    farmer: "Ramesh Patel (F017)",
    slipNo: "KT-20413 · MP-37-GA-4412",
    voiceHi: "शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल",
    ocrSummary: "Gross 9,340 − Tare 5,160 = Net 4,180 kg · Moist 11.6%",
    statusLabel: "PENDING_APPROVAL",
    statusTone: "emerald",
    outcomeHeadline: "₹1,18,351.70",
    subRule: "W-SHA-A @ ₹3,150/qtl · A-0912 (-₹10,455) · Qwen3Guard Safe",
  },
  {
    id: "c3",
    chip: "C3 · Arithmetic Gate",
    farmer: "Dinesh Verma (F013)",
    slipNo: "KT-20415 · MP-37-BB-1904",
    voiceHi: "पर्ची भेज रहा हूँ",
    ocrSummary: "Gross 8,640 − Tare 4,460 = 4,180 kg vs Slip Net 4,120 kg",
    statusLabel: "NEEDS_INFO · ASK_WEIGHT",
    statusTone: "gold",
    outcomeHeadline: "FAIL-CLOSED (60 kg Δ)",
    subRule: "CHK_SLIP_ARITHMETIC blocked payout until confirmed",
  },
  {
    id: "c4",
    chip: "C4 · Moisture Hold",
    farmer: "Hukum Singh (F014)",
    slipNo: "KT-20416 · MP-40-AA-3308",
    voiceHi: "माल तुल गया है, थोड़ा गीला है",
    ocrSummary: "Net 4,000 kg · Moisture 15.2% (> 14.0% DFPD max)",
    statusLabel: "HELD · DFPD_MAX",
    statusTone: "crimson",
    outcomeHeadline: "MOISTURE HOLD",
    subRule: "Routed to Munim Override · Dry-retest check required",
  },
];

export function NavbarAndHero({
  evalData,
  onStartTour,
}: {
  evalData: EvalPayload;
  onStartTour?: () => void;
}) {
  const prefersReduced = useReducedMotion();
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 260, damping: 32, restDelta: 0.001 });
  const [sampleIdx, setSampleIdx] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (prefersReduced || paused) return;
    const timer = window.setInterval(() => {
      setSampleIdx((prev) => (prev + 1) % HERO_SAMPLES.length);
    }, 4500);
    return () => window.clearInterval(timer);
  }, [prefersReduced, paused]);

  const activeSample = HERO_SAMPLES[sampleIdx];
  const rr = evalData.eval.dense_rerank;
  const draftPct = ((100 * rr.draft_exact) / rr.draft_total).toFixed(1);
  const tts = evalData.voice_bench?.acoustic_tts_suite;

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
      sub: tts
        ? `${tts.avg_norm_wer_pct}% norm WER (${tts.clips} clips, ${tts.intent_correct}/${tts.clips} intent) · reranker + guard`
        : "Whisper, GLM-OCR, Docling, GLiNER, bge-m3, R3-rerank, Qwen3Guard",
      icon: Cpu,
      tone: "text-slate-100",
      badge: "482 ms WARM P50",
    },
    {
      num: "04",
      title: "Atomic SQL Gate",
      sub: "PostgreSQL & SQLite ACID locks; double-click returns 409 Conflict",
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
            <a href="#top-hero" className="flex items-center gap-2.5 focus-visible:outline-2 focus-visible:outline-[#EAB308]">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-amber-500/40 bg-[#171D29] font-mono text-base font-bold text-[#EAB308]">
                ₹
              </span>
              <span className="text-sm font-semibold tracking-tight text-white">Hisaab</span>
            </a>
            <Badge variant="obsidian" className="hidden sm:inline-flex font-mono text-[10px]">
              Deterministic Mandi Agent
            </Badge>
          </div>

          <nav aria-label="Landing sections" className="hidden items-center gap-5 text-xs font-medium text-slate-300 md:flex">
            <a href="#xray-pipeline" className="transition hover:text-white">
              X-Ray Pipeline
            </a>
            <a href="#judge-sandbox" className="transition hover:text-white">
              Live Sandbox
            </a>
            <a href="#mandi-studio" className="transition hover:text-white">
              Mandi Studio
            </a>
            <a href="#sie-proof" className="transition hover:text-white">
              SIE Proof &amp; Rivals
            </a>
          </nav>

          <div className="flex items-center gap-2">
            {onStartTour && (
              <button
                type="button"
                onClick={onStartTour}
                className="hidden items-center gap-1.5 rounded-lg border border-amber-500/30 bg-[#11151E] px-3 py-1.5 text-xs font-medium text-amber-300 transition hover:border-amber-400 hover:text-amber-200 lg:inline-flex"
              >
                <Compass className="h-3.5 w-3.5" />
                Guided Tour
              </button>
            )}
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

      {/* Split Proof-First Hero + Live Cycling Telemetry Terminal */}
      <section
        id="top-hero"
        className="relative scroll-mt-16 border-b border-[#1E293B] bg-[#090B10] pb-12 pt-10 sm:pb-16 sm:pt-14"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-0 h-72 bg-[radial-gradient(ellipse_at_top,rgba(234,179,8,0.09),transparent_65%)]"
        />

        <div className="relative mx-auto max-w-7xl px-4 sm:px-6">
          <div className="grid grid-cols-1 items-center gap-8 lg:grid-cols-12">
            {/* Left Copy Column (7 cols) */}
            <motion.div
              initial={prefersReduced ? false : { opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: prefersReduced ? 0 : 0.35 }}
              className="lg:col-span-7"
            >
              <div className="flex flex-wrap items-center gap-2.5">
                <Badge variant="gold" className="font-mono">
                  <Lock className="h-3 w-3" />
                  7 SIE Specialist Models · Zero LLM Math · DFPD RMS 2025–26 Rules
                </Badge>
                <Badge variant={evalData.source === "live" ? "emerald" : "neutral"} className="font-mono text-[10px]">
                  {evalData.source === "live" ? "EVAL API LIVE" : "VERIFIED 70-LOT SNAPSHOT"}
                </Badge>
              </div>

              <h1 className="mt-5 max-w-4xl text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl lg:text-[3.4rem]">
                <span className="block">Messy mandi voice &amp; slips in.</span>
                <span className="mt-1 block text-[#EAB308]">Rule-verified rupees out.</span>
              </h1>

              <p className="mt-5 max-w-2xl text-sm leading-relaxed text-slate-300 sm:text-base">
                Field runners snap smudged <em className="not-italic text-slate-100">kanta parchis</em> and farmers send WhatsApp Hindi voice notes. SIE handles ASR, OCR, reranking, and safety guards while deterministic <code className="rounded bg-[#171D29] px-1.5 py-0.5 font-mono text-xs text-amber-300">Decimal</code> Python computes every rupee and fails closed on ambiguity.
              </p>

              <div className="mt-6 flex flex-wrap items-center gap-3">
                {onStartTour && (
                  <button
                    type="button"
                    onClick={onStartTour}
                    className="inline-flex items-center gap-2 rounded-lg bg-[#EAB308] px-4 py-2.5 text-xs font-semibold text-[#090B10] shadow-lg shadow-amber-500/10 transition hover:bg-amber-400"
                  >
                    <Compass className="h-3.5 w-3.5" />
                    Start Interactive Tour
                  </button>
                )}
                <a
                  href="#judge-sandbox"
                  className="inline-flex items-center gap-2 rounded-lg border border-amber-500/40 bg-[#171D29] px-4 py-2.5 text-xs font-semibold text-amber-200 transition hover:border-amber-400 hover:text-white"
                >
                  Launch C1–C5 Demo
                  <ArrowRight className="h-3.5 w-3.5" />
                </a>
                <a
                  href="#xray-pipeline"
                  className="inline-flex items-center gap-2 rounded-lg border border-[#1E293B] bg-[#11151E] px-4 py-2.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:text-white"
                >
                  Inspect X-Ray Trace
                </a>
              </div>
            </motion.div>

            {/* Right Animated Live Telemetry Preview Terminal (5 cols) */}
            <motion.div
              initial={prefersReduced ? false : { opacity: 0, y: 14 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: prefersReduced ? 0 : 0.4, delay: prefersReduced ? 0 : 0.08 }}
              onMouseEnter={() => setPaused(true)}
              onMouseLeave={() => setPaused(false)}
              className="lg:col-span-5"
            >
              <div className="relative overflow-hidden rounded-2xl border border-[#1E293B] bg-[#11151E] p-4 shadow-2xl shadow-black/50">
                <div className="flex items-center justify-between gap-2 border-b border-[#1E293B] pb-3">
                  <div className="flex items-center gap-2">
                    <span className="h-2 w-2 rounded-full bg-[#10B981]" />
                    <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-slate-300">
                      LIVE TELEMETRY PREVIEW
                    </span>
                  </div>
                  <div className="flex gap-1" role="tablist" aria-label="Hero telemetry fixture preview">
                    {HERO_SAMPLES.map((s, idx) => (
                      <button
                        key={s.id}
                        type="button"
                        role="tab"
                        aria-selected={idx === sampleIdx}
                        onClick={() => setSampleIdx(idx)}
                        className={`rounded-md px-2 py-0.5 font-mono text-[10px] transition ${
                          idx === sampleIdx
                            ? "bg-[#EAB308] font-semibold text-[#090B10]"
                            : "bg-[#171D29] text-slate-400 hover:text-white"
                        }`}
                      >
                        {s.id.toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <AnimatePresence mode="wait">
                  <motion.div
                    key={activeSample.id}
                    initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 8 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -8 }}
                    transition={{ duration: prefersReduced ? 0 : 0.2 }}
                    className="mt-3 space-y-3"
                  >
                    {/* Thermal Slip Scan Simulation Card */}
                    <div className="relative overflow-hidden rounded-xl border border-stone-300/60 bg-[#F6F2E8] p-3 text-[#1C1917]">
                      {!prefersReduced && (
                        <motion.div
                          aria-hidden="true"
                          className="pointer-events-none absolute inset-x-0 h-[2px] bg-gradient-to-r from-transparent via-[#EAB308] to-transparent opacity-80"
                          animate={{ y: [0, 62, 0] }}
                          transition={{ repeat: Infinity, duration: 2.8, ease: "easeInOut" }}
                        />
                      )}
                      <div className="flex items-center justify-between font-mono text-[10px] text-stone-600">
                        <span className="flex items-center gap-1 font-semibold">
                          <ScanLine className="h-3 w-3 text-amber-700" />
                          {activeSample.slipNo}
                        </span>
                        <span>GLM-OCR + REPAIR</span>
                      </div>
                      <div className="mt-1.5 font-mono text-[11px] font-semibold text-stone-900">
                        {activeSample.ocrSummary}
                      </div>
                    </div>

                    {/* Hindi Whisper Snippet */}
                    <div className="rounded-xl border border-[#1E293B] bg-[#090B10] px-3 py-2.5">
                      <div className="flex items-center justify-between font-mono text-[10px] text-slate-400">
                        <span className="flex items-center gap-1.5 text-amber-300">
                          <AudioWaveform className="h-3 w-3" />
                          WHISPER-V3-TURBO · {activeSample.farmer}
                        </span>
                      </div>
                      <p className="mt-1 font-devanagari text-xs text-slate-200">
                        “{activeSample.voiceHi}”
                      </p>
                    </div>

                    {/* Deterministic Gate Outcome */}
                    <div className="flex items-center justify-between gap-2 rounded-xl border border-[#1E293B] bg-[#171D29] px-3.5 py-3">
                      <div className="min-w-0">
                        <Badge variant={activeSample.statusTone} className="font-mono text-[10px]">
                          {activeSample.statusTone === "crimson" ? (
                            <ShieldAlert className="h-3 w-3" />
                          ) : (
                            <ShieldCheck className="h-3 w-3" />
                          )}
                          {activeSample.statusLabel}
                        </Badge>
                        <div className="mt-1.5 truncate font-mono text-[10px] text-slate-400">
                          {activeSample.subRule}
                        </div>
                      </div>
                      <div className="shrink-0 text-right">
                        <div
                          className={`font-mono-num text-base font-bold ${
                            activeSample.statusTone === "emerald"
                              ? "text-[#10B981]"
                              : activeSample.statusTone === "crimson"
                                ? "text-rose-400"
                                : "text-sky-300"
                          }`}
                        >
                          {activeSample.outcomeHeadline}
                        </div>
                        <a
                          href="#judge-sandbox"
                          className="inline-flex items-center gap-1 font-mono text-[10px] text-amber-300 hover:underline"
                        >
                          Run live &rarr;
                        </a>
                      </div>
                    </div>
                  </motion.div>
                </AnimatePresence>
              </div>
            </motion.div>
          </div>

          {/* 4 Live KPI Proof Cards */}
          <div className="mt-10 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {kpis.map((item, idx) => {
              const Icon = item.icon;
              return (
                <motion.div
                  key={item.num}
                  initial={prefersReduced ? false : { opacity: 0, y: 12 }}
                  whileInView={{ opacity: 1, y: 0 }}
                  viewport={{ once: true, amount: 0.3 }}
                  transition={{ duration: prefersReduced ? 0 : 0.28, delay: prefersReduced ? 0 : idx * 0.05 }}
                  className="group relative rounded-xl border border-[#1E293B] bg-[#11151E] p-4 transition-colors hover:border-slate-700"
                >
                  <div className="flex items-center justify-between">
                    <span className="inline-flex items-center gap-1.5 font-mono text-[10px] font-medium tracking-wider text-slate-400">
                      <Icon className={`h-3.5 w-3.5 ${item.tone}`} />
                      {item.badge}
                    </span>
                    <span className="font-mono text-[11px] text-slate-400">{item.num}</span>
                  </div>
                  <div className={`mt-2.5 font-mono-num text-lg font-semibold tracking-tight ${item.tone}`}>
                    {item.title}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-400">{item.sub}</p>
                </motion.div>
              );
            })}
          </div>
        </div>
      </section>
    </>
  );
}
