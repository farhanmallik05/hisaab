import { readFile } from "node:fs/promises";
import path from "node:path";
import { LandingShell } from "@/components/landing/LandingShell";
import { type EvalPayload, VERIFIED_EVAL_SNAPSHOT } from "@/lib/demo-fixtures";

export const dynamic = "force-dynamic";

async function loadInitialEval(): Promise<EvalPayload> {
  const upstream =
    process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
  try {
    const res = await fetch(`${upstream}/eval`, {
      cache: "no-store",
      signal: AbortSignal.timeout(1500),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.eval && data.baseline) {
        return {
          source: "live",
          eval: data.eval,
          baseline: data.baseline,
          c1_candidates: data.c1_candidates ?? VERIFIED_EVAL_SNAPSHOT.c1_candidates,
          models: data.models ?? VERIFIED_EVAL_SNAPSHOT.models,
        };
      }
    }
  } catch {
    // Fallback cleanly
  }

  try {
    const evalPath = path.resolve(process.cwd(), "../eval/results/eval_summary.json");
    const basePath = path.resolve(process.cwd(), "../eval/results/baseline_summary.json");
    const [evalRaw, baseRaw] = await Promise.all([
      readFile(evalPath, "utf-8"),
      readFile(basePath, "utf-8"),
    ]);
    return {
      source: "snapshot",
      eval: JSON.parse(evalRaw),
      baseline: JSON.parse(baseRaw),
      c1_candidates: VERIFIED_EVAL_SNAPSHOT.c1_candidates,
      models: VERIFIED_EVAL_SNAPSHOT.models,
    };
  } catch {
    return VERIFIED_EVAL_SNAPSHOT;
  }
}

export default async function LandingPage() {
  const evalData = await loadInitialEval();
  return <LandingShell initialEval={evalData} />;
}
