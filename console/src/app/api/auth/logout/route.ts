import { NextResponse } from "next/server";
import { OPERATOR_SESSION_COOKIE } from "@/lib/auth";

export async function POST(): Promise<NextResponse> {
  const res = NextResponse.json({ authenticated: false });
  res.cookies.set(OPERATOR_SESSION_COOKIE, "", {
    httpOnly: true,
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });
  return res;
}
