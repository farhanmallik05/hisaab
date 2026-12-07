"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { ArrowLeft, ArrowRight, Compass, ExternalLink, Sparkles, X } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";
import { Badge } from "@/components/ui/primitives";

export interface TourStep {
  id: string;
  targetId: string;
  stepNum: string;
  title: string;
  tag: string;
  description: string;
  proofPoint: string;
  ctaHref?: string;
  ctaLabel?: string;
}

export const ONBOARDING_STEPS: TourStep[] = [
  {
    id: "hero",
    targetId: "top-hero",
    stepNum: "01",
    title: "Zero-LLM-Math Determinism",
    tag: "ARCHITECTURE OVERVIEW",
    description:
      "7 specialist SIE models extract Hindi speech, thermal parchi OCR, and variety candidates. Python Decimal computes every rupee, cut, and advance interest—never an LLM.",
    proofPoint: "0/70 silent wrong answers on verified lot evaluation; 100% ±₹1 draft precision where rules clear.",
  },
  {
    id: "xray",
    targetId: "xray-pipeline",
    stepNum: "02",
    title: "Messy Intake to Guarded Outbox",
    tag: "5-STAGE X-RAY PIPELINE",
    description:
      "Scroll or click stages 01–05 to watch tilted thermal slip OCR repair ('934O → 9340'), parallel Whisper+Docling perception, R3-reranker margin calibration, and Qwen3Guard.",
    proofPoint: "number_check intercepts swapped gross/net digits or fabricated Hindi number words before send.",
  },
  {
    id: "sandbox",
    targetId: "judge-sandbox",
    stepNum: "03",
    title: "Interactive C1–C5 & Atomic Race",
    tag: "LIVE EXECUTION SANDBOX",
    description:
      "Execute real settlement cases, fire concurrent double-approvals to trigger atomic SQLite/Postgres 409 Conflict rejection, and test adversarial red-team text payloads.",
    proofPoint: "Every state change writes an immutable case_events audit row and transaction ID.",
  },
  {
    id: "studio",
    targetId: "mandi-studio",
    stepNum: "04",
    title: "Multi-Crop Rules & Partial Rollover",
    tag: "APMC RULE ENGINE",
    description:
      "Switch rule schedules across Wheat DFPD, Kharif Paddy, Sehore Chana, and Malwa Soybean. Simulate partial advance recovery with automatic rollover balance tracking.",
    proofPoint: "Degraded SIE timeouts queue safely to NEEDS_INFO; blocked WhatsApp templates emit SMS fallback.",
  },
  {
    id: "console",
    targetId: "sie-proof",
    stepNum: "05",
    title: "Munim Workbench & Audit Export",
    tag: "PRODUCTION CONSOLE",
    description:
      "Inspect the operator console with optional signed session protection, immutable OCR overrides with rule recomputation, and instant CSV/thermal receipt exports.",
    proofPoint: "Ready to explore the operator queue directly in /console.",
    ctaHref: "/console",
    ctaLabel: "Open Munim Console",
  },
];

export function OnboardingTour({
  open,
  stepIndex,
  onOpenChange,
  onStepChange,
}: {
  open: boolean;
  stepIndex: number;
  onOpenChange: (next: boolean) => void;
  onStepChange: (nextIndex: number) => void;
}) {
  const prefersReduced = useReducedMotion();
  const safeIdx = Math.max(0, Math.min(stepIndex, ONBOARDING_STEPS.length - 1));
  const step = ONBOARDING_STEPS[safeIdx];

  useEffect(() => {
    if (!open || typeof document === "undefined") return;
    const el = document.getElementById(step.targetId);
    if (el) {
      el.scrollIntoView({
        behavior: prefersReduced ? "auto" : "smooth",
        block: "start",
      });
    }
  }, [open, step.targetId, prefersReduced]);

  useEffect(() => {
    if (!open || typeof window === "undefined") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onOpenChange(false);
      } else if (e.key === "ArrowRight") {
        onStepChange(Math.min(ONBOARDING_STEPS.length - 1, safeIdx + 1));
      } else if (e.key === "ArrowLeft") {
        onStepChange(Math.max(0, safeIdx - 1));
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, safeIdx, onOpenChange, onStepChange]);

  const progressPct = ((safeIdx + 1) / ONBOARDING_STEPS.length) * 100;

  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex flex-col items-end gap-2 sm:bottom-6 sm:right-6">
      <AnimatePresence mode="wait">
        {open ? (
          <motion.aside
            key="tour-dock"
            aria-label="Hisaab interactive guided tour"
            initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 18, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={prefersReduced ? { opacity: 0 } : { opacity: 0, y: 12, scale: 0.97 }}
            transition={{ type: "spring", stiffness: 320, damping: 28 }}
            className="pointer-events-auto w-[min(92vw,390px)] overflow-hidden rounded-2xl border border-amber-500/40 bg-[#11151E]/95 shadow-2xl shadow-black/70 backdrop-blur-md"
          >
            {/* Progress Track */}
            <div className="h-1 w-full bg-[#1E293B]">
              <motion.div
                className="h-full bg-[#EAB308]"
                animate={{ width: `${progressPct}%` }}
                transition={{ duration: prefersReduced ? 0 : 0.25 }}
              />
            </div>

            <div className="p-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Badge variant="gold" className="font-mono text-[10px]">
                    TOUR {step.stepNum}/0{ONBOARDING_STEPS.length}
                  </Badge>
                  <span className="font-mono text-[10px] tracking-wider text-slate-400">
                    {step.tag}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenChange(false)}
                  aria-label="Close guided tour"
                  className="rounded-md p-1 text-slate-400 transition hover:bg-[#171D29] hover:text-white focus-visible:outline-2 focus-visible:outline-[#EAB308]"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <AnimatePresence mode="wait">
                <motion.div
                  key={step.id}
                  initial={prefersReduced ? { opacity: 1 } : { opacity: 0, x: 8 }}
                  animate={{ opacity: 1, x: 0 }}
                  exit={prefersReduced ? { opacity: 0 } : { opacity: 0, x: -8 }}
                  transition={{ duration: prefersReduced ? 0 : 0.18 }}
                  className="mt-3"
                >
                  <h3 className="text-sm font-semibold text-white">{step.title}</h3>
                  <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                    {step.description}
                  </p>
                  <div className="mt-2.5 rounded-lg border border-emerald-500/25 bg-[#090B10]/90 px-2.5 py-2 text-[11px] leading-relaxed text-emerald-300">
                    <span className="font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                      Verified Proof ·{" "}
                    </span>
                    {step.proofPoint}
                  </div>
                </motion.div>
              </AnimatePresence>

              {/* Step Dots + Controls */}
              <div className="mt-4 flex items-center justify-between gap-2 border-t border-[#1E293B] pt-3">
                <div className="flex items-center gap-1.5" role="tablist" aria-label="Tour steps">
                  {ONBOARDING_STEPS.map((item, idx) => (
                    <button
                      key={item.id}
                      type="button"
                      role="tab"
                      aria-selected={idx === safeIdx}
                      aria-label={`Jump to step ${idx + 1}: ${item.title}`}
                      onClick={() => onStepChange(idx)}
                      className={`h-2 rounded-full transition-all focus-visible:outline-2 focus-visible:outline-[#EAB308] ${
                        idx === safeIdx ? "w-5 bg-[#EAB308]" : "w-2 bg-slate-600 hover:bg-slate-400"
                      }`}
                    />
                  ))}
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    disabled={safeIdx === 0}
                    onClick={() => onStepChange(Math.max(0, safeIdx - 1))}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#1E293B] bg-[#171D29] px-2.5 py-1 text-[11px] font-medium text-slate-200 transition hover:border-slate-600 disabled:opacity-40"
                  >
                    <ArrowLeft className="h-3 w-3" />
                    Prev
                  </button>
                  {step.ctaHref ? (
                    <Link
                      href={step.ctaHref}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#EAB308] px-3 py-1 text-[11px] font-semibold text-[#090B10] transition hover:bg-amber-400"
                    >
                      {step.ctaLabel}
                      <ExternalLink className="h-3 w-3" />
                    </Link>
                  ) : (
                    <button
                      type="button"
                      onClick={() => onStepChange(Math.min(ONBOARDING_STEPS.length - 1, safeIdx + 1))}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#EAB308] px-3 py-1 text-[11px] font-semibold text-[#090B10] transition hover:bg-amber-400"
                    >
                      Next
                      <ArrowRight className="h-3 w-3" />
                    </button>
                  )}
                </div>
              </div>
            </div>
          </motion.aside>
        ) : (
          <motion.button
            key="tour-launcher"
            type="button"
            onClick={() => onOpenChange(true)}
            initial={prefersReduced ? { opacity: 1 } : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0 }}
            whileHover={prefersReduced ? undefined : { y: -2 }}
            whileTap={prefersReduced ? undefined : { scale: 0.98 }}
            className="pointer-events-auto inline-flex items-center gap-2 rounded-full border border-amber-500/40 bg-[#11151E]/95 px-3.5 py-2 text-xs font-medium text-slate-100 shadow-lg shadow-black/50 backdrop-blur-md transition hover:border-amber-400 hover:text-white focus-visible:outline-2 focus-visible:outline-[#EAB308]"
          >
            <Compass className="h-3.5 w-3.5 text-[#EAB308]" />
            <span>Guided Tour</span>
            <span className="inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
              <Sparkles className="h-2.5 w-2.5" />
              5 steps
            </span>
          </motion.button>
        )}
      </AnimatePresence>
    </div>
  );
}
