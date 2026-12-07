"use client";

import { useEffect, useState } from "react";
import { ApmcRuleStudio } from "@/components/landing/ApmcRuleStudio";
import { JudgeSandbox } from "@/components/landing/JudgeSandbox";
import { LenisProvider } from "@/components/landing/LenisProvider";
import { NavbarAndHero } from "@/components/landing/NavbarAndHero";
import { OnboardingTour } from "@/components/landing/OnboardingTour";
import { ProofAndPositioning } from "@/components/landing/ProofAndPositioning";
import { XRayPipeline } from "@/components/landing/XRayPipeline";
import type { EvalPayload } from "@/lib/demo-fixtures";

export function LandingShell({ initialEval }: { initialEval: EvalPayload }) {
  const [evalData, setEvalData] = useState<EvalPayload>(initialEval);
  const [tourOpen, setTourOpen] = useState(false);
  const [tourStep, setTourStep] = useState(0);

  useEffect(() => {
    let active = true;
    fetch("/api/eval", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: EvalPayload | null) => {
        if (active && data && data.eval) {
          setEvalData(data);
        }
      })
      .catch(() => {
        // Keep SSR verified snapshot silently
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <LenisProvider>
      <div className="min-h-screen bg-[#090B10] text-slate-100 selection:bg-[#EAB308] selection:text-[#090B10]">
        <NavbarAndHero
          evalData={evalData}
          onStartTour={() => {
            setTourStep(0);
            setTourOpen(true);
          }}
        />
        <main>
          <XRayPipeline />
          <JudgeSandbox />
          <ApmcRuleStudio />
          <ProofAndPositioning evalData={evalData} />
        </main>
        <OnboardingTour
          open={tourOpen}
          stepIndex={tourStep}
          onOpenChange={setTourOpen}
          onStepChange={setTourStep}
        />
      </div>
    </LenisProvider>
  );
}
