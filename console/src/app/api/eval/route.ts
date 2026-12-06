import { readFile } from "node:fs/promises";
import path from "node:path";
import { NextResponse } from "next/server";
import { VERIFIED_EVAL_SNAPSHOT } from "@/lib/demo-fixtures";

const UPSTREAM_API =
  process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

export async function GET() {
  try {
    const res = await fetch(`${UPSTREAM_API}/eval`, {
      cache: "no-store",
      signal: AbortSignal.timeout(2500),
    });
    if (res.ok) {
      const data = await res.json();
      if (data.eval && data.baseline) {
        return NextResponse.json({
          source: "live",
          eval: data.eval,
          baseline: data.baseline,
          c1_candidates: data.c1_candidates ?? VERIFIED_EVAL_SNAPSHOT.c1_candidates,
          models: data.models ?? VERIFIED_EVAL_SNAPSHOT.models,
        });
      }
    }
  } catch {
    // Fallback cleanly to disk files or verified snapshot
  }

  try {
    const evalPath = path.resolve(process.cwd(), "../eval/results/eval_summary.json");
    const basePath = path.resolve(process.cwd(), "../eval/results/baseline_summary.json");
    const [evalRaw, baseRaw] = await Promise.all([
      readFile(evalPath, "utf-8"),
      readFile(basePath, "utf-8"),
    ]);
    return NextResponse.json({
      source: "snapshot",
      eval: JSON.parse(evalRaw),
      baseline: JSON.parse(baseRaw),
      c1_candidates: VERIFIED_EVAL_SNAPSHOT.c1_candidates,
      models: VERIFIED_EVAL_SNAPSHOT.models,
    });
  } catch {
    return NextResponse.json(VERIFIED_EVAL_SNAPSHOT);
  }
}
