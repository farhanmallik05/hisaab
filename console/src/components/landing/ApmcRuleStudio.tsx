"use client";

import { motion, useReducedMotion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Coins, MessageSquareWarning, ShieldCheck, SlidersHorizontal, Sprout } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/primitives";
import { type ApmcPreset, fetchRulePresets, fmtInr } from "@/lib/api";
import { APMC_PRESETS_FALLBACK } from "@/lib/demo-fixtures";

function round2(n: number): number {
  return Math.round((n + Number.EPSILON) * 100) / 100;
}

export function ApmcRuleStudio() {
  const prefersReduced = useReducedMotion();
  const [presets, setPresets] = useState<ApmcPreset[]>(APMC_PRESETS_FALLBACK);
  const [selectedId, setSelectedId] = useState<string>(APMC_PRESETS_FALLBACK[0].preset_id);
  const [qtyQtl, setQtyQtl] = useState<number>(41.8);
  const [moisturePct, setMoisturePct] = useState<number>(11.6);
  const [openAdvanceInr, setOpenAdvanceInr] = useState<number>(35000);
  const [enablePartialCap, setEnablePartialCap] = useState<boolean>(true);
  const [partialCapInr, setPartialCapInr] = useState<number>(15000);

  useEffect(() => {
    let active = true;
    fetchRulePresets()
      .then((res) => {
        if (active && res && res.presets.length > 0) {
          setPresets(res.presets);
        }
      })
      .catch(() => {
        // Fallback preset table stays active seamlessly
      });
    return () => {
      active = false;
    };
  }, []);

  const preset = useMemo(
    () => presets.find((p) => p.preset_id === selectedId) ?? presets[0],
    [presets, selectedId]
  );

  const sim = useMemo(() => {
    const rate = Number(preset.sample_rate_inr);
    const okMax = Number(preset.moisture_ok_max_pct);
    const cutMax = Number(preset.moisture_cut_max_pct);
    const mult = Number(preset.moisture_cut_pct_per_pct);
    const commPct = Number(preset.commission_pct);
    const hamaliRate = Number(preset.hamali_per_qtl);
    const tulaiRate = Number(preset.tulai_per_qtl);
    const marketPct = Number(preset.market_fee_pct);

    const gross = round2(qtyQtl * rate);
    const moistureHeld = moisturePct > cutMax;
    const excessPct = moisturePct > okMax && !moistureHeld ? round2(moisturePct - okMax) : 0;
    const moistureCut = excessPct > 0 ? round2((gross * excessPct * mult) / 100) : 0;

    const commission = round2((gross * commPct) / 100);
    const hamali = round2(qtyQtl * hamaliRate);
    const tulai = round2(qtyQtl * tulaiRate);
    const marketFeeInfo = round2((gross * marketPct) / 100);
    const beforeAdvance = round2(gross - moistureCut - commission - hamali - tulai);

    const recoveredAdvance = enablePartialCap
      ? Math.min(openAdvanceInr, partialCapInr)
      : openAdvanceInr;
    const rolloverInr = round2(Math.max(0, openAdvanceInr - recoveredAdvance));
    const netPayable = round2(beforeAdvance - recoveredAdvance);
    const carryForwardHold = netPayable < 0;

    return {
      rate,
      okMax,
      cutMax,
      gross,
      moistureHeld,
      excessPct,
      moistureCut,
      commission,
      hamali,
      tulai,
      marketFeeInfo,
      recoveredAdvance,
      rolloverInr,
      netPayable,
      carryForwardHold,
    };
  }, [preset, qtyQtl, moisturePct, openAdvanceInr, enablePartialCap, partialCapInr]);

  const smsPreview = `[Hisaab PREVIEW] ${preset.crop_hi} (${qtyQtl.toFixed(1)} qtl @ ${fmtInr(sim.rate)}/qtl): शुद्ध देय ${fmtInr(sim.netPayable)} · पेशगी वसूली ${fmtInr(sim.recoveredAdvance)} · शेष ${fmtInr(sim.rolloverInr)}`;

  return (
    <section
      id="mandi-studio"
      className="scroll-mt-20 border-b border-[#1E293B] bg-[#0B0E15] py-16 sm:py-24"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6">
        <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[#1E293B] pb-6">
          <div>
            <span className="font-mono text-[11px] font-medium uppercase tracking-widest text-[#EAB308]">
              02.5 · Multi-Crop APMC Studio &amp; Rollover Rules
            </span>
            <h2 className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              Configurable Mandi Schedules &amp; Partial Advance Settlement
            </h2>
            <p className="mt-2 max-w-2xl text-sm text-slate-400">
              Switch commodity schedules without touching Python code. Test moisture cuts, DFPD holds, and negotiated partial advance deductions with rollover tracking in real time.
            </p>
          </div>
          <Badge variant="emerald" className="font-mono text-[10px]">
            GET /rules/presets · EXACT PAISA ROUND_HALF_UP
          </Badge>
        </div>

        {/* Animated Crop Preset Selector */}
        <div className="mt-6 flex flex-wrap gap-2" role="tablist" aria-label="APMC Crop Rule Presets">
          {presets.map((item) => {
            const active = item.preset_id === preset.preset_id;
            return (
              <button
                key={item.preset_id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setSelectedId(item.preset_id);
                  const midMoisture = Number(item.moisture_ok_max_pct) - 0.4;
                  setMoisturePct(Number(midMoisture.toFixed(1)));
                }}
                className={`relative rounded-xl border px-3.5 py-2 text-left text-xs transition ${
                  active
                    ? "border-amber-500/60 text-white"
                    : "border-[#1E293B] bg-[#11151E] text-slate-400 hover:border-slate-600 hover:text-slate-200"
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="crop-preset-pill"
                    transition={{ type: "spring", stiffness: 360, damping: 32 }}
                    className="absolute inset-0 rounded-xl bg-amber-500/10"
                  />
                )}
                <span className="relative flex items-center gap-2 font-medium">
                  <Sprout className={`h-3.5 w-3.5 ${active ? "text-[#EAB308]" : "text-slate-400"}`} />
                  <span>{item.label_en}</span>
                </span>
              </button>
            );
          })}
        </div>

        <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left Controls (5 cols) */}
          <div className="space-y-4 rounded-2xl border border-[#1E293B] bg-[#11151E] p-5 lg:col-span-5">
            <div className="flex items-center justify-between border-b border-[#1E293B] pb-3">
              <span className="flex items-center gap-2 text-xs font-semibold text-white">
                <SlidersHorizontal className="h-4 w-4 text-[#EAB308]" />
                Lot &amp; Negotiation Controls
              </span>
              <span className="font-mono text-[11px] text-amber-300">
                MSP/Ref {fmtInr(preset.msp_or_ref_rate_inr)}/qtl
              </span>
            </div>

            <div>
              <div className="flex justify-between text-xs">
                <label htmlFor="studio-qty" className="text-slate-300">
                  Net Weighbridge Quantity
                </label>
                <span className="font-mono text-white">{qtyQtl.toFixed(1)} qtl</span>
              </div>
              <input
                id="studio-qty"
                type="range"
                min={5}
                max={65}
                step={0.2}
                value={qtyQtl}
                onChange={(e) => setQtyQtl(Number(e.target.value))}
                className="mt-2 w-full accent-[#EAB308]"
              />
            </div>

            <div>
              <div className="flex justify-between text-xs">
                <label htmlFor="studio-moisture" className="text-slate-300">
                  Slip Moisture Reading (Clean &le; {sim.okMax}%, Hold &gt; {sim.cutMax}%)
                </label>
                <span
                  className={`font-mono font-semibold ${
                    sim.moistureHeld
                      ? "text-rose-400"
                      : sim.excessPct > 0
                        ? "text-[#EAB308]"
                        : "text-[#10B981]"
                  }`}
                >
                  {moisturePct.toFixed(1)}%
                </span>
              </div>
              <input
                id="studio-moisture"
                type="range"
                min={9}
                max={22}
                step={0.1}
                value={moisturePct}
                onChange={(e) => setMoisturePct(Number(e.target.value))}
                className="mt-2 w-full accent-[#EAB308]"
              />
            </div>

            <div className="rounded-xl border border-[#1E293B] bg-[#090B10] p-3.5">
              <div className="flex items-center justify-between gap-2">
                <label htmlFor="studio-open-adv" className="flex items-center gap-1.5 text-xs font-medium text-slate-200">
                  <Coins className="h-3.5 w-3.5 text-[#EAB308]" />
                  Farmer Open Advance Principal
                </label>
                <span className="font-mono text-xs text-amber-300">{fmtInr(openAdvanceInr)}</span>
              </div>
              <input
                id="studio-open-adv"
                type="range"
                min={0}
                max={140000}
                step={5000}
                value={openAdvanceInr}
                onChange={(e) => setOpenAdvanceInr(Number(e.target.value))}
                className="mt-2 w-full accent-[#EAB308]"
              />

              <div className="mt-3 flex items-center justify-between border-t border-[#1E293B] pt-3">
                <label htmlFor="studio-partial-toggle" className="text-xs text-slate-300">
                  Apply Munim <code className="font-mono text-[11px] text-amber-300">partial_recovery_inr</code> Cap
                </label>
                <input
                  id="studio-partial-toggle"
                  type="checkbox"
                  checked={enablePartialCap}
                  onChange={(e) => setEnablePartialCap(e.target.checked)}
                  className="h-4 w-4 accent-[#EAB308]"
                />
              </div>

              {enablePartialCap && (
                <div className="mt-2.5">
                  <div className="flex justify-between text-[11px]">
                    <span className="text-slate-400">Recovered Today Cap</span>
                    <span className="font-mono text-emerald-300">{fmtInr(partialCapInr)}</span>
                  </div>
                  <input
                    aria-label="Recovered today partial advance cap"
                    type="range"
                    min={0}
                    max={Math.max(10000, openAdvanceInr)}
                    step={2500}
                    value={partialCapInr}
                    onChange={(e) => setPartialCapInr(Number(e.target.value))}
                    className="mt-1.5 w-full accent-[#10B981]"
                  />
                </div>
              )}
            </div>

            <p className="text-[11px] leading-relaxed text-slate-400">{preset.note}</p>
          </div>

          {/* Right Deterministic Ledger & SMS Resilience Preview (7 cols) */}
          <div className="space-y-4 lg:col-span-7">
            <motion.div
              key={`${preset.preset_id}-${sim.moistureHeld ? "hold" : "ok"}-${sim.carryForwardHold ? "cf" : "pos"}`}
              initial={prefersReduced ? false : { opacity: 0.9, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: prefersReduced ? 0 : 0.16 }}
              className="rounded-2xl border border-[#1E293B] bg-[#11151E] p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#1E293B] pb-3">
                <div>
                  <span className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                    {preset.label_hi}
                  </span>
                  <div className="text-sm font-semibold text-white">
                    Deterministic Settlement Breakdown
                  </div>
                </div>
                {sim.moistureHeld ? (
                  <Badge variant="crimson" className="font-mono">
                    <AlertTriangle className="h-3 w-3" />
                    HELD · MOISTURE &gt; {sim.cutMax}%
                  </Badge>
                ) : sim.carryForwardHold ? (
                  <Badge variant="crimson" className="font-mono">
                    <AlertTriangle className="h-3 w-3" />
                    HOLD_CARRY_FORWARD (ENABLE PARTIAL CAP)
                  </Badge>
                ) : (
                  <Badge variant="emerald" className="font-mono">
                    <CheckCircle2 className="h-3 w-3" />
                    {sim.excessPct > 0 ? "MOISTURE CUT · READY" : "CLEAN · PENDING APPROVAL"}
                  </Badge>
                )}
              </div>

              <div className="mt-4 space-y-2 font-mono text-xs">
                <div className="flex justify-between text-slate-200">
                  <span>GROSS ({qtyQtl.toFixed(1)} qtl × {fmtInr(sim.rate)})</span>
                  <span className="font-semibold text-white">{fmtInr(sim.gross)}</span>
                </div>
                {sim.excessPct > 0 && (
                  <div className="flex justify-between text-amber-300">
                    <span>MOISTURE_CUT ({sim.excessPct.toFixed(1)}% excess × {preset.moisture_cut_pct_per_pct})</span>
                    <span>-{fmtInr(sim.moistureCut)}</span>
                  </div>
                )}
                <div className="flex justify-between text-slate-400">
                  <span>APMC FEES (Comm {preset.commission_pct}% + Hamali + Tulai)</span>
                  <span>-{fmtInr(round2(sim.commission + sim.hamali + sim.tulai))}</span>
                </div>
                <div className="flex justify-between text-slate-400">
                  <span>FEE_MARKET ({preset.market_fee_pct}% buyer-paid info)</span>
                  <span>{fmtInr(sim.marketFeeInfo)} info</span>
                </div>
                <div className="flex justify-between text-amber-300">
                  <span>ADV_PRINCIPAL_RECOVERED ({enablePartialCap ? "Partial Cap" : "Full"})</span>
                  <span>-{fmtInr(sim.recoveredAdvance)}</span>
                </div>
                {sim.rolloverInr > 0 && (
                  <div className="flex justify-between text-sky-300">
                    <span>ADV_ROLLOVER_OPEN (kept active in SQL ledger)</span>
                    <span>{fmtInr(sim.rolloverInr)} rollover</span>
                  </div>
                )}

                <div className="mt-3 flex items-center justify-between border-t border-[#1E293B] pt-3">
                  <span className="text-xs font-semibold text-slate-300">NET PAYABLE TO FARMER</span>
                  <span
                    className={`font-mono text-xl font-bold ${
                      sim.moistureHeld || sim.carryForwardHold ? "text-rose-400" : "text-[#10B981]"
                    }`}
                  >
                    {sim.moistureHeld ? "HELD" : fmtInr(sim.netPayable)}
                  </span>
                </div>
              </div>
            </motion.div>

            {/* Operational Resilience Guarantees */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-xl border border-[#1E293B] bg-[#11151E] p-3.5">
                <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-amber-300">
                  <MessageSquareWarning className="h-3.5 w-3.5" />
                  WA Blocked Template &rarr; SMS Fallback
                </div>
                <p className="mt-2 font-devanagari text-[11px] leading-relaxed text-slate-300">
                  {smsPreview}
                </p>
              </div>

              <div className="rounded-xl border border-[#1E293B] bg-[#11151E] p-3.5">
                <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Degraded SIE &amp; Multi-Vendor Slip Guard
                </div>
                <p className="mt-2 text-[11px] leading-relaxed text-slate-400">
                  Tolerant parsers normalize RST / Laden / Empty / Moist % receipts; upstream timeouts queue cleanly to <code className="font-mono text-amber-300">NEEDS_INFO</code> instead of HTTP 500.
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
