"use client";

import { AnimatePresence, motion, useInView, useReducedMotion } from "framer-motion";
import {
  AudioWaveform,
  Calculator,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FileSpreadsheet,
  GitBranch,
  Lock,
  ScanLine,
  ShieldCheck,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/primitives";

interface StageSpec {
  id: string;
  num: string;
  title: string;
  subtitle: string;
  summary: string;
  tag: string;
}

const STAGES: StageSpec[] = [
  {
    id: "intake",
    num: "01",
    title: "Messy Intake",
    subtitle: "Thermal slip + Hindi WhatsApp voice",
    summary:
      "Field runner snaps a tilted thermal kanta parchi (WHT SHARBATI FAQ) while Ramesh Patel sends a 5-second Hindi voice note from Sehore.",
    tag: "MULTIMODAL INPUT",
  },
  {
    id: "perception",
    num: "02",
    title: "Parallel SIE Perception",
    subtitle: "3-way ThreadPoolExecutor extraction",
    summary:
      "Whisper-large-v3-turbo, GLM-OCR, and SHA-256 cached Docling run concurrently. Hindi numerals ('बयालीस') normalize to 42.00 qtl and pass the ±1% weight cross-check.",
    tag: "CONCURRENT SIE",
  },
  {
    id: "rerank",
    num: "03",
    title: "Calibrated Reranking",
    subtitle: "BAAI/bge-m3 → tencent/R3-rerank-0.6b",
    summary:
      "Dense retrieval pulls top-5 wheat candidates; R3-rerank-0.6b pushes W-SHA-A (0.79) cleanly past the dev-calibrated 0.77 accept & 0.03 margin gate (100% precision).",
    tag: "CONFIDENT MATCH",
  },
  {
    id: "decimal",
    num: "04",
    title: "Zero-LLM Decimal Engine",
    subtitle: "DFPD RMS 2025–26 + APMC fees + interest",
    summary:
      "LLMs touch zero rupees. Deterministic Python computes moisture (<12% clean), 2% commission, hamali, tulai, open advance A-0912, and 91-day simple interest to exact ₹1,18,351.70.",
    tag: "DECIMAL ROUND_HALF_UP",
  },
  {
    id: "guard",
    num: "05",
    title: "Guardrails & Atomic HITL",
    subtitle: "number_check + Qwen3Guard-Gen-4B",
    summary:
      "Deterministic Hindi template locks all 7 extracted numbers and clears Qwen3Guard Safe before queuing behind an atomic SQLite BEGIN IMMEDIATE munim approval gate.",
    tag: "FAIL-CLOSED OUTBOX",
  },
];

const WATERFALL_LINES = [
  { rule: "GROSS_VALUE", label: "41.80 qtl × ₹3,150.00/qtl (W-SHA-A)", amt: "₹1,31,670.00", tone: "text-white" },
  { rule: "FEE_COMMISSION", label: "2.0% seller commission", amt: "-₹2,633.40", tone: "text-slate-300" },
  { rule: "FEE_HAMALI", label: "41.8 qtl × ₹4.00/qtl", amt: "-₹167.20", tone: "text-slate-300" },
  { rule: "FEE_TULAI", label: "41.8 qtl × ₹1.50/qtl", amt: "-₹62.70", tone: "text-slate-300" },
  { rule: "FEE_MARKET", label: "1.0% buyer-paid fee (not deducted)", amt: "₹1,316.70 info", tone: "text-slate-500" },
  { rule: "ADV_PRINCIPAL_A-0912", label: "Dated 2026-09-03 · open advance", amt: "-₹10,000.00", tone: "text-amber-300" },
  { rule: "ADV_INTEREST_A-0912", label: "₹10,000.00 × 1.5%/mo × 91/30d", amt: "-₹455.00", tone: "text-amber-300" },
];

const C1_RERANK_BARS = [
  { code: "W-SHA-A", label: "Sharbati Wheat (FAQ)", dense: 69, rerank: 79, win: true },
  { code: "W-SHA-B", label: "Sharbati Wheat (Grade B)", dense: 58, rerank: 72, win: false },
  { code: "W-DAR-A", label: "Dara Wheat (FAQ)", dense: 52, rerank: 60, win: false },
];

export function XRayPipeline() {
  const [activeIdx, setActiveIdx] = useState(0);
  const stepRefs = useRef<Array<HTMLDivElement | null>>([]);
  const viewportRef = useRef<HTMLDivElement | null>(null);
  const viewportInView = useInView(viewportRef, { amount: 0.25 });
  const prefersReduced = useReducedMotion();

  useEffect(() => {
    if (typeof window === "undefined" || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) {
            const idxStr = entry.target.getAttribute("data-stage-index");
            if (idxStr !== null) {
              setActiveIdx(Number(idxStr));
            }
          }
        }
      },
      { rootMargin: "-40% 0px -40% 0px", threshold: 0.1 }
    );

    stepRefs.current.forEach((el) => {
      if (el) observer.observe(el);
    });
    return () => observer.disconnect();
  }, []);

  const progressRatio = (activeIdx + 1) / STAGES.length;
  const current = STAGES[activeIdx];

  const jumpTo = (idx: number) => {
    setActiveIdx(idx);
    stepRefs.current[idx]?.scrollIntoView({ behavior: prefersReduced ? "auto" : "smooth", block: "center" });
  };

  return (
    <section
      id="xray-pipeline"
      className="scroll-mt-20 border-b border-[#1E293B] bg-[#090B10] py-16 sm:py-24"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#1E293B] pb-6">
          <div>
            <span className="font-mono text-[11px] font-medium uppercase tracking-widest text-[#EAB308]">
              01 · Architecture Walkthrough
            </span>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Messy Input → Deterministic X-Ray Trace
            </h2>
          </div>
          <p className="max-w-md text-xs leading-relaxed text-slate-400 sm:text-sm">
            Scroll through how <strong className="font-mono text-slate-200">Case C1 (KT-20413)</strong> moves from raw WhatsApp voice &amp; thermal slip to an atomic approval lock.
          </p>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-8 lg:grid-cols-12">
          {/* Left Column: 5-Stage Story Rail */}
          <div className="relative pl-6 lg:col-span-5">
            {/* Timeline Base + Animated Active Fill */}
            <div
              aria-hidden="true"
              className="absolute bottom-4 left-2 top-4 w-[2px] bg-[#1E293B]"
            />
            <motion.div
              aria-hidden="true"
              className="absolute bottom-4 left-2 top-4 w-[2px] origin-top bg-[#EAB308]"
              animate={{ scaleY: progressRatio }}
              transition={prefersReduced ? { duration: 0 } : { duration: 0.25, ease: "easeOut" }}
            />

            <ol className="space-y-6">
              {STAGES.map((stage, idx) => {
                const isActive = idx === activeIdx;
                return (
                  <li key={stage.id}>
                    <div
                      ref={(el) => {
                        stepRefs.current[idx] = el;
                      }}
                      data-stage-index={idx}
                      className={`min-h-[24vh] rounded-xl border p-5 transition-colors duration-200 lg:min-h-[34vh] ${
                        isActive
                          ? "border-amber-500/45 bg-[#11151E]"
                          : "border-[#1E293B] bg-[#0D111A]/60 hover:border-slate-700"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => jumpTo(idx)}
                        aria-current={isActive ? "step" : undefined}
                        className="w-full cursor-pointer text-left focus-visible:outline-2 focus-visible:outline-[#EAB308]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span
                            className={`font-mono text-xs font-semibold ${
                              isActive ? "text-[#EAB308]" : "text-slate-500"
                            }`}
                          >
                            STAGE {stage.num}
                          </span>
                          <Badge variant={isActive ? "gold" : "neutral"} className="font-mono text-[10px]">
                            {stage.tag}
                          </Badge>
                        </div>
                        <h3 className="mt-3 text-base font-semibold text-white sm:text-lg">{stage.title}</h3>
                        <p className="mt-0.5 font-mono text-xs text-slate-400">{stage.subtitle}</p>
                        <p className="mt-3 text-xs leading-relaxed text-slate-300 sm:text-sm">
                          {stage.summary}
                        </p>
                      </button>
                    </div>
                  </li>
                );
              })}
            </ol>
          </div>

          {/* Right Column: Sticky Live X-Ray Viewport */}
          <div ref={viewportRef} className="lg:col-span-7 lg:sticky lg:top-24 lg:self-start">
            <div className="overflow-hidden rounded-2xl border border-[#1E293B] bg-[#11151E] shadow-2xl">
              {/* Viewport Toolbar */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1E293B] bg-[#0D111A] px-5 py-3.5">
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-xs font-semibold text-[#EAB308]">
                    {current.num} / 05
                  </span>
                  <span className="text-slate-600">·</span>
                  <span className="font-mono text-xs text-slate-200">
                    CASE C1 (KT-20413 · F017)
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setActiveIdx((prev) => Math.max(0, prev - 1))}
                    disabled={activeIdx === 0}
                    aria-label="Previous pipeline stage"
                    className="cursor-pointer rounded-md border border-[#1E293B] bg-[#171D29] p-1.5 text-slate-300 transition hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <ChevronLeft className="h-4 w-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setActiveIdx((prev) => Math.min(STAGES.length - 1, prev + 1))}
                    disabled={activeIdx === STAGES.length - 1}
                    aria-label="Next pipeline stage"
                    className="cursor-pointer rounded-md border border-[#1E293B] bg-[#171D29] p-1.5 text-slate-300 transition hover:text-white disabled:cursor-not-allowed disabled:opacity-40"
                  >
                    <ChevronRight className="h-4 w-4" />
                  </button>
                </div>
              </div>

              {/* Animated Stage Body */}
              <div className="min-h-[430px] p-5 sm:p-6">
                <AnimatePresence mode="wait">
                  <motion.div
                    key={current.id}
                    initial={prefersReduced ? false : { opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: -8 }}
                    transition={{ duration: prefersReduced ? 0 : 0.22 }}
                  >
                    {activeIdx === 0 && (
                      <div className="grid grid-cols-1 gap-5 md:grid-cols-12">
                        {/* Tilted Thermal Kanta Parchi Slip */}
                        <div className="md:col-span-6">
                          <div className="relative -rotate-1 overflow-hidden rounded-t-lg border border-stone-300 bg-[#F6F2E8] p-4 pb-7 text-[#1C1917] shadow-lg">
                            {/* Animated OCR Scan Line (paused when offscreen or reduced-motion) */}
                            {!prefersReduced && viewportInView && (
                              <motion.div
                                aria-hidden="true"
                                className="pointer-events-none absolute inset-x-0 h-0.5 bg-gradient-to-r from-transparent via-[#10B981] to-transparent shadow-[0_0_10px_#10B981]"
                                animate={{ y: [0, 210, 0] }}
                                transition={{ duration: 3.4, repeat: Infinity, ease: "easeInOut" }}
                              />
                            )}
                            <div className="flex items-center justify-between border-b border-stone-300 pb-2">
                              <span className="font-mono text-[10px] font-bold uppercase tracking-wider text-stone-700">
                                KRISHI UPAJ MANDI · SEHORE
                              </span>
                              <span className="inline-flex items-center gap-1 font-mono text-[10px] text-emerald-800">
                                <ScanLine className="h-3 w-3" /> GLM-OCR
                              </span>
                            </div>
                            <dl className="mt-3 space-y-1.5 font-mono text-xs">
                              <div className="flex justify-between">
                                <dt className="text-stone-600">SLIP NO:</dt>
                                <dd className="font-bold">KT-20413</dd>
                              </div>
                              <div className="flex justify-between">
                                <dt className="text-stone-600">DATE:</dt>
                                <dd>2026-12-03</dd>
                              </div>
                              <div className="flex justify-between">
                                <dt className="text-stone-600">COMMODITY:</dt>
                                <dd className="font-bold">WHT SHARBATI FAQ</dd>
                              </div>
                              <div className="flex justify-between border-t border-dashed border-stone-300 pt-1.5">
                                <dt className="text-stone-600">GROSS WT:</dt>
                                <dd className="font-mono-num">9,340 kg</dd>
                              </div>
                              <div className="flex justify-between">
                                <dt className="text-stone-600">TARE WT:</dt>
                                <dd className="font-mono-num">5,160 kg</dd>
                              </div>
                              <div className="flex justify-between font-bold">
                                <dt>NET WT:</dt>
                                <dd className="font-mono-num">4,180 kg</dd>
                              </div>
                              <div className="flex justify-between">
                                <dt className="text-stone-600">MOISTURE:</dt>
                                <dd className="font-mono-num font-semibold">11.6 %</dd>
                              </div>
                            </dl>
                            <div className="thermal-serrated absolute bottom-0 left-0 right-0 h-2.5" />
                          </div>
                        </div>

                        {/* Hindi WhatsApp Voice Note Card */}
                        <div className="flex flex-col justify-between gap-4 md:col-span-6">
                          <div className="rounded-xl border border-[#1E293B] bg-[#0D111A] p-4">
                            <div className="flex items-center justify-between text-xs">
                              <span className="inline-flex items-center gap-1.5 font-mono text-[#10B981]">
                                <AudioWaveform className="h-4 w-4" /> voice.ogg (Opus 16kHz)
                              </span>
                              <span className="font-mono text-[10px] text-slate-500">9826012345</span>
                            </div>

                            {/* Waveform Bars */}
                            <div className="my-4 flex h-10 items-center gap-1" aria-hidden="true">
                              {[35, 65, 90, 48, 82, 54, 95, 72, 40, 88, 62, 46, 78, 52, 66, 38].map((h, i) => (
                                <motion.span
                                  key={i}
                                  className="w-1.5 rounded-full bg-[#EAB308]/80"
                                  style={{ height: `${h}%` }}
                                  animate={
                                    !prefersReduced && viewportInView
                                      ? { scaleY: [0.65, 1.05, 0.7] }
                                      : { scaleY: 1 }
                                  }
                                  transition={
                                    !prefersReduced && viewportInView
                                      ? { duration: 1.1, delay: i * 0.06, repeat: Infinity, ease: "easeInOut" }
                                      : { duration: 0 }
                                  }
                                />
                              ))}
                            </div>

                            <p className="font-hindi text-sm leading-relaxed text-slate-100">
                              &ldquo;नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।&rdquo;
                            </p>
                          </div>

                          <div className="rounded-xl border border-[#1E293B] bg-[#171D29] p-3.5 text-xs text-slate-300">
                            <span className="font-mono text-[11px] font-semibold text-[#EAB308]">
                              INVARIANT CHECK:
                            </span>{" "}
                            No model trusts slip text alone—Hisaab captures audio + image + phone ledger before deciding.
                          </div>
                        </div>
                      </div>
                    )}

                    {activeIdx === 1 && (
                      <div className="space-y-4">
                        <div className="flex items-center justify-between text-xs text-slate-400">
                          <span className="inline-flex items-center gap-1.5 font-mono text-slate-200">
                            <Cpu className="h-4 w-4 text-[#EAB308]" />
                            ThreadPoolExecutor(max_workers=3)
                          </span>
                          <Badge variant="emerald" className="font-mono text-[10px]">
                            PARALLEL SIE
                          </Badge>
                        </div>

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                          <div className="rounded-xl border border-emerald-500/30 bg-[#0D111A] p-3.5">
                            <span className="font-mono text-[10px] text-[#10B981]">WORKER 1 · ASR + NER</span>
                            <p className="mt-1 font-mono text-xs font-semibold text-white">whisper-large-v3-turbo</p>
                            <p className="mt-2 font-hindi text-xs text-slate-300">
                              &ldquo;बयालीस क्विंटल&rdquo; → <span className="font-mono text-[#EAB308]">42.00 qtl</span>
                            </p>
                            <p className="mt-1 font-mono text-[10px] text-slate-400">
                              farmer: रमेश पटेल · intent: submit_lot
                            </p>
                          </div>

                          <div className="rounded-xl border border-amber-500/30 bg-[#0D111A] p-3.5">
                            <span className="font-mono text-[10px] text-[#EAB308]">WORKER 2 · VISION OCR</span>
                            <p className="mt-1 font-mono text-xs font-semibold text-white">zai-org/GLM-OCR</p>
                            <p className="mt-2 font-mono-num text-xs text-slate-200">
                              9340 − 5160 = <span className="text-[#10B981]">4180 kg</span>
                            </p>
                            <p className="mt-1 font-mono text-[10px] text-[#10B981]">
                              CHK_SLIP_ARITHMETIC PASS
                            </p>
                          </div>

                          <div className="rounded-xl border border-slate-700 bg-[#0D111A] p-3.5">
                            <span className="font-mono text-[10px] text-slate-400">WORKER 3 · PDF TABLE</span>
                            <p className="mt-1 font-mono text-xs font-semibold text-white">docling (SHA-256 cache)</p>
                            <p className="mt-2 font-mono text-xs text-slate-200">
                              rate_date: <span className="text-[#10B981]">2026-12-03</span>
                            </p>
                            <p className="mt-1 font-mono text-[10px] text-slate-400">
                              8 wheat varieties loaded
                            </p>
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-500/35 bg-emerald-500/10 px-4 py-3 font-mono text-xs">
                          <span className="text-slate-100">
                            CHK_SLIP_VS_VOICE_WEIGHT: |42.00 − 41.80| / 41.80 = 0.48%
                          </span>
                          <span className="font-semibold text-[#10B981]">0.48% ≤ 1.0% · PASS</span>
                        </div>
                      </div>
                    )}

                    {activeIdx === 2 && (
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 font-mono text-xs text-slate-200">
                            <GitBranch className="h-4 w-4 text-[#EAB308]" />
                            Query: &ldquo;WHT SHARBATI FAQ&rdquo;
                          </span>
                          <span className="font-mono text-[11px] text-slate-400">
                            accept ≥ 0.77 · margin ≥ 0.03
                          </span>
                        </div>

                        <div className="space-y-3">
                          {C1_RERANK_BARS.map((cand) => (
                            <div
                              key={cand.code}
                              className={`rounded-xl border p-3.5 ${
                                cand.win
                                  ? "border-emerald-500/40 bg-[#0D1917]"
                                  : "border-[#1E293B] bg-[#0D111A]"
                              }`}
                            >
                              <div className="flex items-center justify-between text-xs">
                                <span className="font-medium text-white">
                                  <code className="font-mono text-[#EAB308]">{cand.code}</code> · {cand.label}
                                </span>
                                {cand.win && (
                                  <Badge variant="emerald" className="font-mono text-[10px]">
                                    ACCEPTED WINNER
                                  </Badge>
                                )}
                              </div>
                              <div className="mt-2.5 grid grid-cols-1 gap-2 sm:grid-cols-2">
                                <div>
                                  <div className="flex justify-between font-mono text-[10px] text-slate-400">
                                    <span>bge-m3 Dense</span>
                                    <span>{(cand.dense / 100).toFixed(2)}</span>
                                  </div>
                                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-800">
                                    <motion.div
                                      className="h-full rounded-full bg-slate-400"
                                      initial={prefersReduced ? false : { width: 0 }}
                                      animate={{ width: `${cand.dense}%` }}
                                      transition={{ duration: prefersReduced ? 0 : 0.45 }}
                                    />
                                  </div>
                                </div>
                                <div>
                                  <div className="flex justify-between font-mono text-[10px] text-slate-300">
                                    <span>R3-rerank-0.6b</span>
                                    <span className={cand.win ? "font-bold text-[#10B981]" : ""}>
                                      {(cand.rerank / 100).toFixed(2)}
                                    </span>
                                  </div>
                                  <div className="mt-1 h-2 overflow-hidden rounded-full bg-slate-800">
                                    <motion.div
                                      className={`h-full rounded-full ${
                                        cand.win ? "bg-[#10B981]" : "bg-amber-500/60"
                                      }`}
                                      initial={prefersReduced ? false : { width: 0 }}
                                      animate={{ width: `${cand.rerank}%` }}
                                      transition={{ duration: prefersReduced ? 0 : 0.55 }}
                                    />
                                  </div>
                                </div>
                              </div>
                            </div>
                          ))}
                        </div>

                        <p className="text-xs leading-relaxed text-slate-400">
                          Measured on the 70-lot test split: <code className="text-slate-200">R3-rerank-0.6b</code> lifts drafted exact match from <strong className="text-slate-200">46/49</strong> (dense) to <strong className="text-[#10B981]">48/49 (98.0%)</strong> with <strong className="text-[#10B981]">100.0% (61/61)</strong> accepted precision.
                        </p>
                      </div>
                    )}

                    {activeIdx === 3 && (
                      <div className="space-y-3">
                        <div className="flex items-center justify-between">
                          <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[#EAB308]">
                            <Calculator className="h-4 w-4" />
                            engine/rules.py · Decimal ROUND_HALF_UP
                          </span>
                          <span className="font-mono text-[11px] text-slate-400">0 float casts</span>
                        </div>

                        <div className="divide-y divide-[#1E293B] rounded-xl border border-[#1E293B] bg-[#0D111A]">
                          {WATERFALL_LINES.map((row, idx) => (
                            <motion.div
                              key={row.rule}
                              initial={prefersReduced ? false : { opacity: 0, x: -6 }}
                              animate={{ opacity: 1, x: 0 }}
                              transition={{ duration: prefersReduced ? 0 : 0.2, delay: prefersReduced ? 0 : idx * 0.04 }}
                              className="flex flex-wrap items-center justify-between gap-2 px-4 py-2 text-xs"
                            >
                              <div className="flex items-center gap-2.5">
                                <span className="rounded bg-[#171D29] px-1.5 py-0.5 font-mono text-[10px] text-[#EAB308]">
                                  {row.rule}
                                </span>
                                <span className="text-slate-300">{row.label}</span>
                              </div>
                              <span className={`font-mono-num font-medium ${row.tone}`}>{row.amt}</span>
                            </motion.div>
                          ))}
                          <div className="flex items-center justify-between bg-amber-500/10 px-4 py-3">
                            <span className="font-mono text-xs font-semibold text-[#EAB308]">
                              NET_PAYABLE (शुद्ध देय राशि)
                            </span>
                            <span className="font-mono-num text-base font-bold text-[#EAB308]">
                              ₹1,18,351.70
                            </span>
                          </div>
                        </div>
                      </div>
                    )}

                    {activeIdx === 4 && (
                      <div className="space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 font-mono text-xs text-[#10B981]">
                            <ShieldCheck className="h-4 w-4" />
                            Deterministic Bilingual Gate
                          </span>
                          <div className="flex items-center gap-2">
                            <Badge variant="emerald" className="font-mono text-[10px]">
                              number_check: PASS
                            </Badge>
                            <Badge variant="emerald" className="font-mono text-[10px]">
                              Qwen3Guard: Safe
                            </Badge>
                          </div>
                        </div>

                        <div className="rounded-xl border border-[#1E293B] bg-[#0D111A] p-4">
                          <div className="mb-2 flex items-center justify-between font-mono text-[10px] text-slate-400">
                            <span>TEMPLATE: config/messages_hi.yaml · SETTLEMENT</span>
                            <span className="text-[#EAB308]">state: queued (HITL lock)</span>
                          </div>
                          <p className="font-hindi text-sm leading-relaxed text-slate-100">
                            रमेश पटेल जी, आपकी पर्ची KT-20413 (2026-12-03) — शरबती गेहूं (41.8 क्विंटल @ ₹3,150.00/क्विंटल) का कच्चा हिसाब तैयार है: शुद्ध देय राशि ₹1,18,351.70। मुनीम जी की मंज़ूरी के बाद भुगतान जारी किया जाएगा।
                          </p>
                        </div>

                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                          <div className="rounded-xl border border-[#1E293B] bg-[#0D111A] p-3 text-xs">
                            <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-[#EAB308]">
                              <Lock className="h-3.5 w-3.5" /> SQLite BEGIN IMMEDIATE
                            </div>
                            <p className="mt-1 text-slate-400">
                              Atomically locks <code className="text-slate-200">status=&apos;PAID&apos;</code> &amp; recovers advance <code className="text-slate-200">A-0912</code>. Second click gets HTTP 409.
                            </p>
                          </div>
                          <div className="rounded-xl border border-[#1E293B] bg-[#0D111A] p-3 text-xs">
                            <div className="flex items-center gap-1.5 font-mono text-[11px] font-semibold text-[#10B981]">
                              <FileSpreadsheet className="h-3.5 w-3.5" /> Tally / Marg Export
                            </div>
                            <p className="mt-1 text-slate-400">
                              Every settled case exports clean rule-by-rule rows via <code className="text-slate-200">/cases/{`{id}`}/export.csv</code>.
                            </p>
                          </div>
                        </div>
                      </div>
                    )}
                  </motion.div>
                </AnimatePresence>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
