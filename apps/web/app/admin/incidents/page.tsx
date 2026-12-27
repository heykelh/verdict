"use client";
// Journal des analyses ratées en production (AutoVerdicts) : lien, site, erreur, date.
// Données lues côté serveur avec le jeton admin (route /admin/api/incidents).
import { useEffect, useMemo, useState } from "react";
import { Onglets } from "@/components/MarketSearch";
import { srcNom } from "@/lib/markets";

type Incident = { at: string; kind: string; source?: string | null; url?: string; status?: number | null; detail?: string; origin?: string };
type Journal = { count: number; days: number; lu_depuis: string; incidents: Incident[]; error?: string; detail?: string };

const INK = "#17140d", GOLD = "#efa808", SAND = "#efe7cf";
const KIND: Record<string, [string, string]> = {
  lien: ["Lien non reconnu", "#6b6246"],
  lecture: ["Annonce illisible", "#b2321f"],
  autre_annonce: ["Autre annonce renvoyée", "#b2321f"],
  incomplete: ["Annonce incomplète", "#c65d12"],
  prix: ["Prix de marché impossible", "#c65d12"],
  prix_absent: ["Pas assez de comparables", "#9c6b00"],
  affichage: ["Plantage du bilan", "#b2321f"],
  reseau: ["Serveur injoignable", "#b2321f"],
  surveillance: ["Surveillance automatique", "#7a1fa2"],
  autre: ["Autre", "#6b6246"],
};
const panel: React.CSSProperties = { background: SAND, border: `3px solid ${INK}`, borderRadius: 4, padding: "16px 18px", marginBottom: 18, boxShadow: "5px 5px 0 rgba(0,0,0,.35)" };
const fmt = (iso: string) => new Date(iso).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" });

export default function Incidents() {
  const [days, setDays] = useState(7);
  const [data, setData] = useState<Journal | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [kind, setKind] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setLoading(true); setErr(null);
    fetch(`/admin/api/incidents?days=${days}`, { cache: "no-store" })
      .then(async (r) => { const j = await r.json(); if (!r.ok) throw new Error(j.error || j.detail || `HTTP ${r.status}`); return j as Journal; })
      .then(setData).catch((e) => setErr(String(e.message || e))).finally(() => setLoading(false));
  }, [days]);

  const list = useMemo(() => (data?.incidents || []).filter((i) => !kind || i.kind === kind), [data, kind]);
  const parType = useMemo(() => {
    const m: Record<string, number> = {};
    (data?.incidents || []).forEach((i) => { m[i.kind] = (m[i.kind] || 0) + 1; });
    return Object.entries(m).sort((a, b) => b[1] - a[1]);
  }, [data]);
  const parSite = useMemo(() => {
    const m: Record<string, number> = {};
    (data?.incidents || []).forEach((i) => { const s = i.source || "?"; m[s] = (m[s] || 0) + 1; });
    return Object.entries(m).sort((a, b) => b[1] - a[1]);
  }, [data]);

  return (
    <main style={{ maxWidth: 1040, margin: "0 auto", padding: "22px 16px 60px" }}>
      <div style={{ background: "linear-gradient(180deg,#141008,#2a2112)", border: `4px solid ${INK}`, borderRadius: 6, padding: "20px 18px", marginBottom: 20 }}>
        <h1 style={{ fontFamily: '"Anton", sans-serif', fontSize: "clamp(28px,7vw,52px)", color: GOLD, textTransform: "uppercase", margin: 0, transform: "skewX(-6deg)" }}>Incidents</h1>
        <div style={{ fontFamily: '"Anton", sans-serif', color: "#d9c18a", letterSpacing: 1.5, fontSize: 14, marginTop: 6, textTransform: "uppercase" }}>
          Les analyses AutoVerdicts qui ont échoué, avant que le client ne les signale
        </div>
        <Onglets market="incidents" />
      </div>

      <div style={panel}>
        <label style={{ fontSize: 14 }}>Période :{" "}
          <select value={days} onChange={(e) => setDays(Number(e.target.value))} style={{ font: "inherit", padding: "4px 8px" }}>
            {[1, 7, 14, 31].map((d) => <option key={d} value={d}>{d === 1 ? "aujourd'hui" : `${d} derniers jours`}</option>)}
          </select>
        </label>
        {loading && <p style={{ margin: "10px 0 0" }}>Lecture du journal…</p>}
        {err && <p style={{ color: "#b2321f", fontWeight: 700, margin: "10px 0 0" }}>{err}</p>}
        {data && !loading && (
          <>
            <p style={{ margin: "10px 0 6px" }}><b>{data.count}</b> incident{data.count > 1 ? "s" : ""} · lu depuis : {data.lu_depuis}</p>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", margin: "8px 0" }}>
              <button type="button" onClick={() => setKind("")} style={chip(kind === "")}>Tous</button>
              {parType.map(([k, n]) => (
                <button key={k} type="button" onClick={() => setKind(k)} style={chip(kind === k)}>{(KIND[k] || KIND.autre)[0]} · {n}</button>
              ))}
            </div>
            <p style={{ fontSize: 13, color: "#6b6246", margin: "4px 0 0" }}>Par site : {parSite.map(([s, n]) => `${s === "?" ? "inconnu" : srcNom(s)} ${n}`).join(" · ") || "aucun"}</p>
          </>
        )}
      </div>

      {data && list.length === 0 && !loading && <div style={panel}>Aucun incident sur la période. Tout va bien.</div>}
      {list.map((i, n) => {
        const [lab, col] = KIND[i.kind] || KIND.autre;
        return (
          <div key={n} style={{ ...panel, padding: "12px 16px", marginBottom: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", gap: 10, flexWrap: "wrap" }}>
              <b style={{ color: col }}>{lab}</b>
              <span style={{ fontSize: 13, color: "#6b6246" }}>
                {fmt(i.at)} · {i.source ? srcNom(i.source) : "site inconnu"}{i.status ? ` · HTTP ${i.status}` : ""} · {i.origin === "site" ? "vu par le navigateur" : i.origin === "surveillance" ? "vu par la surveillance" : "vu par le serveur"}
              </span>
            </div>
            {i.url && <div style={{ fontSize: 13, marginTop: 4, wordBreak: "break-all" }}><a href={i.url} target="_blank" rel="noopener noreferrer">{i.url}</a></div>}
            {i.detail && <div style={{ fontSize: 13, marginTop: 4, lineHeight: 1.45 }}>{i.detail}</div>}
          </div>
        );
      })}
    </main>
  );
}

function chip(on: boolean): React.CSSProperties {
  return { font: "inherit", fontSize: 13, padding: "4px 10px", borderRadius: 999, cursor: "pointer",
    border: `2px solid ${INK}`, background: on ? INK : "transparent", color: on ? GOLD : INK };
}
