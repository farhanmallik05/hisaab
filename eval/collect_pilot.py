"""Field pilot ingestion & verification tool for real mandi audio & weighbridge slips.

Records metadata cleanly in `data/voice_real/manifest.jsonl` without fabricating
human field samples. Supports:
  1. `register`: register a real human voice clip + slip image + reference Hindi transcript.
  2. `evaluate`: run SIE Whisper ASR + GLM-OCR slip parser + optional reference WER check.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from engine.numerals_hi import normalize_text
from engine.sie import ocr_image, transcribe
from engine.slip import parse_slip_markdown, validate_slip
from eval.voice_bench import word_error_rate

REAL_DIR = Path("data/voice_real")
MANIFEST_PATH = REAL_DIR / "manifest.jsonl"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register_sample(
    *,
    sample_id: str,
    audio_path: Path,
    ref_transcript: str,
    dialect: str,
    environment: str,
    slip_path: Path | None = None,
    weighbridge_vendor: str = "",
) -> dict:
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    REAL_DIR.mkdir(parents=True, exist_ok=True)
    record = {
        "sample_id": sample_id,
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "audio_rel": str(audio_path),
        "audio_sha256": _sha256_file(audio_path),
        "ref_transcript": ref_transcript.strip(),
        "dialect": dialect,
        "environment": environment,
        "slip_rel": str(slip_path) if slip_path else None,
        "slip_sha256": _sha256_file(slip_path) if slip_path and slip_path.exists() else None,
        "weighbridge_vendor": weighbridge_vendor,
    }
    with MANIFEST_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def evaluate_real_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        return {
            "clips": 0,
            "avg_raw_wer_pct": None,
            "avg_norm_wer_pct": None,
            "slips_parsed": 0,
            "results": [],
        }

    records = [
        json.loads(line)
        for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    results = []
    raw_wers: list[float] = []
    norm_wers: list[float] = []
    slips_parsed = 0

    for rec in records:
        ap = Path(rec["audio_rel"])
        ext = ap.suffix.lstrip(".") or "ogg"
        hyp = transcribe(ap.read_bytes(), fmt=ext)
        ref = rec["ref_transcript"]
        raw_wer = word_error_rate(ref.split(), hyp.split()) * 100.0
        norm_wer = word_error_rate(normalize_text(ref).split(), normalize_text(hyp).split()) * 100.0
        raw_wers.append(raw_wer)
        norm_wers.append(norm_wer)

        slip_ok: bool | None = None
        if rec.get("slip_rel") and Path(rec["slip_rel"]).exists():
            sp = Path(rec["slip_rel"])
            s_ext = "png" if sp.suffix.lower() == ".png" else "jpeg"
            parsed = parse_slip_markdown(ocr_image(sp.read_bytes(), fmt=s_ext))
            checks = {c.id: c.ok for c in validate_slip(parsed)}
            slip_ok = bool(checks.get("CHK_SLIP_FIELDS") and checks.get("CHK_SLIP_ARITHMETIC"))
            slips_parsed += 1

        results.append(
            {
                "sample_id": rec["sample_id"],
                "dialect": rec["dialect"],
                "raw_wer_pct": round(raw_wer, 2),
                "norm_wer_pct": round(norm_wer, 2),
                "slip_ok": slip_ok,
            }
        )

    return {
        "clips": len(results),
        "avg_raw_wer_pct": round(sum(raw_wers) / len(raw_wers), 2) if raw_wers else None,
        "avg_norm_wer_pct": round(sum(norm_wers) / len(norm_wers), 2) if norm_wers else None,
        "slips_parsed": slips_parsed,
        "results": results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Hisaab field pilot capture & evaluation utility")
    sub = parser.add_subparsers(dest="cmd", required=True)

    reg = sub.add_parser("register", help="Register a real audio clip + optional weighbridge slip")
    reg.add_argument("--id", required=True)
    reg.add_argument("--audio", type=Path, required=True)
    reg.add_argument("--ref", required=True, help="Verbatim Hindi/dialect ground-truth transcript")
    reg.add_argument("--dialect", default="malwi")
    reg.add_argument("--env", default="mandi_auction_yard")
    reg.add_argument("--slip", type=Path, default=None)
    reg.add_argument("--vendor", default="")

    sub.add_parser("evaluate", help="Evaluate all registered real field samples in data/voice_real/")
    args = parser.parse_args()

    if args.cmd == "register":
        rec = register_sample(
            sample_id=args.id,
            audio_path=args.audio,
            ref_transcript=args.ref,
            dialect=args.dialect,
            environment=args.env,
            slip_path=args.slip,
            weighbridge_vendor=args.vendor,
        )
        print(json.dumps(rec, ensure_ascii=False, indent=2))
    elif args.cmd == "evaluate":
        print(json.dumps(evaluate_real_manifest(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
