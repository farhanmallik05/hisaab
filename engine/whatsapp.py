from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx
import yaml

from engine.schemas import CaseOutput, Message

_TEMPLATES_FILE = Path("config/whatsapp_templates.yaml")
_SAFE_FIXTURE_RE = re.compile(r"^c[1-5]$", re.I)


class WhatsAppAuthError(Exception):
    """Raised when webhook signature verification fails."""


class WhatsAppConfigError(Exception):
    """Raised when required WhatsApp live/security configuration is missing."""


@dataclass(frozen=True)
class WhatsAppInboundMessage:
    message_id: str
    from_phone: str
    timestamp: str | None
    text: str | None = None
    image_media_id: str | None = None
    image_mime: str | None = None
    image_base64: str | None = None
    audio_media_id: str | None = None
    audio_mime: str | None = None
    audio_base64: str | None = None
    local_fixture: str | None = None


@dataclass(frozen=True)
class WhatsAppStatusUpdate:
    external_msg_id: str
    status: Literal["sent", "delivered", "read", "failed"]
    recipient_id: str | None = None
    error: str | None = None


@dataclass(frozen=True)
class WhatsAppTemplateUpdate:
    template_name: str
    event: Literal["APPROVED", "PENDING", "REJECTED"]
    reason: str = ""


@dataclass
class WhatsAppWebhookParsed:
    inbound_messages: list[WhatsAppInboundMessage] = field(default_factory=list)
    status_updates: list[WhatsAppStatusUpdate] = field(default_factory=list)
    template_updates: list[WhatsAppTemplateUpdate] = field(default_factory=list)


def whatsapp_mode() -> Literal["simulated", "live"]:
    raw = os.getenv("WHATSAPP_MODE", "simulated").strip().lower()
    return "live" if raw == "live" else "simulated"


def load_whatsapp_templates(path: Path = _TEMPLATES_FILE) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    out: dict[str, dict[str, str]] = {}
    for kind, cfg in raw.items():
        if isinstance(cfg, dict):
            out[str(kind)] = {
                "kind": str(kind),
                "template_name": str(cfg.get("template_name", f"hisaab_{str(kind).lower()}")),
                "category": str(cfg.get("category", "UTILITY")),
                "approval_status": str(cfg.get("approval_status", "APPROVED")).upper(),
            }
    return out


def verify_whatsapp_signature(raw_body: bytes, signature_header: str | None) -> None:
    """Verify Meta X-Hub-Signature-256 over the exact raw HTTP body bytes."""
    demo_mode = os.getenv("DEMO_MODE", "0") == "1"
    secret = (os.getenv("WHATSAPP_APP_SECRET") or os.getenv("INTAKE_HMAC_SECRET") or "").strip()
    if not secret:
        if not demo_mode:
            raise WhatsAppConfigError("WHATSAPP_APP_SECRET or INTAKE_HMAC_SECRET must be set when DEMO_MODE!=1")
        return
    if not signature_header or not signature_header.startswith("sha256="):
        raise WhatsAppAuthError("Missing X-Hub-Signature-256 webhook signature")
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature_header.strip(), expected):
        raise WhatsAppAuthError("Invalid X-Hub-Signature-256 webhook signature")


def _norm_template_event(raw_event: str) -> Literal["APPROVED", "PENDING", "REJECTED"]:
    up = raw_event.strip().upper()
    if up in {"APPROVED"}:
        return "APPROVED"
    if up in {"REJECTED", "DISABLED", "FLAGGED"}:
        return "REJECTED"
    return "PENDING"


def parse_whatsapp_webhook(payload: dict[str, Any]) -> WhatsAppWebhookParsed:
    """Parse Meta WhatsApp Cloud webhook payload (messages, statuses, template updates)."""
    parsed = WhatsAppWebhookParsed()
    for entry in payload.get("entry") or []:
        if not isinstance(entry, dict):
            continue
        for change in entry.get("changes") or []:
            if not isinstance(change, dict):
                continue
            field_name = str(change.get("field", "messages"))
            val = change.get("value") or {}
            if not isinstance(val, dict):
                continue

            if field_name == "message_template_status_update":
                tpl_name = str(val.get("message_template_name") or "").strip()
                ev = _norm_template_event(str(val.get("event") or "PENDING"))
                if tpl_name:
                    parsed.template_updates.append(
                        WhatsAppTemplateUpdate(
                            template_name=tpl_name,
                            event=ev,
                            reason=str(val.get("reason") or ""),
                        )
                    )
                continue

            for m in val.get("messages") or []:
                if not isinstance(m, dict):
                    continue
                msg_id = str(m.get("id") or f"wamid.sim.{secrets.token_hex(6)}")
                from_phone = str(m.get("from") or "").strip()
                if not from_phone:
                    continue
                ts_raw = m.get("timestamp")
                ts_iso: str | None = None
                if ts_raw is not None:
                    try:
                        ts_iso = datetime.fromtimestamp(int(ts_raw), tz=timezone.utc).isoformat()
                    except (ValueError, TypeError):
                        ts_iso = str(ts_raw)

                msg_type = str(m.get("type") or "text")
                text_body: str | None = None
                if isinstance(m.get("text"), dict):
                    text_body = str(m["text"].get("body") or "").strip() or None
                elif isinstance(m.get("button"), dict):
                    text_body = str(m["button"].get("text") or "").strip() or None
                elif isinstance(m.get("interactive"), dict):
                    inter = m["interactive"]
                    reply_obj = inter.get("button_reply") or inter.get("list_reply") or {}
                    text_body = str(reply_obj.get("title") or reply_obj.get("id") or "").strip() or None

                img = m.get("image") if isinstance(m.get("image"), dict) else {}
                aud = m.get("audio") if isinstance(m.get("audio"), dict) else {}
                if not text_body and img.get("caption"):
                    text_body = str(img.get("caption")).strip() or None

                fixture_hint = m.get("local_fixture") or img.get("local_fixture") or aud.get("local_fixture")
                parsed.inbound_messages.append(
                    WhatsAppInboundMessage(
                        message_id=msg_id,
                        from_phone=from_phone,
                        timestamp=ts_iso,
                        text=text_body,
                        image_media_id=img.get("id") if msg_type == "image" or img else None,
                        image_mime=img.get("mime_type"),
                        image_base64=img.get("base64"),
                        audio_media_id=aud.get("id") if msg_type == "audio" or aud else None,
                        audio_mime=aud.get("mime_type"),
                        audio_base64=aud.get("base64"),
                        local_fixture=str(fixture_hint).lower() if fixture_hint else None,
                    )
                )

            for st in val.get("statuses") or []:
                if not isinstance(st, dict):
                    continue
                ext_id = str(st.get("id") or "").strip()
                raw_s = str(st.get("status") or "").lower()
                if ext_id and raw_s in {"sent", "delivered", "read", "failed"}:
                    errs = st.get("errors") or []
                    err_txt = str(errs[0].get("title") or errs[0].get("message") or "") if errs and isinstance(errs[0], dict) else None
                    parsed.status_updates.append(
                        WhatsAppStatusUpdate(
                            external_msg_id=ext_id,
                            status=raw_s,  # type: ignore[arg-type]
                            recipient_id=st.get("recipient_id"),
                            error=err_txt,
                        )
                    )
    return parsed


def resolve_media_bytes(
    *,
    media_id: str | None,
    local_fixture: str | None,
    inline_base64: str | None,
    default_kind: Literal["slip", "voice"],
) -> tuple[bytes, str] | None:
    """Load media bytes from inline base64, safe local demo fixture, or Meta Graph API."""
    if inline_base64:
        raw = base64.b64decode(inline_base64)
        ext = "jpeg" if default_kind == "slip" else "ogg"
        return raw, ext

    # Safe simulated fixture resolution (`fixture:c1:slip` or `local_fixture="c1"`)
    fixture_name = None
    if media_id and media_id.startswith("fixture:"):
        parts = media_id.split(":")
        if len(parts) >= 2:
            fixture_name = parts[1].lower()
    elif local_fixture:
        fixture_name = local_fixture.lower()

    if fixture_name and _SAFE_FIXTURE_RE.match(fixture_name):
        fname = "slip.jpg" if default_kind == "slip" else "voice.ogg"
        fpath = Path("data/fixtures") / fixture_name / fname
        if fpath.exists():
            return fpath.read_bytes(), ("jpeg" if default_kind == "slip" else "ogg")

    if media_id and whatsapp_mode() == "live":
        token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
        graph_url = os.getenv("WHATSAPP_GRAPH_URL", "https://graph.facebook.com/v21.0").rstrip("/")
        if not token:
            raise WhatsAppConfigError("WHATSAPP_ACCESS_TOKEN required to download live WhatsApp media")
        headers = {"Authorization": f"Bearer {token}"}
        meta_resp = httpx.get(f"{graph_url}/{media_id}", headers=headers, timeout=15.0)
        meta_resp.raise_for_status()
        media_url = meta_resp.json()["url"]
        bin_resp = httpx.get(media_url, headers=headers, timeout=20.0)
        bin_resp.raise_for_status()
        ctype = (bin_resp.headers.get("content-type") or "").lower()
        if default_kind == "slip":
            ext = "png" if "png" in ctype else "jpeg"
        else:
            ext = "wav" if "wav" in ctype else "ogg"
        return bin_resp.content, ext

    return None


def _send_live_meta_message(
    *,
    to_phone: str,
    text: str,
    use_template: bool,
    template_name: str | None,
    lang: str,
) -> tuple[str | None, str | None]:
    token = os.getenv("WHATSAPP_ACCESS_TOKEN", "").strip()
    phone_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    graph_url = os.getenv("WHATSAPP_GRAPH_URL", "https://graph.facebook.com/v21.0").rstrip("/")
    if not token or not phone_id:
        return None, "WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID required when WHATSAPP_MODE=live"

    recipient = re.sub(r"\D", "", to_phone)
    if len(recipient) == 10:
        recipient = f"91{recipient}"

    if use_template and template_name:
        payload: dict[str, Any] = {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "template",
            "template": {
                "name": template_name,
                "language": {"code": "hi" if lang == "hi" else "en_US"},
                "components": [{"type": "body", "parameters": [{"type": "text", "text": text[:1024]}]}],
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "to": recipient,
            "type": "text",
            "text": {"preview_url": False, "body": text[:4096]},
        }

    try:
        resp = httpx.post(
            f"{graph_url}/{phone_id}/messages",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json=payload,
            timeout=15.0,
        )
        if resp.status_code >= 400:
            return None, f"Meta Graph HTTP {resp.status_code}: {resp.text[:300]}"
        msgs = resp.json().get("messages") or []
        ext_id = msgs[0].get("id") if msgs and isinstance(msgs[0], dict) else None
        return ext_id, None
    except Exception as exc:
        return None, str(exc)[:300]


def dispatch_outbound_messages(case: CaseOutput, store: Any) -> CaseOutput:
    """Deliver verified farmer-bound messages via simulated or live WhatsApp Cloud transport."""
    mode = whatsapp_mode()
    in_window = bool(store.is_within_wa_window(case.sender_phone)) if store and hasattr(store, "is_within_wa_window") else False
    tpl_catalog = load_whatsapp_templates()

    changed = False
    updated_msgs: list[Message] = []
    for msg in case.messages:
        # Never send blocked messages, munim alerts, queued approvals, or already-processed messages
        if (
            msg.to != "farmer"
            or msg.state != "sent"
            or not msg.number_check_ok
            or (msg.guard is not None and not msg.guard.allow)
            or msg.delivery_status != "pending"
        ):
            updated_msgs.append(msg)
            continue

        tpl_meta = (
            store.get_wa_template(msg.kind)
            if store is not None and hasattr(store, "get_wa_template")
            else tpl_catalog.get(msg.kind)
        )
        tpl_name = tpl_meta["template_name"] if tpl_meta else None
        tpl_approval = (tpl_meta["approval_status"] if tpl_meta else "PENDING").upper()

        # Template approval enforcement:
        # Outside 24h customer-service window, Meta requires an APPROVED template.
        if not in_window and tpl_approval != "APPROVED":
            changed = True
            blocked_msg = msg.model_copy(
                update={
                    "state": "queued",
                    "delivery_mode": mode,
                    "delivery_status": "blocked_unapproved",
                    "template_name": tpl_name,
                    "template_status": tpl_approval,  # type: ignore[arg-type]
                    "delivery_error": f"Template '{tpl_name or msg.kind}' is {tpl_approval} outside 24h CSW window",
                    "sms_fallback_text": f"[Hisaab {case.case_id}] {msg.text}",
                }
            )
            updated_msgs.append(blocked_msg)
            if store is not None and hasattr(store, "append_event"):
                store.append_event(
                    case.case_id,
                    "whatsapp",
                    "OUTBOUND_BLOCKED_UNAPPROVED",
                    {"kind": msg.kind, "template_name": tpl_name, "template_status": tpl_approval},
                )
            continue

        use_template = tpl_approval == "APPROVED"
        effective_tpl_status: Literal["APPROVED", "PENDING", "REJECTED", "FREEFORM_WINDOW"] = (
            "APPROVED" if use_template else "FREEFORM_WINDOW"
        )

        if mode == "live":
            ext_id, err = _send_live_meta_message(
                to_phone=case.sender_phone,
                text=msg.text,
                use_template=use_template,
                template_name=tpl_name,
                lang=msg.lang,
            )
            d_status: Literal["sent", "failed"] = "sent" if err is None and ext_id else "failed"
        else:
            ext_id = f"wamid.sim.{secrets.token_hex(8)}"
            err = None
            d_status = "sent"

        changed = True
        sent_msg = msg.model_copy(
            update={
                "external_msg_id": ext_id,
                "delivery_mode": mode,
                "delivery_status": d_status,
                "template_name": tpl_name,
                "template_status": effective_tpl_status,
                "delivery_error": err,
            }
        )
        updated_msgs.append(sent_msg)

        if store is not None:
            if hasattr(store, "record_wa_outbox"):
                store.record_wa_outbox(
                    case_id=case.case_id,
                    recipient=case.sender_phone,
                    kind=msg.kind,
                    external_msg_id=ext_id,
                    mode=mode,
                    status=d_status,
                    template_name=tpl_name,
                    template_status=effective_tpl_status,
                    error=err,
                )
            if hasattr(store, "append_event"):
                store.append_event(
                    case.case_id,
                    "whatsapp",
                    "WHATSAPP_DISPATCHED" if d_status == "sent" else "WHATSAPP_FAILED",
                    {
                        "kind": msg.kind,
                        "mode": mode,
                        "delivery_status": d_status,
                        "external_msg_id": ext_id,
                        "template_name": tpl_name,
                        "template_status": effective_tpl_status,
                        "error": err,
                    },
                )

    if not changed:
        return case

    updated_case = case.model_copy(update={"messages": updated_msgs})
    if store is not None and hasattr(store, "save_case"):
        store.save_case(updated_case)
    return updated_case
