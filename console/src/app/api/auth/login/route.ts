import { NextRequest, NextResponse } from "next/server";
import {
  isOperatorAuthRequired,
  OPERATOR_SESSION_COOKIE,
  signOperatorToken,
  verifyOperatorPassword,
} from "@/lib/auth";

export async function POST(req: NextRequest): Promise<NextResponse> {
  if (!isOperatorAuthRequired()) {
    return NextResponse.json({ authenticated: true, auth_required: false, mode: "open_demo" });
  }
  const body = await req.json().catch(() => ({}));
  const password = typeof body?.password === "string" ? body.password : "";
  if (!password || !verifyOperatorPassword(password)) {
    return NextResponse.json({ detail: "Invalid operator credentials" }, { status: 401 });
  }
  const res = NextResponse.json({ authenticated: true, auth_required: true, mode: "protected" });
  res.cookies.set(OPERATOR_SESSION_COOKIE, signOperatorToken(), {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 12 * 60 * 60,
  });
  return res;
}
