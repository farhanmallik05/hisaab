import crypto from "node:crypto";
import type { NextRequest } from "next/server";

export const OPERATOR_SESSION_COOKIE = "hisaab_munim_session";
const SESSION_TTL_MS = 12 * 60 * 60 * 1000;

function getSessionSecret(): string {
  return (
    process.env.HISAAB_SESSION_SECRET ||
    process.env.MUNIM_API_TOKEN ||
    "dev-munim-session-secret"
  ).trim();
}

export function getExpectedOperatorPassword(): string {
  const configured = (process.env.MUNIM_CONSOLE_PASSWORD || "").trim();
  if (configured) return configured;
  if (process.env.DEMO_MODE === "0") {
    return (process.env.MUNIM_API_TOKEN || "").trim();
  }
  return "";
}

export function isOperatorAuthRequired(): boolean {
  return Boolean(process.env.MUNIM_CONSOLE_PASSWORD?.trim()) || process.env.DEMO_MODE === "0";
}

export function signOperatorToken(nowMs = Date.now()): string {
  const payload = `${nowMs}`;
  const mac = crypto
    .createHmac("sha256", getSessionSecret())
    .update(payload)
    .digest("hex");
  return `${payload}.${mac}`;
}

export function verifyOperatorToken(rawToken: string | undefined | null): boolean {
  if (!rawToken || !rawToken.includes(".")) return false;
  const [payload, mac] = rawToken.split(".", 2);
  const ts = Number(payload);
  if (!Number.isFinite(ts) || Date.now() - ts > SESSION_TTL_MS || ts > Date.now() + 60_000) {
    return false;
  }
  const expectedMac = crypto
    .createHmac("sha256", getSessionSecret())
    .update(payload)
    .digest("hex");
  try {
    return crypto.timingSafeEqual(Buffer.from(mac, "utf8"), Buffer.from(expectedMac, "utf8"));
  } catch {
    return false;
  }
}

export function verifyOperatorPassword(candidate: string): boolean {
  const expected = getExpectedOperatorPassword();
  if (!expected) return false;
  const a = Buffer.from(candidate.trim(), "utf8");
  const b = Buffer.from(expected, "utf8");
  if (a.length !== b.length) return false;
  return crypto.timingSafeEqual(a, b);
}

export function hasValidOperatorSession(req: NextRequest): boolean {
  if (!isOperatorAuthRequired()) return true;
  const cookie = req.cookies.get(OPERATOR_SESSION_COOKIE)?.value;
  return verifyOperatorToken(cookie);
}
