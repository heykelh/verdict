// Journal des incidents, lu côté serveur avec le jeton admin (jamais exposé au navigateur).
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
const API = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export async function GET(req: Request) {
  const token = process.env.ADMIN_API_TOKEN;
  if (!token) return NextResponse.json({ error: "ADMIN_API_TOKEN absent dans Vercel" }, { status: 503 });
  const days = new URL(req.url).searchParams.get("days") || "7";
  try {
    const r = await fetch(`${API}/incidents?days=${encodeURIComponent(days)}`, {
      headers: { "X-Admin-Token": token }, cache: "no-store", signal: AbortSignal.timeout(120000),
    });
    const data = await r.json().catch(() => ({ error: `HTTP ${r.status}` }));
    return NextResponse.json(data, { status: r.ok ? 200 : r.status });
  } catch (e) {
    return NextResponse.json({ error: `API injoignable : ${String(e)}` }, { status: 502 });
  }
}
