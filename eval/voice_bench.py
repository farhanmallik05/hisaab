from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from engine.numerals_hi import normalize_text
from engine.sie import transcribe
from engine.voice import extract_voice_facts
from eval.make_voice import synthesize_ogg


@dataclass(frozen=True)
class VoiceCase:
    clip_id: str
    condition: str
    voice: str
    rate: str
    pitch: str
    noise_amp: float
    phone_band: bool
    bitrate: str
    transcript_ref: str
    expected_intent: str
    expected_qty_qtl: str | None


BENCH_CASES: list[VoiceCase] = [
    VoiceCase(
        "V01", "clean_male", "hi-IN-MadhurNeural", "+0%", "+0Hz", 0.0, False, "24k",
        "नमस्ते, मैं रमेश पटेल। आज का शरबती गेहूं तुल गया है, करीब बयालीस क्विंटल। पर्ची भेज रहा हूँ।",
        "submit_lot", "42",
    ),
    VoiceCase(
        "V02", "clean_female", "hi-IN-SwaraNeural", "+0%", "+0Hz", 0.0, False, "24k",
        "लोकवन गेहूं है, तीस क्विंटल।",
        "submit_lot", "30",
    ),
    VoiceCase(
        "V03", "clean_male_no_qty", "hi-IN-MadhurNeural", "+0%", "+0Hz", 0.0, False, "24k",
        "माल तुल गया है, थोड़ा गीला है, पर्ची भेज रहा हूँ।",
        "submit_lot", None,
    ),
    VoiceCase(
        "V04", "fast_female_+18pct", "hi-IN-SwaraNeural", "+18%", "+0Hz", 0.0, False, "24k",
        "नमस्ते मुनीम जी, दारा गेहूं सत्ताईस क्विंटल तुलवाया है, पर्ची भेज रही हूँ।",
        "submit_lot", "27",
    ),
    VoiceCase(
        "V05", "slow_low_pitch_male", "hi-IN-MadhurNeural", "-12%", "-4Hz", 0.0, False, "24k",
        "मेरा मिल क्वालिटी गेहूं पैंतालीस क्विंटल तौला है।",
        "submit_lot", "45",
    ),
    VoiceCase(
        "V06", "noisy_phone_band_fraction", "hi-IN-SwaraNeural", "+0%", "+0Hz", 0.015, True, "16k",
        "भाई जी साढ़े अड़तीस क्विंटल मालवराज गेहूं की पर्ची भेज रही हूँ।",
        "submit_lot", "38.5",
    ),
    VoiceCase(
        "V07", "noisy_opus16k_male", "hi-IN-MadhurNeural", "+5%", "+0Hz", 0.012, False, "16k",
        "मुनीम जी बत्तीस क्विंटल ड्यूरम गेहूं है, आज का भाव लगाना।",
        "submit_lot", "32",
    ),
    VoiceCase(
        "V08", "clean_advance_query", "hi-IN-SwaraNeural", "+0%", "+0Hz", 0.0, False, "24k",
        "मेरे खाते में पिछला एडवांस कितना बाकी बचा है?",
        "advance_request", None,
    ),
    VoiceCase(
        "V09", "fast_dispute_query", "hi-IN-MadhurNeural", "+15%", "+0Hz", 0.0, False, "24k",
        "कटौती ज़्यादा काटी है, क्या क्या कटा बताओ?",
        "dispute_deduction", None,
    ),
    VoiceCase(
        "V10", "noisy_settlement_query", "hi-IN-SwaraNeural", "+0%", "+0Hz", 0.015, True, "16k",
        "मेरे पिछले हफ्ते के गेहूं का पूरा हिसाब कितना बना?",
        "settlement_query", None,
    ),
]


def _wer(ref: str, hyp: str) -> float:
    clean = lambda s: [w for w in re.sub(r"[.,।?!;:\"'()\[\]{}]", " ", s).split() if w]
    r = clean(ref)
    h = clean(hyp)
    if not r:
        return 0.0
    dp = [[0] * (len(h) + 1) for _ in range(len(r) + 1)]
    for i in range(len(r) + 1):
        dp[i][0] = i
    for j in range(len(h) + 1):
        dp[0][j] = j
    for i in range(1, len(r) + 1):
        for j in range(1, len(h) + 1):
            cost = 0 if r[i - 1] == h[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)
    return dp[len(r)][len(h)] / len(r)


def _norm_eval_text(text: str) -> str:
    n = normalize_text(text.lower())
    n = re.sub(r"\b(?:क्विंटल|कुंतल|quintals?)\b", "qtl", n)
    n = n.replace("हूँ", "हूं").replace("ज़", "ज").replace("फ़", "फ")
    return n


def run_voice_benchmark(
    out_dir: Path = Path("data/eval_voice"),
    real_dir: Path = Path("data/voice_real"),
    summary_path: Path = Path("eval/results/voice_bench_summary.json"),
    regenerate: bool = False,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    results: list[dict[str, Any]] = []
    manifest_rows: list[dict[str, Any]] = []

    for case in BENCH_CASES:
        ogg_path = out_dir / f"{case.clip_id}.ogg"
        if regenerate or not ogg_path.exists():
            synthesize_ogg(
                case.transcript_ref,
                ogg_path,
                voice=case.voice,
                rate=case.rate,
                pitch=case.pitch,
                noise_amp=case.noise_amp,
                phone_band=case.phone_band,
                bitrate=case.bitrate,
            )
        audio = ogg_path.read_bytes()
        hyp = transcribe(audio, fmt="ogg")
        facts = extract_voice_facts(audio_bytes=audio, audio_fmt="ogg")

        raw_w = _wer(case.transcript_ref, hyp)
        norm_w = _wer(_norm_eval_text(case.transcript_ref), _norm_eval_text(hyp))
        intent_ok = facts.intent == case.expected_intent
        if case.expected_qty_qtl is None:
            qty_ok = facts.qty_qtl_claimed is None
        else:
            qty_ok = facts.qty_qtl_claimed is not None and facts.qty_qtl_claimed == Decimal(case.expected_qty_qtl)

        manifest_rows.append(
            {
                "clip_id": case.clip_id,
                "condition": case.condition,
                "voice": case.voice,
                "file": str(ogg_path).replace("\\", "/"),
                "ref": case.transcript_ref,
                "expected_intent": case.expected_intent,
                "expected_qty_qtl": case.expected_qty_qtl,
            }
        )
        results.append(
            {
                "clip_id": case.clip_id,
                "condition": case.condition,
                "ref": case.transcript_ref,
                "hyp": hyp,
                "raw_wer_pct": round(raw_w * 100, 1),
                "norm_wer_pct": round(norm_w * 100, 1),
                "intent_expected": case.expected_intent,
                "intent_got": facts.intent,
                "intent_ok": intent_ok,
                "qty_expected_qtl": case.expected_qty_qtl,
                "qty_got_qtl": str(facts.qty_qtl_claimed) if facts.qty_qtl_claimed is not None else None,
                "qty_ok": qty_ok,
            }
        )

    (out_dir / "manifest.json").write_text(json.dumps(manifest_rows, indent=2, ensure_ascii=False), encoding="utf-8")

    # Optional real human voice clips (data/voice_real/manifest.json)
    real_rows: list[dict[str, Any]] = []
    real_manifest = real_dir / "manifest.json"
    if real_manifest.exists():
        for entry in json.loads(real_manifest.read_text(encoding="utf-8")):
            clip_file = real_dir / entry["filename"]
            if not clip_file.exists():
                continue
            fmt = clip_file.suffix.lstrip(".").lower() or "ogg"
            audio = clip_file.read_bytes()
            hyp = transcribe(audio, fmt=fmt)
            facts = extract_voice_facts(audio_bytes=audio, audio_fmt=fmt)
            real_rows.append(
                {
                    "clip_id": entry["clip_id"],
                    "ref": entry["transcript"],
                    "hyp": hyp,
                    "raw_wer_pct": round(_wer(entry["transcript"], hyp) * 100, 1),
                    "norm_wer_pct": round(_wer(_norm_eval_text(entry["transcript"]), _norm_eval_text(hyp)) * 100, 1),
                    "intent_got": facts.intent,
                }
            )

    n = len(results)
    payload: dict[str, Any] = {
        "acoustic_tts_suite": {
            "clips": n,
            "avg_raw_wer_pct": round(sum(r["raw_wer_pct"] for r in results) / n, 1) if n else 0.0,
            "avg_norm_wer_pct": round(sum(r["norm_wer_pct"] for r in results) / n, 1) if n else 0.0,
            "intent_correct": sum(1 for r in results if r["intent_ok"]),
            "qty_correct": sum(1 for r in results if r["qty_ok"]),
            "results": results,
        },
        "real_human_suite": {
            "clips": len(real_rows),
            "avg_raw_wer_pct": round(sum(r["raw_wer_pct"] for r in real_rows) / len(real_rows), 1) if real_rows else None,
            "avg_norm_wer_pct": round(sum(r["norm_wer_pct"] for r in real_rows) / len(real_rows), 1) if real_rows else None,
            "results": real_rows,
        },
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main() -> None:
    env_path = Path(".env")
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

    parser = argparse.ArgumentParser(description="Run 10-clip multi-condition Hindi ASR & slot benchmark")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate TTS + ffmpeg audio clips")
    args = parser.parse_args()
    out = run_voice_benchmark(regenerate=args.regenerate)
    s = out["acoustic_tts_suite"]
    print(
        f"VoiceBench ({s['clips']} clips): raw_wer={s['avg_raw_wer_pct']}% "
        f"norm_wer={s['avg_norm_wer_pct']}% intent={s['intent_correct']}/{s['clips']} qty={s['qty_correct']}/{s['clips']}"
    )


if __name__ == "__main__":
    main()
