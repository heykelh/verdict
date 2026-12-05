// Banc d'essai de l'analyse de liens (AutoVerdicts).
//
// Rejoue, pour chaque annonce du corpus, EXACTEMENT le parcours du site :
//   /evaluate-url  ->  /market-value  ->  fusion du prix de marché  ->  bilan /20  ->  rendu du bilan.
// L'API tourne en mode « replay » (aucun appel Apify, aucun coût). Lancé par scripts/bench.py,
// qui démarre l'API, appelle ce script puis écrit le rapport HTML.
//
//   npx tsx --tsconfig scripts/tsconfig.bench.json scripts/bench.ts --api URL --ads ads.json --out resultats.json
import { readFileSync, writeFileSync } from "node:fs";
import { createElement } from "react";
import { renderToString } from "react-dom/server";
import type { Candidate, MarketValue } from "@/lib/types";
import { bilan } from "@/lib/scoring";
import { marketValueBody, mergeMarket } from "@/lib/analysis";
import { isFr } from "@/lib/markets";
import Report from "@/components/Report";

type Gravite = "erreur" | "alerte" | "info";
interface Constat { gravite: Gravite; etape: string; message: string }
interface AdIn { source: string; url: string }

const arg = (name: string, def = "") => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 ? process.argv[i + 1] : def;
};
const API = arg("api", "http://127.0.0.1:8765");
const ads: AdIn[] = JSON.parse(readFileSync(arg("ads"), "utf-8"));
const OUT = arg("out", "resultats.json");
const YEAR = new Date().getFullYear();

async function post(path: string, body: unknown): Promise<{ status: number; data: any }> {
  const r = await fetch(`${API}${path}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  let data: any = null;
  try { data = await r.json(); } catch { data = null; }
  return { status: r.status, data };
}

const detail = (d: any) => (typeof d?.detail === "string" ? d.detail : JSON.stringify(d?.detail ?? d ?? "").slice(0, 300));

async function analyse(ad: AdIn) {
  const constats: Constat[] = [];
  const add = (gravite: Gravite, etape: string, message: string) => constats.push({ gravite, etape, message });
  const out: Record<string, unknown> = { source: ad.source, url: ad.url, constats };

  // 1. Lecture de l'annonce.
  const t0 = Date.now();
  const ev = await post("/evaluate-url", { url: ad.url });
  if (ev.status !== 200 || !ev.data?.candidate) {
    add("erreur", "lecture", `HTTP ${ev.status} : ${detail(ev.data)}`);
    return out;
  }
  const c: Candidate = ev.data.candidate;
  out.source = c.source;            // site retenu par l'API (AutoScout24 : France ou étranger selon le vendeur)
  out.titre = c.titre;
  out.lecture = {
    prix: c.prix_eur, km: c.km, annee: c.annee, carburant: c.carburant ?? null, kw: c.puissance_kw ?? null,
    marque: c.marque ?? null, modele: c.modele ?? null, image: !!c.image, date: c.date_annonce ?? null,
    vendeur: c.seller_type ?? null, cout: c.cout_pose_estime_eur ?? null,
  };
  const manque: [unknown, string][] = [
    [c.titre, "titre"], [c.carburant, "carburant"], [c.puissance_kw, "puissance"], [c.marque, "marque"],
    [c.modele, "modèle"], [c.image, "photo"], [c.date_annonce, "date de publication"], [c.seller_type, "type de vendeur"],
  ];
  const absents = manque.filter(([v]) => v === null || v === undefined || v === "").map(([, n]) => n);
  if (absents.length) add(absents.some((n) => ["carburant", "puissance", "marque", "modèle"].includes(n)) ? "alerte" : "info",
    "lecture", `Champs non lus : ${absents.join(", ")}`);
  if (c.prix_eur < 500 || c.prix_eur > 300000) add("alerte", "lecture", `Prix improbable : ${c.prix_eur} €`);
  if (c.km > 600000) add("alerte", "lecture", `Kilométrage improbable : ${c.km} km`);
  if (c.km < 100 && c.annee < YEAR - 1) add("alerte", "lecture", `Kilométrage quasi nul pour une voiture de ${c.annee} : ${c.km} km`);
  if (c.annee < 1980 || c.annee > YEAR + 1) add("alerte", "lecture", `Année improbable : ${c.annee}`);
  if (c.puissance_kw && (c.puissance_kw < 30 || c.puissance_kw > 600)) add("alerte", "lecture", `Puissance improbable : ${c.puissance_kw} kW`);
  if (isFr(c.source) && c.cout_pose_estime_eur !== c.prix_eur) add("erreur", "coût", `Annonce française : coût ${c.cout_pose_estime_eur} ≠ prix ${c.prix_eur}`);
  if (!isFr(c.source) && !((c.cout_pose_estime_eur || 0) > c.prix_eur)) add("erreur", "coût", `Annonce allemande : coût posé ${c.cout_pose_estime_eur} pas supérieur au prix ${c.prix_eur}`);

  // 2. Prix de marché (comparables du corpus).
  let mv: MarketValue | null = null;
  const m = await post("/market-value", marketValueBody(c));
  if (m.status !== 200 || !m.data) {
    add("alerte", "prix de marché", `HTTP ${m.status} : ${detail(m.data)}`);
  } else {
    mv = m.data as MarketValue;
    out.marche = { estimate: mv.estimate, n: mv.n, lues: mv.lues, confiance: mv.confidence ?? null, ecart: mv.ecart_pct ?? null,
      criteres: mv.criteres, message: mv.message ?? null };
    if (!mv.estimate) add("alerte", "prix de marché", `Pas d'estimation (${mv.lues} lues, ${mv.n} retenues)${mv.message ? " : " + mv.message : ""}`);
    else {
      if ((mv.n || 0) < 5) add("info", "prix de marché", `Peu de comparables : ${mv.n}`);
      if (mv.ecart_pct !== null && mv.ecart_pct !== undefined && Math.abs(mv.ecart_pct) > 40) add("info", "prix de marché", `Écart extrême avec le marché : ${mv.ecart_pct} %`);
    }
  }

  // 3. Bilan /20 (calculé dans le navigateur sur le site).
  const shown = mergeMarket(c, mv);
  try {
    const b = bilan(shown);
    out.bilan = {
      globale: b.globale, verdict: b.verdict, evalues: b.evalues,
      notes: Object.fromEntries(b.notes.map((n) => [n.key, n.value])),
      moteur: b.moteur.label, confiance: b.moteur.confiance, methode: b.moteur.methode,
    };
    if (b.globale === null) add("alerte", "bilan", "Pas de note globale");
    b.notes.forEach((n) => {
      if (n.value !== null && (Number.isNaN(n.value) || n.value < 0 || n.value > 20)) add("erreur", "bilan", `Note « ${n.key} » invalide : ${n.value}`);
    });
    if (!b.moteur.label) add("alerte", "moteur", "Moteur non identifié");
    else if (b.moteur.confiance === "probable") add("info", "moteur", `Moteur seulement probable : ${b.moteur.label}`);
    const accident = (shown.risks || []).some((r) => /accident|unfall|sinistr/i.test(r)) || shown.has_damage === true;
    if (accident && (b.globale ?? 0) >= 14) add("alerte", "bilan", `Voiture accidentée notée ${b.globale}/20`);
  } catch (e) {
    add("erreur", "bilan", `Plantage du calcul : ${(e as Error).message}`);
  }

  // 4. Affichage du bilan (un plantage ici = page blanche chez le client).
  try {
    renderToString(createElement(Report, { c: shown, animate: false, market: mv ? { state: "done", data: mv } : { state: "error", error: "x" } }));
  } catch (e) {
    add("erreur", "affichage", `Plantage du bilan : ${(e as Error).message}`);
  }
  out.duree_ms = Date.now() - t0;
  return out;
}

(async () => {
  const res = [];
  for (const [i, ad] of ads.entries()) {
    try {
      res.push(await analyse(ad));
    } catch (e) {
      res.push({ source: ad.source, url: ad.url, constats: [{ gravite: "erreur", etape: "banc", message: String(e) }] });
    }
    if ((i + 1) % 10 === 0 || i + 1 === ads.length) process.stdout.write(`  ${i + 1}/${ads.length} annonces\n`);
  }
  writeFileSync(OUT, JSON.stringify(res, null, 1), "utf-8");
})();
