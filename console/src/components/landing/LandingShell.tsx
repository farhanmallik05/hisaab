"use client";

import { useEffect, useState } from "react";
import { JudgeSandbox } from "@/components/landing/JudgeSandbox";
import { LenisProvider } from "@/components/landing/LenisProvider";
import { NavbarAndHero } from "@/components/landing/NavbarAndHero";
import { ProofAndPositioning } from "@/components/landing/ProofAndPositioning";
import { XRayPipeline } from "@/components/landing/XRayPipeline";
import type { EvalPayload } from "@/lib/demo-fixtures";

export function LandingShell({ initialEval }: { initialEval: EvalPayload }) {
  const [evalData, setEvalData] = useState<EvalPayload>(initialEval);

  useEffect(() => {
    let active = true;
    fetch("/api/eval", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data: EvalPayload | null) => {
        if (active && data?.eval && data?.baseline) {
          setEvalData(data);
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  return (
    <LenisProvider>
      <div className="min-h-screen bg-[#090B10] text-slate-100 selection:bg-[#EAB308] selection:text-[#090B10]">
        <NavbarAndHero evalData={evalData} />
        <main>
          <XRayPipeline />
          <JudgeSandbox />
          <ProofAndPositioning evalData={evalData} />
        </main>
      </div>
    </LenisProvider>
  );
}
