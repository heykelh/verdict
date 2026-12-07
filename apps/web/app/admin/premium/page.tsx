"use client";
// Analyse premium d'un lien (outil DMG) : le bilan complet avec la valeur de marché estimée sur
// des annonces comparables en direct. Réservé à l'admin : chaque estimation consomme des appels Apify.
import { useMemo, useState } from "react";
import type { Candidate, MarketValue } from "@/lib/types";
import Report, { type MarketState } from "@/components/Report";
import ReportBoundary from "@/components/ReportBoundary";
import { Onglets } from "@/components/MarketSearch";
import { marketValueBody, mergeMarket } from "@/lib/analysis";
import { API, ensureServer } from "@/lib/server";

const INK = "#17140d", GOLD = "#efa808";

export default function Premium() {
  const [url, setUrl] = useState("");
  const [c, setC] = useState<Candidate | null>(null);
  const [market, setMarket] = useState<MarketState | undefined>(undefined);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const shown = useMemo(() => (c ? mergeMarket(c, market?.data) : null), [c, market]);

  async function analyse(e: React.FormEvent) {
    e.preventDefault();
    const u = url.trim();
    if (!/^https?:\/\/\S+$/.test(u)) { setErr("Collez l'adresse complète de l'annonce (https://…)."); return; }
    setLoading(true); setErr(null); setC(null); setMarket(undefined);
    try {
      if (!(await ensureServer())) throw new Error("serveur d'analyse injoignable");
      const r = await fetch(`${API}/evaluate-url`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url: u }) });
      const d = await r.json().catch(() => null);
      if (!r.ok || !d) throw new Error(typeof d?.detail === "string" ? d.detail : `HTTP ${r.status}`);
      const cand: Candidate = d.candidate || d;
      setC(cand);
      setMarket({ state: "loading" });
      const m = await fetch(`${API}/market-value`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(marketValueBody(cand)) });
      const mv = await m.json().catch(() => null);
      if (!m.ok || !mv) setMarket({ state: "error", error: typeof mv?.detail === "string" ? mv.detail : `HTTP ${m.status}` });
      else setMarket({ state: "done", data: mv as MarketValue });
    } catch (ex) {
      setErr(ex instanceof Error ? ex.message : String(ex));
    } finally {
      setLoading(false);
    }
  }

  return (
    <main style={{ maxWidth: 1100, margin: "0 auto", padding: "22px 16px 60px" }}>
      <div style={{ background: "linear-gradient(180deg,#141008,#2a2112)", border: `4px solid ${INK}`, borderRadius: 6, padding: "20px 18px", marginBottom: 20 }}>
        <h1 style={{ fontFamily: '"Anton", sans-serif', fontSize: "clamp(28px,7vw,52px)", color: GOLD, textTransform: "uppercase", margin: 0, transform: "skewX(-6deg)" }}>Analyse premium</h1>
        <div style={{ fontFamily: '"Anton", sans-serif', color: "#d9c18a", letterSpacing: 1.5, fontSize: 14, marginTop: 6, textTransform: "uppercase" }}>
          Bilan complet avec la valeur de marché (annonces comparables en direct, consomme des appels Apify)
        </div>
        <Onglets market="premium" />
      </div>
      <form onSubmit={analyse} style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 18 }}>
        <input value={url} onChange={(e) => setUrl(e.target.value)} placeholder="Lien de l'annonce" aria-label="Lien de l'annonce"
          style={{ flex: "1 1 420px", font: "inherit", padding: "10px 12px", border: `3px solid ${INK}`, borderRadius: 4 }} />
        <button disabled={loading} style={{ fontFamily: '"Anton", sans-serif', textTransform: "uppercase", letterSpacing: 1, padding: "10px 18px", background: GOLD, border: `3px solid ${INK}`, borderRadius: 4, cursor: "pointer" }}>
          {loading ? "Analyse…" : "Analyser"}
        </button>
      </form>
      {err && <p role="alert" style={{ color: "#b2321f", fontWeight: 600 }}>{err}</p>}
      {shown && (
        <div style={{ background: "#0E1520", borderRadius: 14, padding: "32px 28px" }}>
          <ReportBoundary url={shown.url} source={shown.source}><Report c={shown} market={market} premium engineAI /></ReportBoundary>
        </div>
      )}
    </main>
  );
}
