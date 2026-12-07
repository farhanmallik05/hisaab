import { NextRequest, NextResponse } from "next/server";
import { hasValidOperatorSession } from "@/lib/auth";

const UPSTREAM_API =
  process.env.API_URL || process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const MUNIM_TOKEN = process.env.MUNIM_API_TOKEN || "dev-munim-secret";
const ALLOWED_PREFIXES = new Set([
  "health",
  "eval",
  "rules",
  "cases",
  "varieties",
  "uploads",
  "admin",
  "whatsapp",
  "guard",
]);
const PUBLIC_PREFIXES = new Set(["health", "eval", "rules", "varieties"]);

async function proxy(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
): Promise<NextResponse> {
  const { path } = await context.params;
  if (
    path.length === 0 ||
    !ALLOWED_PREFIXES.has(path[0]) ||
    path.some((seg) => !seg || seg === "." || seg === "..")
  ) {
    return NextResponse.json({ detail: "Disallowed BFF proxy path" }, { status: 400 });
  }
  if (!PUBLIC_PREFIXES.has(path[0]) && !hasValidOperatorSession(req)) {
    return NextResponse.json(
      { detail: "Operator authentication required", auth_required: true },
      { status: 401 }
    );
  }
  const targetPath = path.map(encodeURIComponent).join("/");
  const qs = req.nextUrl.search;
  const targetUrl = `${UPSTREAM_API}/${targetPath}${qs}`;

  const headers = new Headers();
  headers.set("Authorization", `Bearer ${MUNIM_TOKEN}`);
  const contentType = req.headers.get("content-type");
  if (contentType) {
    headers.set("Content-Type", contentType);
  }

  const init: RequestInit = {
    method: req.method,
    headers,
    cache: "no-store",
    signal: AbortSignal.timeout(path[0] === "health" ? 8000 : 25000),
  };
  if (req.method !== "GET" && req.method !== "HEAD") {
    init.body = await req.arrayBuffer();
  }

  try {
    const upstream = await fetch(targetUrl, init);
    const body = await upstream.arrayBuffer();
    const resHeaders = new Headers();
    const uType = upstream.headers.get("content-type");
    if (uType) resHeaders.set("Content-Type", uType);
    const disp = upstream.headers.get("content-disposition");
    if (disp) resHeaders.set("Content-Disposition", disp);

    return new NextResponse(body, {
      status: upstream.status,
      headers: resHeaders,
    });
  } catch {
    return NextResponse.json(
      { detail: "Upstream Hisaab API unavailable" },
      { status: 503 }
    );
  }
}

export async function GET(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxy(req, context);
}

export async function POST(
  req: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  return proxy(req, context);
}
