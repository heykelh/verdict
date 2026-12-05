// Reçoit un incident vu par le navigateur et le transmet à l'API (Render) avec le jeton admin.
// Le jeton ADMIN_API_TOKEN reste côté serveur (Vercel) : il n'est jamais envoyé au navigateur.
import { NextResponse } from "next/server";

export const dynamic = "force-dynamic";
const API = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";
const KINDS = new Set(["reseau", "affichage", "prix", "lecture", "autre"]);

export async function POST(req: Request) {
  let body: Record<string, unknown> = {};
  try { body = await req.json(); } catch { /* corps vide */ }
  const inc = {
    kind: KINDS.has(String(body.kind)) ? String(body.kind) : "autre",
    url: typeof body.url === "string" ? body.url.slice(0, 500) : null,
    source: typeof body.source === "string" ? body.source.slice(0, 40) : null,
    status: typeof body.status === "number" ? body.status : null,
    detail: typeof body.detail === "string" ? body.detail.slice(0, 600) : "",
  };
  console.log("INCIDENT_SITE " + JSON.stringify(inc));   // trace dans les logs Vercel, même si l'API est injoignable
  const token = process.env.ADMIN_API_TOKEN;
  if (token) {
    try {
      await fetch(`${API}/incidents`, {
        method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Token": token },
        body: JSON.stringify(inc), signal: AbortSignal.timeout(8000),
      });
    } catch { /* API injoignable : la trace Vercel suffit */ }
  }
  return NextResponse.json({ ok: true });
}
