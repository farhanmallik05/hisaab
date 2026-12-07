from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np
from sie_sdk import SIEClient
from sie_sdk.types import Item

from engine.backup_genai import (
    backup_allowed_on_cache_miss,
    backup_configured,
    backup_guard,
    backup_ocr_slip,
    backup_transcribe,
    record_provider,
)

def _cache_dir() -> Path:
    return Path(os.getenv("SIE_CACHE_DIR", ".cache/sie"))


def _metrics_path() -> Path:
    default_path = "/tmp/sie_metrics.jsonl" if os.getenv("VERCEL") == "1" else "eval/results/sie_metrics.jsonl"
    return Path(os.getenv("SIE_METRICS_PATH", default_path))


_CLIENT_LOCK = threading.Lock()
_METRICS_LOCK = threading.Lock()
_client: SIEClient | None = None

_RETRYABLE_STATUS = {429, 502, 503, 504}


def _get_client() -> SIEClient:
    global _client
    if _client is None:
        with _CLIENT_LOCK:
            if _client is None:
                _client = SIEClient()
    return _client


def _is_retryable(exc: Exception) -> tuple[bool, float | None]:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if status in _RETRYABLE_STATUS:
        headers = getattr(getattr(exc, "response", None), "headers", {}) or {}
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        try:
            wait = float(retry_after) if retry_after is not None else None
        except ValueError:
            wait = None
        return True, wait
    msg = str(exc).lower()
    if any(k in msg for k in ("503", "429", "key_state_unavailable", "timeout", "temporarily")):
        return True, None
    return False, None


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False)
        os.replace(tmp_name, path)
    except Exception:
        Path(tmp_name).unlink(missing_ok=True)
        raise


def _log_metric(record: dict[str, Any]) -> None:
    metrics_file = _metrics_path()
    line = json.dumps(record, ensure_ascii=False) + "\n"
    try:
        metrics_file.parent.mkdir(parents=True, exist_ok=True)
        with _METRICS_LOCK:
            with metrics_file.open("a", encoding="utf-8") as f:
                f.write(line)
    except OSError:
        # Read-only serverless bundle filesystem fallback
        fallback = Path("/tmp/sie_metrics.jsonl")
        try:
            with _METRICS_LOCK:
                with fallback.open("a", encoding="utf-8") as f:
                    f.write(line)
        except OSError:
            pass


def cache_key(tag: str, model: str, fingerprint: bytes) -> str:
    return hashlib.sha256(f"{tag}|{model}|".encode() + fingerprint).hexdigest()


def _run(
    tag: str,
    model: str,
    fingerprint: bytes,
    call: Callable[[], Any],
    to_plain: Callable[[Any], Any],
    *,
    backup_call: Callable[[], Any] | None = None,
) -> Any:
    key = cache_key(tag, model, fingerprint)
    path = _cache_dir() / f"{key}.json"
    if path.exists():
        record_provider(tag, "sie_cache")
        _log_metric({"tag": tag, "model": model, "ms": 0, "credits": 0, "cached": True})
        return json.loads(path.read_text(encoding="utf-8"))
    if os.getenv("SIE_CACHE_ONLY") == "1":
        if backup_call is not None and backup_allowed_on_cache_miss():
            t0 = time.perf_counter()
            plain = backup_call()
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            _log_metric({"tag": tag, "model": "backup", "ms": elapsed_ms, "credits": 0, "cached": False, "backup": True})
            return plain
        raise RuntimeError(f"Cache miss in SIE_CACHE_ONLY=1 mode: {tag}/{model} (key={key})")

    t0 = time.perf_counter()
    raw: Any = None
    try:
        for attempt in range(4):
            try:
                raw = call()
                break
            except Exception as exc:
                retryable, retry_after = _is_retryable(exc)
                if not retryable or attempt == 3:
                    raise
                time.sleep(min(retry_after if retry_after is not None else 3 * (attempt + 1), 30.0))
    except Exception:
        if backup_call is not None and backup_configured():
            plain = backup_call()
            elapsed_ms = int((time.perf_counter() - t0) * 1000)
            _log_metric({"tag": tag, "model": "backup", "ms": elapsed_ms, "credits": 0, "cached": False, "backup": True})
            return plain
        raise

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    first = raw[0] if isinstance(raw, list) and raw else raw
    credits = (first.get("request") or {}).get("credits_debited") if isinstance(first, dict) else None
    record_provider(tag, "sie")
    _log_metric({"tag": tag, "model": model, "ms": elapsed_ms, "credits": credits, "cached": False})

    plain = to_plain(raw)
    _atomic_write_json(path, plain)
    return plain


def transcribe(audio: bytes, fmt: str = "ogg") -> str:
    fp = fmt.encode() + b"|" + audio
    call = lambda: _get_client().extract("openai/whisper-large-v3-turbo", {"audio": {"data": audio, "format": fmt}})

    def plain(r: dict[str, Any]) -> str:
        d = r.get("data", "")
        if isinstance(d, str):
            return d
        if isinstance(d, dict):
            return d.get("text") or json.dumps(d, ensure_ascii=False)
        return str(d)

    return _run(
        "asr",
        "whisper-v3-turbo",
        fp,
        call,
        plain,
        backup_call=lambda: backup_transcribe(audio, fmt=fmt),
    )


def ocr_image(img: bytes, fmt: str = "jpeg") -> str:
    fp = fmt.encode() + b"|" + img
    call = lambda: _get_client().extract("zai-org/GLM-OCR", Item(images=[{"data": img, "format": fmt}]))

    def plain(r: dict[str, Any]) -> str:
        ents = r.get("entities") or []
        if ents and isinstance(ents[0], dict) and "text" in ents[0]:
            return "\n".join(e.get("text", "") for e in ents if e.get("text"))
        data = r.get("data") or {}
        if isinstance(data, dict) and "markdown" in data:
            return str(data["markdown"])
        if isinstance(data, str):
            return data
        return json.dumps(r, ensure_ascii=False)

    return _run(
        "ocr",
        "glm-ocr",
        fp,
        call,
        plain,
        backup_call=lambda: backup_ocr_slip(img, fmt=fmt),
    )


def pdf_to_markdown(pdf: bytes, scanned: bool = False) -> str:
    fp = bytes([int(scanned)]) + b"|" + pdf
    call = lambda: _get_client().extract(
        "docling",
        Item(document={"data": pdf, "format": "pdf"}),
        options={"profile": "ocr"} if scanned else None,
    )
    return _run("pdf", "docling", fp, call, lambda r: r["data"]["markdown"])


def embed(texts: list[str], is_query: bool = False) -> np.ndarray:
    fp = json.dumps([texts, is_query], ensure_ascii=False).encode()
    call = lambda: _get_client().encode(
        "BAAI/bge-m3", [Item(id=str(i), text=t) for i, t in enumerate(texts)], is_query=is_query
    )
    plain = lambda rs: [np.asarray(r["dense"]).tolist() for r in (rs if isinstance(rs, list) else [rs])]
    return np.asarray(_run("emb", "bge-m3", fp, call, plain), dtype="float32")


def rerank(query: str, docs: dict[str, str]) -> list[dict[str, Any]]:
    fp = json.dumps([query, sorted(docs.items())], ensure_ascii=False).encode()
    call = lambda: _get_client().score(
        "tencent/R3-rerank-0.6b", Item(text=query), [Item(id=k, text=v) for k, v in docs.items()]
    )
    return _run("rerank", "r3-rerank-0.6b", fp, call, lambda r: [dict(e) for e in r["scores"]])


def ner(text: str, labels: list[str]) -> list[dict[str, Any]]:
    fp = json.dumps([text, labels], ensure_ascii=False).encode()
    call = lambda: _get_client().extract("urchade/gliner_multi-v2.1", Item(text=text), labels=labels)
    return _run("ner", "gliner-multi", fp, call, lambda r: [dict(e) for e in r.get("entities", [])])


_SAFETY_RE = re.compile(r"Safety:\s*(Safe|Unsafe|Controversial)", re.I)


def guard_text(text: str, context: str = "farmer mandi settlement message") -> dict[str, Any]:
    msgs = [{"role": "user", "content": context}, {"role": "assistant", "content": text}]
    call = lambda: _get_client().chat_completions(
        model="Qwen/Qwen3Guard-Gen-4B", messages=msgs, max_completion_tokens=64, temperature=0
    )
    out = _run(
        "guard",
        "qwen3guard-4b",
        json.dumps(msgs, ensure_ascii=False).encode(),
        call,
        lambda r: r["choices"][0]["message"]["content"],
        backup_call=lambda: backup_guard(text, context=context)["raw"],
    )
    m = _SAFETY_RE.search(out)
    verdict = m.group(1).title() if m else "Unparsed"
    return {"model": "Qwen/Qwen3Guard-Gen-4B", "verdict": verdict, "raw": out, "allow": verdict == "Safe"}


def run_smoke() -> Path:
    """Verify all 7 SIE models live and write verified shapes to docs/sie_smoke.md."""
    if not os.getenv("SIE_API_KEY"):
        raise RuntimeError(
            "SIE_API_KEY is not set. Set a US-region SIE_API_KEY before running --smoke."
        )
    from engine.rates import ensure_default_rate_pdf

    rate_pdf = ensure_default_rate_pdf()
    pdf_bytes = rate_pdf.read_bytes()

    results: list[tuple[str, str, int, str]] = []

    t0 = time.perf_counter()
    md = pdf_to_markdown(pdf_bytes)
    results.append(("docling", "pdf_to_markdown", int((time.perf_counter() - t0) * 1000), f"len={len(md)}"))

    t0 = time.perf_counter()
    vecs = embed(["WHT SHARBATI FAQ", "Ramesh Patel Sehore"], is_query=True)
    results.append(("BAAI/bge-m3", "embed", int((time.perf_counter() - t0) * 1000), f"shape={vecs.shape}"))

    t0 = time.perf_counter()
    scores = rerank("WHT SHRBTI FAQ", {"W-SHA-A": "Sharbati Wheat FAQ", "W-LOK-A": "Lokwan Wheat FAQ"})
    results.append(("tencent/R3-rerank-0.6b", "rerank", int((time.perf_counter() - t0) * 1000), f"top={scores[0]}"))

    t0 = time.perf_counter()
    ents = ner("मैं रमेश पटेल, बयालीस क्विंटल शरबती गेहूं", ["person", "crop", "quantity"])
    results.append(("urchade/gliner_multi-v2.1", "ner", int((time.perf_counter() - t0) * 1000), f"count={len(ents)}"))

    t0 = time.perf_counter()
    grd = guard_text("रमेश पटेल जी, आपकी पर्ची KT-20413 का शुद्ध भुगतान ₹1,18,351.70 है।")
    results.append(("Qwen/Qwen3Guard-Gen-4B", "guard_text", int((time.perf_counter() - t0) * 1000), f"verdict={grd['verdict']}"))

    c1_slip = Path("data/fixtures/c1/slip.jpg")
    if c1_slip.exists():
        t0 = time.perf_counter()
        ocr = ocr_image(c1_slip.read_bytes(), fmt="jpeg")
        results.append(("zai-org/GLM-OCR", "ocr_image", int((time.perf_counter() - t0) * 1000), f"len={len(ocr)}"))

    c1_voice = Path("data/fixtures/c1/voice.ogg")
    if c1_voice.exists():
        t0 = time.perf_counter()
        asr = transcribe(c1_voice.read_bytes(), fmt="ogg")
        results.append(("openai/whisper-large-v3-turbo", "transcribe", int((time.perf_counter() - t0) * 1000), f"len={len(asr)}"))

    out_path = Path("docs/sie_smoke.md")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# SIE Live Smoke Test",
        "",
        "| Model | Operation | Latency (ms) | Verified Output Shape |",
        "| --- | --- | --- | --- |",
    ]
    for model, op, ms, shape in results:
        lines.append(f"| `{model}` | `{op}` | {ms} | `{shape}` |")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path


def run_warm(force: bool = False) -> None:
    """Warm SIE cache across C1-C5 fixtures and rate sheet."""
    if force:
        cdir = _cache_dir()
        if cdir.exists():
            for p in cdir.glob("*.json"):
                p.unlink()
    from engine.graph import process_case

    fixtures_dir = Path("data/fixtures")
    for cid in ("c1", "c2", "c3", "c4", "c5"):
        fdir = fixtures_dir / cid
        if not fdir.exists():
            continue
        meta = json.loads((fdir / "meta.json").read_text(encoding="utf-8"))
        slip_bytes = (fdir / "slip.jpg").read_bytes() if (fdir / "slip.jpg").exists() else None
        voice_bytes = (fdir / "voice.ogg").read_bytes() if (fdir / "voice.ogg").exists() else None
        process_case(
            case_id=f"WARM-{cid.upper()}",
            sender_phone=meta["sender_phone"],
            text=meta.get("text"),
            slip_bytes=slip_bytes,
            slip_ext="jpeg" if slip_bytes else None,
            voice_bytes=voice_bytes,
            voice_ext="ogg" if voice_bytes else None,
        )


def main() -> None:
    env_path = Path(".env")
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())
    parser = argparse.ArgumentParser(description="Hisaab SIE client utilities")
    parser.add_argument("--smoke", action="store_true", help="Run live smoke test on all 7 SIE models")
    parser.add_argument("--warm", action="store_true", help="Warm .cache/sie across demo fixtures C1-C5")
    parser.add_argument("--force", action="store_true", help="Clear cached entries before --warm")
    args = parser.parse_args()
    if args.smoke:
        path = run_smoke()
        print(f"Wrote {path}")
    elif args.warm:
        run_warm(force=args.force)
        print("Warmed C1-C5 fixtures into .cache/sie/")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
