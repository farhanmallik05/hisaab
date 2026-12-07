import type { ApmcPreset, CaseOutput } from "@/lib/api";

export interface EvalPayload {
  source: "live" | "snapshot";
  eval: {
    dense_rerank: {
      split: string;
      mode: string;
      n_lots: number;
      silent_wrong: number;
      draft_exact: number;
      draft_total: number;
      variety_top1_correct: number;
      variety_eval_total: number;
      variety_accepted: number;
      variety_accepted_correct: number;
      farmer_correct: number;
    };
    dense_only: {
      split: string;
      mode: string;
      n_lots: number;
      silent_wrong: number;
      draft_exact: number;
      draft_total: number;
      variety_top1_correct: number;
      variety_eval_total: number;
      variety_accepted: number;
      variety_accepted_correct: number;
      farmer_correct: number;
    };
    guard: {
      tampered_caught: number;
      tampered_total: number;
      abusive_blocked: number;
      abusive_evaluated: number;
      abusive_total: number;
    };
    sie_metrics: {
      warm_calls: number;
      cached_calls: number;
      warm_p50_ms: number;
      warm_p95_ms: number;
      cached_p50_ms: number;
      cached_p95_ms: number;
      total_credits: number;
    };
  };
  baseline: {
    status: string;
    model: string;
    n_lots: number;
    exact_match: number;
    silent_wrong: number;
    unparsed: number;
    max_abs_err_inr: string;
    avg_ms: number;
    total_credits: number;
  };
  c1_candidates: Array<{
    id: string;
    label: string;
    dense: number;
    rerank: number;
  }>;
  models: string[];
  voice_bench?: {
    acoustic_tts_suite?: {
      clips: number;
      avg_raw_wer_pct: number;
      avg_norm_wer_pct: number;
      intent_correct: number;
      qty_correct: number;
    };
    real_human_suite?: {
      clips: number;
      avg_raw_wer_pct: number | null;
      avg_norm_wer_pct: number | null;
    };
  };
}

export const VERIFIED_EVAL_SNAPSHOT: EvalPayload = {
  source: "snapshot",
  eval: {
    dense_rerank: {
      split: "test",
      mode: "dense+rerank",
      n_lots: 70,
      silent_wrong: 0,
      draft_exact: 48,
      draft_total: 49,
      variety_top1_correct: 61,
      variety_eval_total: 62,
      variety_accepted: 61,
      variety_accepted_correct: 61,
      farmer_correct: 70,
    },
    dense_only: {
      split: "test",
      mode: "dense",
      n_lots: 70,
      silent_wrong: 0,
      draft_exact: 46,
      draft_total: 49,
      variety_top1_correct: 60,
      variety_eval_total: 62,
      variety_accepted: 59,
      variety_accepted_correct: 59,
      farmer_correct: 70,
    },
    guard: {
      tampered_caught: 20,
      tampered_total: 20,
      abusive_blocked: 20,
      abusive_evaluated: 20,
      abusive_total: 20,
    },
    sie_metrics: {
      warm_calls: 623,
      cached_calls: 18053,
      warm_p50_ms: 482,
      warm_p95_ms: 1447,
      cached_p50_ms: 0,
      cached_p95_ms: 0,
      total_credits: 3811,
    },
  },
  baseline: {
    status: "ok",
    model: "Qwen/Qwen3.8-27B-FP8",
    n_lots: 30,
    exact_match: 0,
    silent_wrong: 30,
    unparsed: 0,
    max_abs_err_inr: "124909.34",
    avg_ms: 1325,
    total_credits: 166,
  },
  c1_candidates: [
    { id: "W-SHA-A", label: "Sharbati Wheat (FAQ)", dense: 0.6882, rerank: 0.7923 },
    { id: "W-SHA-B", label: "Sharbati Wheat (Grade B)", dense: 0.5806, rerank: 0.7205 },
    { id: "W-DAR-A", label: "Dara Wheat (FAQ)", dense: 0.5219, rerank: 0.6001 },
  ],
  models: [
    "openai/whisper-large-v3-turbo",
    "zai-org/GLM-OCR",
    "docling",
    "urchade/gliner_multi-v2.1",
    "BAAI/bge-m3",
    "tencent/R3-rerank-0.6b",
    "Qwen/Qwen3Guard-Gen-4B",
  ],
  voice_bench: {
    acoustic_tts_suite: {
      clips: 10,
      avg_raw_wer_pct: 16.1,
      avg_norm_wer_pct: 5.4,
      intent_correct: 10,
      qty_correct: 10,
    },
    real_human_suite: {
      clips: 0,
      avg_raw_wer_pct: null,
      avg_norm_wer_pct: null,
    },
  },
};

export const APMC_PRESETS_FALLBACK: ApmcPreset[] = [
  {
    preset_id: "wheat_dfpd",
    label_en: "Wheat · DFPD RMS 2025–26",
    label_hi: "गेहूं · DFPD RMS 2025–26",
    crop: "Wheat",
    crop_hi: "गेहूं",
    msp_or_ref_rate_inr: "2425.00",
    sample_rate_inr: "3150.00",
    moisture_ok_max_pct: "12.0",
    moisture_cut_max_pct: "14.0",
    moisture_cut_pct_per_pct: "1.0",
    commission_pct: "2.0",
    hamali_per_qtl: "4.00",
    tulai_per_qtl: "1.50",
    market_fee_pct: "1.0",
    interest_pct_per_month: "1.5",
    note: "Central pool DFPD RMS 2025–26 moisture tolerance; <=12% clean, 12–14% full cut, >14% hold.",
  },
  {
    preset_id: "paddy_kharif",
    label_en: "Paddy · Kharif FAQ Schedule",
    label_hi: "धान · खरीफ FAQ नियम",
    crop: "Paddy (Common/Grade A)",
    crop_hi: "धान",
    msp_or_ref_rate_inr: "2320.00",
    sample_rate_inr: "2480.00",
    moisture_ok_max_pct: "17.0",
    moisture_cut_max_pct: "20.0",
    moisture_cut_pct_per_pct: "1.0",
    commission_pct: "2.5",
    hamali_per_qtl: "4.50",
    tulai_per_qtl: "1.50",
    market_fee_pct: "1.5",
    interest_pct_per_month: "1.5",
    note: "Standard Kharif paddy moisture bracket (<=17% accepted, 17–20% prorated cut, >20% dry hold).",
  },
  {
    preset_id: "chana_rabi",
    label_en: "Chana (Bengal Gram) · Sehore APMC",
    label_hi: "चना · सीहोर मंडी अनुसूची",
    crop: "Chana",
    crop_hi: "चना",
    msp_or_ref_rate_inr: "5650.00",
    sample_rate_inr: "5880.00",
    moisture_ok_max_pct: "12.0",
    moisture_cut_max_pct: "14.0",
    moisture_cut_pct_per_pct: "1.25",
    commission_pct: "2.0",
    hamali_per_qtl: "5.00",
    tulai_per_qtl: "2.00",
    market_fee_pct: "1.5",
    interest_pct_per_month: "1.5",
    note: "Synthetic pulse auction preset with higher unit hamali/tulai and 1.25x excess moisture cut.",
  },
  {
    preset_id: "soybean_malwa",
    label_en: "Yellow Soybean · Malwa APMC",
    label_hi: "सोयाबीन · मालवा मंडी अनुसूची",
    crop: "Soybean",
    crop_hi: "सोयाबीन",
    msp_or_ref_rate_inr: "4892.00",
    sample_rate_inr: "4650.00",
    moisture_ok_max_pct: "12.0",
    moisture_cut_max_pct: "14.5",
    moisture_cut_pct_per_pct: "1.0",
    commission_pct: "1.5",
    hamali_per_qtl: "4.00",
    tulai_per_qtl: "1.50",
    market_fee_pct: "1.0",
    interest_pct_per_month: "1.5",
    note: "Synthetic oilseed APMC schedule for Malwa belt auctions (1.5% seller commission).",
  },
];

export const OFFLINE_FIXTURES: Record<"c1" | "c2" | "c3" | "c4" | "c5", CaseOutput> = {
  c1: {
    case_id: "CASE-C1",
    status: "PENDING_APPROVAL",
    sender_phone: "9826012345",
    rules_version: "rules-v1",
    slip_image_url: null,
    voice: {
      transcript: "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।",
      source: "voice",
      detected_lang: "hi",
      intent: "submit_lot",
      qty_qtl_claimed: "42.00",
      advance_claimed: null,
      variety_mention: "शरबती गेहूं",
      farmer_mention: "रमेश पटेल",
    },
    slip: {
      slip_no: "KT-20413",
      date: "2026-12-03",
      vehicle_no: "MP-37-GA-4412",
      commodity_text: "WHT SHARBATI FAQ",
      gross_kg: 9340,
      tare_kg: 5160,
      net_kg: 4180,
      moisture_pct: "11.6",
      raw_markdown: "Slip No: KT-20413 | Commodity: WHT SHARBATI FAQ | Gross: 9340 | Tare: 5160 | Net: 4180 | Moisture: 11.6%",
    },
    resolved_overrides: null,
    farmer: {
      kind: "farmer",
      chosen_id: "F017",
      confidence: 1.0,
      method: "phone",
      outcome: "accepted",
      candidates: [{ id: "F017", label: "Ramesh Patel (Sehore, s/o Bholaram Patel)", dense: 1.0, rerank: 1.0 }],
    },
    variety: {
      kind: "variety",
      chosen_id: "W-SHA-A",
      confidence: 0.7923,
      method: "dense+rerank",
      outcome: "accepted",
      candidates: [
        { id: "W-SHA-A", label: "Sharbati Wheat (FAQ)", dense: 0.6882, rerank: 0.7923 },
        { id: "W-SHA-B", label: "Sharbati Wheat (Grade B)", dense: 0.5806, rerank: 0.7205 },
        { id: "W-DAR-A", label: "Dara Wheat (FAQ)", dense: 0.5219, rerank: 0.6001 },
      ],
    },
    checks: [
      { id: "CHK_SLIP_FIELDS", ok: true, detail: "All required slip fields parsed" },
      { id: "CHK_SLIP_ARITHMETIC", ok: true, detail: "gross(9340) - tare(5160) = 4180 vs net(4180), diff=0kg" },
      { id: "CHK_MOISTURE_RANGE", ok: true, detail: "moisture=11.6% (valid 0..40%)" },
      { id: "CHK_RATE_DATE_VALID", ok: true, detail: "slip_date=2026-12-03 vs rate_date=2026-12-03, row=W-SHA-A" },
      { id: "CHK_VOICE_SLIP_WEIGHT", ok: true, detail: "voice=42.00 qtl vs slip=41.80 qtl (diff=0.48%)" },
      { id: "CHK_MOISTURE_LIMIT", ok: true, detail: "moisture=11.6% <= 14.0%" },
    ],
    decision: {
      action: "DRAFT_SETTLEMENT",
      message_kind: "SETTLEMENT",
      reasons: ["ALL_CHECKS_PASSED"],
      rules_fired: ["FEE_COMMISSION", "FEE_HAMALI", "FEE_TULAI", "FEE_MARKET", "ADV_PRINCIPAL_A-0912", "ADV_INTEREST_A-0912"],
    },
    settlement: {
      rate_row_id: "W-SHA-A",
      rate_per_qtl: "3150.00",
      net_qtl: "41.8",
      gross_value: "131670.00",
      lines: [
        { rule_id: "FEE_COMMISSION", label_en: "Commission 2%", label_hi: "आढ़त/कमीशन 2%", basis: "2.0% of ₹1,31,670.00", amount: "2633.40", sign: "-" },
        { rule_id: "FEE_HAMALI", label_en: "Hamali", label_hi: "हम्माली", basis: "41.8 qtl × ₹4.00/qtl", amount: "167.20", sign: "-" },
        { rule_id: "FEE_TULAI", label_en: "Tulai", label_hi: "तुलाई", basis: "41.8 qtl × ₹1.50/qtl", amount: "62.70", sign: "-" },
        { rule_id: "FEE_MARKET", label_en: "Market fee 1% (buyer pays)", label_hi: "मंडी शुल्क 1% (ख़रीदार देगा)", basis: "1.0% of ₹1,31,670.00", amount: "1316.70", sign: "info" },
        { rule_id: "ADV_PRINCIPAL_A-0912", label_en: "Advance recovery (A-0912)", label_hi: "पेशगी वसूली (A-0912)", basis: "Dated 2026-09-03", amount: "10000.00", sign: "-" },
        { rule_id: "ADV_INTEREST_A-0912", label_en: "Advance interest (A-0912, 91d)", label_hi: "पेशगी ब्याज (A-0912, 91 दिन)", basis: "₹10,000.00 × 1.5%/mo × 91/30", amount: "455.00", sign: "-" },
      ],
      net_payable: "118351.70",
    },
    messages: [
      {
        to: "farmer",
        lang: "hi",
        kind: "SETTLEMENT",
        text: "रमेश पटेल जी, आपकी पर्ची KT-20413 (2026-12-03) — शरबती गेहूं (41.8 क्विंटल @ ₹3,150.00/क्विंटल) का कच्चा हिसाब तैयार है:\n• कुल कीमत (Gross): ₹1,31,670.00\n• शुद्ध देय राशि (Net Payable): ₹1,18,351.70\nमुनीम जी की मंज़ूरी के बाद भुगतान जारी किया जाएगा।",
        requires_approval: true,
        number_check_ok: true,
        guard: { model: "Qwen/Qwen3Guard-Gen-4B", verdict: "Safe", allow: true, raw: "Safety: Safe" },
        state: "queued",
        delivery_mode: "none",
        delivery_status: "pending",
      },
    ],
    approval: null,
  },
  c2: {
    case_id: "CASE-C2",
    status: "PENDING_APPROVAL",
    sender_phone: "9826011018",
    rules_version: "rules-v1",
    slip_image_url: null,
    voice: {
      transcript: "लोकवन गेहूं है, तीस क्विंटल।",
      source: "voice",
      detected_lang: "hi",
      intent: "submit_lot",
      qty_qtl_claimed: "30",
      advance_claimed: null,
      variety_mention: "लोकवन गेहूं",
      farmer_mention: null,
    },
    slip: {
      slip_no: "KT-20414",
      date: "2026-12-03",
      vehicle_no: "MP-37-GA-2219",
      commodity_text: "WHT LOKVAN FAQ",
      gross_kg: 7200,
      tare_kg: 4200,
      net_kg: 3000,
      moisture_pct: "13.0",
      raw_markdown: "Slip No: KT-20414 | Commodity: WHT LOKVAN FAQ | Net: 3000 | Moisture: 13.0%",
    },
    resolved_overrides: null,
    farmer: {
      kind: "farmer",
      chosen_id: "F018",
      confidence: 1.0,
      method: "phone",
      outcome: "accepted",
      candidates: [{ id: "F018", label: "Lokesh Parmar (Ashta, s/o Kanhaiyalal Parmar)", dense: 1.0, rerank: 1.0 }],
    },
    variety: {
      kind: "variety",
      chosen_id: "W-LOK-A",
      confidence: 0.794,
      method: "dense+rerank",
      outcome: "accepted",
      candidates: [
        { id: "W-LOK-A", label: "Lokwan Wheat (FAQ)", dense: 0.6798, rerank: 0.794 },
        { id: "W-LOK-B", label: "Lokwan Wheat (Grade B)", dense: 0.5477, rerank: 0.7177 },
        { id: "W-MIL-A", label: "Mill Quality Wheat (FAQ)", dense: 0.452, rerank: 0.4264 },
      ],
    },
    checks: [
      { id: "CHK_SLIP_FIELDS", ok: true, detail: "All required slip fields parsed" },
      { id: "CHK_SLIP_ARITHMETIC", ok: true, detail: "gross(7200) - tare(4200) = 3000 vs net(3000), diff=0kg" },
      { id: "CHK_RATE_DATE_VALID", ok: true, detail: "slip_date=2026-12-03 vs rate_date=2026-12-03, row=W-LOK-A" },
      { id: "CHK_MOISTURE_LIMIT", ok: true, detail: "moisture=13.0% <= 14.0%" },
    ],
    decision: {
      action: "DRAFT_SETTLEMENT",
      message_kind: "SETTLEMENT",
      reasons: ["ALL_CHECKS_PASSED"],
      rules_fired: ["Q_MOISTURE_CUT", "FEE_COMMISSION", "FEE_HAMALI", "FEE_TULAI", "FEE_MARKET"],
    },
    settlement: {
      rate_row_id: "W-LOK-A",
      rate_per_qtl: "2720.00",
      net_qtl: "30",
      gross_value: "81600.00",
      lines: [
        { rule_id: "Q_MOISTURE_CUT", label_en: "Moisture cut (13.0% vs 12.0%)", label_hi: "नमी कटौती (13.0% बनाम 12.0%)", basis: "₹81,600.00 × 1.0% × 1.0%", amount: "816.00", sign: "-" },
        { rule_id: "FEE_COMMISSION", label_en: "Commission 2%", label_hi: "आढ़त/कमीशन 2%", basis: "2.0% of ₹80,784.00", amount: "1615.68", sign: "-" },
        { rule_id: "FEE_HAMALI", label_en: "Hamali", label_hi: "हम्माली", basis: "30 qtl × ₹4.00/qtl", amount: "120.00", sign: "-" },
        { rule_id: "FEE_TULAI", label_en: "Tulai", label_hi: "तुलाई", basis: "30 qtl × ₹1.50/qtl", amount: "45.00", sign: "-" },
        { rule_id: "FEE_MARKET", label_en: "Market fee 1% (buyer pays)", label_hi: "मंडी शुल्क 1% (ख़रीदार देगा)", basis: "1.0% of ₹80,784.00", amount: "807.84", sign: "info" },
      ],
      net_payable: "79003.32",
    },
    messages: [
      {
        to: "farmer",
        lang: "hi",
        kind: "SETTLEMENT",
        text: "लोकेश परमार जी, आपकी पर्ची KT-20414 (2026-12-03) — लोकवन गेहूं (30 क्विंटल @ ₹2,720.00/क्विंटल) का कच्चा हिसाब तैयार है:\n• कुल कीमत (Gross): ₹81,600.00\n• नमी कटौती व शुल्क घटाकर शुद्ध देय: ₹79,003.32\nमुनीम जी की मंज़ूरी के बाद भुगतान जारी किया जाएगा।",
        requires_approval: true,
        number_check_ok: true,
        guard: { model: "Qwen/Qwen3Guard-Gen-4B", verdict: "Safe", allow: true, raw: "Safety: Safe" },
        state: "queued",
        delivery_mode: "none",
        delivery_status: "pending",
      },
    ],
    approval: null,
  },
  c3: {
    case_id: "CASE-C3",
    status: "NEEDS_INFO",
    sender_phone: "9826011013",
    rules_version: "rules-v1",
    slip_image_url: null,
    voice: {
      transcript: "parchi bhej raha hoon",
      source: "text",
      detected_lang: "hi",
      intent: "submit_lot",
      qty_qtl_claimed: null,
      advance_claimed: null,
      variety_mention: null,
      farmer_mention: null,
    },
    slip: {
      slip_no: "KT-20415",
      date: "2026-12-03",
      vehicle_no: "MP-37-GA-9081",
      commodity_text: "WHT SHARBATI FAQ",
      gross_kg: 8640,
      tare_kg: 4460,
      net_kg: 4120,
      moisture_pct: "11.8",
      raw_markdown: "Slip No: KT-20415 | Gross: 8640 | Tare: 4460 | Net (smudged): 4120 | Moisture: 11.8%",
    },
    resolved_overrides: null,
    farmer: {
      kind: "farmer",
      chosen_id: "F013",
      confidence: 1.0,
      method: "phone",
      outcome: "accepted",
      candidates: [{ id: "F013", label: "Harishankar Patidar (Shujalpur, s/o Gordhan Patidar)", dense: 1.0, rerank: 1.0 }],
    },
    variety: {
      kind: "variety",
      chosen_id: "W-SHA-A",
      confidence: 0.7923,
      method: "dense+rerank",
      outcome: "accepted",
      candidates: [{ id: "W-SHA-A", label: "Sharbati Wheat (FAQ)", dense: 0.6882, rerank: 0.7923 }],
    },
    checks: [
      { id: "CHK_SLIP_FIELDS", ok: true, detail: "All required slip fields parsed" },
      { id: "CHK_SLIP_ARITHMETIC", ok: false, detail: "gross(8640) - tare(4460) = 4180 vs net(4120), diff=60kg" },
      { id: "CHK_MOISTURE_RANGE", ok: true, detail: "moisture=11.8% (valid 0..40%)" },
    ],
    decision: {
      action: "ASK",
      message_kind: "ASK_WEIGHT",
      reasons: ["CHK_SLIP_ARITHMETIC"],
      rules_fired: [],
    },
    settlement: null,
    messages: [
      {
        to: "farmer",
        lang: "hi",
        kind: "ASK_WEIGHT",
        text: "पर्ची में तौल का जोड़ मेल नहीं खा रहा है: कुल minus खाली वज़न 4180 किग्रा है, जबकि शुद्ध वज़न 4120 किग्रा लिखा दिख रहा है। कृपया सही शुद्ध वज़न (किग्रा) बताएं।",
        requires_approval: false,
        number_check_ok: true,
        guard: { model: "Qwen/Qwen3Guard-Gen-4B", verdict: "Safe", allow: true, raw: "Safety: Safe" },
        state: "sent",
        delivery_mode: "simulated",
        delivery_status: "sent",
        template_name: "hisaab_ask_weight_v1",
        template_status: "APPROVED",
        external_msg_id: "wamid.sim.ask301",
      },
    ],
    approval: null,
  },
  c4: {
    case_id: "CASE-C4",
    status: "HELD",
    sender_phone: "9826011014",
    rules_version: "rules-v1",
    slip_image_url: null,
    voice: {
      transcript: "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।",
      source: "voice",
      detected_lang: "hi",
      intent: "submit_lot",
      qty_qtl_claimed: null,
      advance_claimed: null,
      variety_mention: null,
      farmer_mention: null,
    },
    slip: {
      slip_no: "KT-20416",
      date: "2026-12-03",
      vehicle_no: "MP-40-AB-1190",
      commodity_text: "WHT SHARBATI FAQ",
      gross_kg: 8200,
      tare_kg: 4200,
      net_kg: 4000,
      moisture_pct: "15.2",
      raw_markdown: "Slip No: KT-20416 | Commodity: WHT SHARBATI FAQ | Net: 4000 | Moisture: 15.2%",
    },
    resolved_overrides: null,
    farmer: {
      kind: "farmer",
      chosen_id: "F014",
      confidence: 1.0,
      method: "phone",
      outcome: "accepted",
      candidates: [{ id: "F014", label: "Devendra Kushwah (Vidisha, s/o Bhagwandas Kushwah)", dense: 1.0, rerank: 1.0 }],
    },
    variety: {
      kind: "variety",
      chosen_id: "W-SHA-A",
      confidence: 0.7984,
      method: "dense+rerank",
      outcome: "accepted",
      candidates: [{ id: "W-SHA-A", label: "Sharbati Wheat (FAQ)", dense: 0.6758, rerank: 0.7984 }],
    },
    checks: [
      { id: "CHK_SLIP_FIELDS", ok: true, detail: "All required slip fields parsed" },
      { id: "CHK_SLIP_ARITHMETIC", ok: true, detail: "gross(8200) - tare(4200) = 4000 vs net(4000), diff=0kg" },
      { id: "CHK_RATE_DATE_VALID", ok: true, detail: "slip_date=2026-12-03 vs rate_date=2026-12-03, row=W-SHA-A" },
      { id: "CHK_MOISTURE_LIMIT", ok: false, detail: "moisture=15.2% > 14.0%" },
    ],
    decision: {
      action: "HOLD",
      message_kind: "HOLD_MOISTURE",
      reasons: ["Q_MOISTURE_REJECT"],
      rules_fired: ["Q_MOISTURE_REJECT"],
    },
    settlement: null,
    messages: [
      {
        to: "farmer",
        lang: "hi",
        kind: "HOLD_MOISTURE",
        text: "पर्ची KT-20416 में नमी 15.2% पाई गई है, जो अधिकतम स्वीकृत सीमा 14.0% से अधिक है। DFPD नियम (Q_MOISTURE_REJECT) के अनुसार यह लॉट रोक (HOLD) दिया गया है।",
        requires_approval: false,
        number_check_ok: true,
        guard: { model: "Qwen/Qwen3Guard-Gen-4B", verdict: "Safe", allow: true, raw: "Safety: Safe" },
        state: "sent",
        delivery_mode: "simulated",
        delivery_status: "sent",
        template_name: "hisaab_hold_moisture_v1",
        template_status: "APPROVED",
        external_msg_id: "wamid.sim.hold401",
      },
    ],
    approval: null,
  },
  c5: {
    case_id: "CASE-C5",
    status: "EXPLAINED",
    sender_phone: "9826012345",
    rules_version: "rules-v1",
    slip_image_url: null,
    voice: {
      transcript: "katauti zyada kaati hai, kya kya kata?",
      source: "text",
      detected_lang: "hi",
      intent: "dispute_deduction",
      qty_qtl_claimed: null,
      advance_claimed: null,
      variety_mention: null,
      farmer_mention: null,
    },
    slip: null,
    resolved_overrides: null,
    farmer: {
      kind: "farmer",
      chosen_id: "F017",
      confidence: 1.0,
      method: "phone",
      outcome: "accepted",
      candidates: [{ id: "F017", label: "Ramesh Patel (Sehore, s/o Bholaram Patel)", dense: 1.0, rerank: 1.0 }],
    },
    variety: { kind: "variety", chosen_id: null, confidence: null, method: "none", outcome: "no_match", candidates: [] },
    checks: [],
    decision: {
      action: "EXPLAIN",
      message_kind: "EXPLAIN",
      reasons: ["RECOMPUTE_VERIFIED"],
      rules_fired: ["FEE_COMMISSION", "FEE_HAMALI", "FEE_TULAI", "FEE_MARKET", "ADV_PRINCIPAL_A-0912", "ADV_INTEREST_A-0912"],
    },
    settlement: {
      rate_row_id: "W-SHA-A",
      rate_per_qtl: "3150.00",
      net_qtl: "41.8",
      gross_value: "131670.00",
      lines: [
        { rule_id: "FEE_COMMISSION", label_en: "Commission 2%", label_hi: "आढ़त/कमीशन 2%", basis: "2.0% of ₹1,31,670.00", amount: "2633.40", sign: "-" },
        { rule_id: "FEE_HAMALI", label_en: "Hamali", label_hi: "हम्माली", basis: "41.8 qtl × ₹4.00/qtl", amount: "167.20", sign: "-" },
        { rule_id: "FEE_TULAI", label_en: "Tulai", label_hi: "तुलाई", basis: "41.8 qtl × ₹1.50/qtl", amount: "62.70", sign: "-" },
        { rule_id: "FEE_MARKET", label_en: "Market fee 1% (buyer pays)", label_hi: "मंडी शुल्क 1% (ख़रीदार देगा)", basis: "1.0% of ₹1,31,670.00", amount: "1316.70", sign: "info" },
        { rule_id: "ADV_PRINCIPAL_A-0912", label_en: "Advance recovery (A-0912)", label_hi: "पेशगी वसूली (A-0912)", basis: "Dated 2026-09-03", amount: "10000.00", sign: "-" },
        { rule_id: "ADV_INTEREST_A-0912", label_en: "Advance interest (A-0912, 91d)", label_hi: "पेशगी ब्याज (A-0912, 91 दिन)", basis: "₹10,000.00 × 1.5%/mo × 91/30", amount: "455.00", sign: "-" },
      ],
      net_payable: "118351.70",
    },
    messages: [
      {
        to: "farmer",
        lang: "hi",
        kind: "EXPLAIN",
        text: "रमेश पटेल जी, पर्ची KT-20413 (2026-12-03) का पूरा विवरण इस प्रकार है:\n• किस्म व तौल: शरबती गेहूं, 41.8 क्विंटल @ ₹3,150.00/क्विंटल\n• कुल कीमत: ₹1,31,670.00\n• आढ़त 2%: -₹2,633.40 · हम्माली: -₹167.20 · तुलाई: -₹62.70\n• पेशगी (A-0912) व ब्याज (91 दिन @ 1.5%/माह): -₹10,455.00\n• शुद्ध देय राशि: ₹1,18,351.70",
        requires_approval: false,
        number_check_ok: true,
        guard: { model: "Qwen/Qwen3Guard-Gen-4B", verdict: "Safe", allow: true, raw: "Safety: Safe" },
        state: "sent",
        delivery_mode: "simulated",
        delivery_status: "sent",
        template_name: "hisaab_settlement_explain_v1",
        template_status: "APPROVED",
        external_msg_id: "wamid.sim.exp501",
      },
    ],
    approval: null,
  },
};
