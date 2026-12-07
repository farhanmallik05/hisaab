import { NextRequest, NextResponse } from "next/server";
import { hasValidOperatorSession, isOperatorAuthRequired } from "@/lib/auth";

export async function GET(req: NextRequest): Promise<NextResponse> {
  const authRequired = isOperatorAuthRequired();
  const authenticated = hasValidOperatorSession(req);
  return NextResponse.json({
    auth_required: authRequired,
    authenticated,
    mode: authRequired ? "protected" : "open_demo",
  });
}
