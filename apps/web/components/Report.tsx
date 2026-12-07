"use client";
import { useEffect, useRef, useState } from "react";
import type { Candidate, MarketValue } from "@/lib/types";
import { bilan, type Note } from "@/lib/scoring";
import { PREUVE_LABEL, PREUVE_DETAIL, SOURCES_GENERALES, bestPreuve, type Source } from "@/lib/engines";
import { CONFIANCE_LABEL } from "@/lib/powertrain";
import { srcNom, isFr } from "@/lib/markets";
import EngineAI, { type EngineAIInput } from "@/components/EngineAI";
import { LogoMark } from "@/components/Logo";
import { FeuTricolore, Route, MiniFeux, Crans, Compteur, feu, useInView, VIZ_CSS } from "@/components/ScoreViz";
import { coutsFrance, REGIONS, type Fourchette } from "@/lib/couts";

// État de l'estimation du prix de marché, lancée juste après l'analyse (annonces comparables en direct).
export interface MarketState {
  state: "loading" | "done" | "error";
  data?: MarketValue;
  error?: string;
}

const CONF_LABEL: Record<string, string> = { elevee: "confiance élevée", moyenne: "confiance moyenne", faible: "confiance faible" };

const eurN = (n: number) => Math.round(n).toLocaleString("fr-FR") + " €";
const eur = (n: number | null | undefined) =>
  n === null || n === undefined ? "Non disponible" : Math.round(n).toLocaleString("fr-FR") + " €";
const km = (n: number | null | undefined) =>
  n === null || n === undefined ? "Non renseigné" : n.toLocaleString("fr-FR") + " km";

// Montant au centime près quand il en a (carte grise), sinon à l'euro.
const eurC = (n: number) => n.toLocaleString("fr-FR", { minimumFractionDigits: n % 1 ? 2 : 0, maximumFractionDigits: 2 }) + " €";
const fourchette = (f: Fourchette) =>
  f.bas === f.haut ? eurC(f.bas) : `${eurC(f.bas)} à ${eurC(f.haut)}`;

// Champs de l'estimation de marché : réservés à l'offre Premium (outil DMG).
const SANS_MARCHE: Partial<Candidate> = {
  ecart_marche_pct: null, prix_marche_estime_eur: null, prix_marche_bas_eur: null,
  prix_marche_haut_eur: null, prix_marche_n: null, prix_marche_confiance: null,
};

const tone = (v: number | null) => (v === null ? "var(--line)" : v >= 15 ? "var(--good)" : v >= 10 ? "var(--mid)" : "var(--low)");

const CSS = `
.rp{--line:#24344A;--track:#1D2B3D;--panel:#142030;--chalk:#E6EDF5;--fog:#8A98AD;--signal:#4FC3E8;
  --good:#3CCFA0;--mid:#F2B63D;--low:#EF6B5B;color:var(--chalk);font-family:'Inter',system-ui,sans-serif}
.rp *{box-sizing:border-box}
.rp-top{display:grid;grid-template-columns:auto 1fr auto;gap:36px;align-items:start}
.rp-top>.sv-feu{margin-top:34px}
.rp-score{font-family:'Cascadia Mono',ui-monospace,monospace;font-size:64px;letter-spacing:-.06em;line-height:1;margin:2px 0 10px;font-variant-numeric:tabular-nums}
.rp-score small{font-size:24px;color:var(--fog);margin-left:4px}
.rp-dial{position:relative;display:inline-grid;place-items:center;flex:none}
.rp-dial svg{display:block}
.rp-num{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
  font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:400;letter-spacing:-.05em;line-height:1;font-variant-numeric:tabular-nums}
.rp-num>span{display:flex;align-items:baseline}
.rp-num small{color:var(--fog);font-weight:500;margin-left:2px}
.rp-arc.anim{animation:rp-fill 1.2s cubic-bezier(.25,.8,.25,1) both}
@keyframes rp-fill{from{stroke-dashoffset:var(--c)}}
.rp-kicker{color:var(--fog);font-size:15px;margin:0 0 8px}
.rp-verdict{font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:350;font-size:clamp(26px,2.7vw,36px);letter-spacing:-.05em;line-height:1.05;margin:0;max-width:26ch}
.rp-resume{color:var(--fog);margin:12px 0 0;max-width:52ch;font-size:16px;line-height:1.55}
.rp-car{margin-top:22px;padding-top:18px;border-top:1px solid var(--line);display:flex;gap:28px;flex-wrap:wrap;align-items:baseline}
.rp-car strong{font-weight:600;font-size:17px}
.rp-car span{color:var(--fog)}
.rp-price{font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:400;font-size:28px;letter-spacing:-.05em;line-height:1}
.rp-photo{width:220px;height:154px;object-fit:cover;border-radius:12px;border:1px solid var(--line)}
.rp-h{font-family:'Inter',sans-serif;font-weight:600;font-size:28px;letter-spacing:-.04em;line-height:1.1;margin:64px 0 6px}
.rp-hint{color:var(--fog);margin:0 0 22px;font-size:15px;max-width:62ch}
.rp-dials{display:grid;grid-template-columns:repeat(auto-fill,minmax(138px,1fr));gap:30px 14px;
  background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:32px 22px}
.rp-cell{text-align:center}
.rp-cell .rp-dial{margin:0 auto}
.rp-cell h4{font-size:16px;font-weight:600;margin:12px 0 1px}
.rp-cell p{color:var(--fog);font-size:14px;margin:0}
.rp-cell.na p{font-style:italic}
.rp-bars{display:grid;gap:4px}
.rp-bar{display:grid;grid-template-columns:120px 1fr 70px;column-gap:18px;row-gap:6px;align-items:center;padding:10px 0;border-bottom:1px solid var(--line)}
.rp-bar:last-child{border-bottom:0}
.rp-bar-l{font-weight:500}
.rp-track{height:8px;background:var(--track);border-radius:4px;overflow:hidden}
.rp-fill{height:100%;border-radius:4px}
.rp-bar-v{font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:400;font-size:20px;letter-spacing:-.04em;text-align:right;font-variant-numeric:tabular-nums}
.rp-bar-v small{color:var(--fog);font-size:15px;font-weight:500}
.rp-bar-v.na{color:var(--fog);font-size:15px;font-family:'Inter',sans-serif;font-weight:500}
.rp-why{grid-column:2/3;color:var(--fog);font-size:14px;margin:0 0 2px;max-width:62ch}
.rp-two{display:grid;grid-template-columns:1fr 1fr;gap:48px}
.rp-two h3{font-size:18px;font-weight:600;margin:0 0 14px;display:flex;align-items:center;gap:10px}
.rp-two h3 i{width:10px;height:10px;border-radius:50%;display:inline-block}
.rp-list{list-style:none;margin:0;padding:0;display:grid;gap:12px}
.rp-list li{position:relative;padding-left:20px;line-height:1.5;max-width:60ch}
.rp-list li::before{content:"";position:absolute;left:0;top:.68em;width:9px;height:2px;background:var(--fog)}
.rp-rows{margin:0;border-top:1px solid var(--line)}
.rp-row{display:grid;grid-template-columns:230px 1fr;gap:28px;padding:16px 0;border-bottom:1px solid var(--line)}
.rp-row dt{color:var(--fog)}
.rp-row dd{margin:0;line-height:1.55;max-width:64ch}
.rp-row dd b{font-weight:600}
.rp-sub{display:block;color:var(--fog);font-size:14px;margin-top:4px}
.rp-crit{display:flex;gap:22px;align-items:center}
.rp-vignette{width:78px;height:78px;border-radius:50%;flex:none;display:grid;place-items:center;
  font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:700;font-size:36px;color:#fff;
  box-shadow:inset 0 0 0 5px rgba(255,255,255,.92)}
.rp-vignette.nc{font-size:13px;line-height:1.05;text-align:center;padding:10px}
.rp-eng{margin-top:8px}
.rp-eng h3{font-size:18px;font-weight:600;margin:24px 0 4px}
.rp-tag{font-weight:600}
.rp-tag.g{color:var(--good)} .rp-tag.r{color:var(--low)} .rp-tag.a{color:var(--mid)}
.rp-checks{display:grid;gap:4px}
.rp-check{display:flex;gap:14px;align-items:flex-start;padding:10px 0;border-bottom:1px solid var(--line);cursor:pointer}
.rp-check input{appearance:none;-webkit-appearance:none;width:19px;height:19px;margin:2px 0 0;flex:none;cursor:pointer;
  border:1.5px solid var(--fog);border-radius:5px;display:grid;place-content:center;background:transparent}
.rp-check input:checked{background:var(--good);border-color:var(--good)}
.rp-check input:checked::after{content:"";width:5px;height:9px;border:solid #0E1520;border-width:0 2px 2px 0;transform:translateY(-1px) rotate(45deg)}
.rp-check input:focus-visible{outline:2px solid var(--signal);outline-offset:2px}
.rp-check.done span{color:var(--fog);text-decoration:line-through}
.rp-pdf{font:inherit;font-weight:600;font-size:14px;color:var(--chalk);background:transparent;border:1px solid var(--line);
  border-radius:999px;padding:9px 16px;cursor:pointer;display:inline-flex;gap:8px;align-items:center}
.rp-pdf:hover{border-color:var(--signal);color:var(--signal)}
.rp-pdf:focus-visible{outline:2px solid var(--signal);outline-offset:2px}
.rp-printonly{display:none}
.rp-badge{display:inline-block;font-size:12px;font-weight:600;border:1px solid currentColor;border-radius:999px;padding:1px 9px;margin-left:8px;vertical-align:1px}
.rp-badge.officiel{color:var(--low)} .rp-badge.enquete{color:var(--mid)} .rp-badge.retours{color:var(--fog)}
.rp-srcs{margin:8px 0 0;padding:0;list-style:none;display:grid;gap:4px;font-size:14px}
.rp-srcs a{color:var(--signal);text-decoration:underline;text-underline-offset:2px}
.rp-srcs span{color:var(--fog)}
.rp-comps{margin:10px 0 0;padding:0;list-style:none;display:grid;gap:6px;font-size:14px}
.rp-comps a{color:var(--signal)}
.rp-loading{color:var(--fog);font-style:italic}
.rp-conf{display:inline-block;font-size:12px;font-weight:600;border-radius:999px;padding:2px 10px;margin-left:10px;vertical-align:2px;border:1px solid currentColor}
.rp-conf.certaine{color:var(--good)} .rp-conf.elevee{color:var(--signal)} .rp-conf.probable{color:var(--mid)}
.rp-head{display:flex;justify-content:space-between;align-items:center;gap:16px;margin:-6px 0 26px;flex-wrap:wrap}
.rp-head-l{display:flex;align-items:center;gap:14px;color:var(--fog);font-size:13px}
.rp-premium{border:1px dashed var(--line);border-radius:14px;padding:16px 18px;display:flex;gap:14px;align-items:flex-start;background:var(--panel)}
.rp-premium b{display:block;font-weight:600;margin-bottom:2px}
.rp-premium span{color:var(--fog);font-size:14px}
.rp-lock{flex:none;width:30px;height:30px;border-radius:8px;display:grid;place-items:center;background:var(--track);color:var(--mid)}
.rp-select{font:inherit;font-size:14px;color:var(--chalk);background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:6px 10px;margin-top:8px;max-width:100%}
.rp-total{font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:400;font-size:24px;letter-spacing:-.04em}
.rp-dets{margin:10px 0 0;padding:0;list-style:none;display:grid;gap:8px;font-size:14px}
.rp-dets li{display:grid;grid-template-columns:1fr auto;gap:4px 16px}
.rp-dets li em{grid-column:1/-1;font-style:normal;color:var(--fog);font-size:13px}
.rp-dets li b{font-weight:600;white-space:nowrap}
.rp-more{margin-top:8px;font-size:14px}
.rp-more summary{cursor:pointer;color:var(--signal);width:max-content}
.rp-more summary:focus-visible{outline:2px solid var(--signal);outline-offset:2px;border-radius:4px}
.rp-warn{color:var(--mid);font-size:14px;margin-top:8px}
.rp-method{color:var(--fog);font-size:14px;line-height:1.6;max-width:72ch;margin-top:56px;padding-top:22px;border-top:1px solid var(--line)}
.rp-method p{margin:0 0 10px}
@media (max-width:860px){
  .rp-top{grid-template-columns:1fr;gap:22px}
  .rp-photo{width:100%;height:210px;order:-1}
  .rp-two{grid-template-columns:1fr;gap:36px}
  .rp-row{grid-template-columns:1fr;gap:4px}
  .rp-bar{grid-template-columns:96px 1fr 58px;gap:12px}
  .rp-why{grid-column:1/-1}
  .rp-dials{grid-template-columns:repeat(2,1fr);padding:26px 12px}
}
@media (prefers-reduced-motion:reduce){.rp-arc.anim{animation:none}}
`;


// Espace insécable avant ? : ; ! (typographie française, évite les signes orphelins en fin de ligne).
const nb = (s: string) => s.replace(/ ([?:;!])/g, " $1");


function SourceList({ sources }: { sources: Source[] }) {
  return (
    <ul className="rp-srcs">
      {sources.map((s) => (
        <li key={s.url}>
          <a href={s.url} target="_blank" rel="noopener noreferrer">{s.titre}</a>{" "}
          <span>({s.editeur}{s.date ? `, ${s.date}` : ""} · {PREUVE_LABEL[s.preuve].toLowerCase()})</span>
        </li>
      ))}
    </ul>
  );
}

// Valeur de marché (offre Premium) : estimation, écart, fourchette et annonces comparables.
function MarketValueCell({ c, market }: { c: Candidate; market?: MarketState }) {
  const mv = market?.data;
  return (
    <>
      {c.prix_marche_estime_eur
        ? <><b>{eur(c.prix_marche_estime_eur)}</b>
            {c.ecart_marche_pct !== null && c.ecart_marche_pct !== undefined && (
              <span style={{ color: c.ecart_marche_pct <= -40 ? "var(--low)" : c.ecart_marche_pct <= 0 ? "var(--good)" : "var(--mid)", fontWeight: 600, marginLeft: 10 }}>
                {c.ecart_marche_pct <= -40
                  ? `annonce ${Math.abs(Math.round(c.ecart_marche_pct))} % moins chère : prix anormalement bas, méfiance (arnaque ou défaut caché)`
                  : c.ecart_marche_pct <= 0 ? `annonce ${Math.abs(Math.round(c.ecart_marche_pct))} % moins chère` : `annonce ${Math.round(c.ecart_marche_pct)} % plus chère`}
              </span>
            )}</>
        : market?.state === "loading"
          ? <span className="rp-loading">Recherche d'annonces comparables en cours (30 à 60 secondes)…</span>
          : market?.state === "error"
            ? <span>Estimation impossible pour le moment{market.error ? ` : ${market.error}` : ""}.</span>
            : mv && mv.estimate === null ? <span>{mv.message || "Pas assez d'annonces comparables."}</span>
            : "Non disponible"}
      <span className="rp-sub">
        {c.prix_marche_bas_eur && c.prix_marche_haut_eur
          ? `Prix courant pour cette voiture : de ${eur(c.prix_marche_bas_eur)} à ${eur(c.prix_marche_haut_eur)}. `
          : ""}
        {c.prix_marche_n
          ? `Calculé sur ${c.prix_marche_n} annonces comparables en ligne (${mv?.criteres || "même modèle, années et kilométrages proches"}), ${CONF_LABEL[c.prix_marche_confiance || ""] || "confiance moyenne"}, ajusté à l'âge, au kilométrage, au carburant et à la puissance.`
          : "Estimée à partir d'annonces comparables en ligne, ajustée à l'âge, au kilométrage, au carburant et à la puissance."}
      </span>
      {mv?.comparables && mv.comparables.length > 0 && (
        <>
          <span className="rp-sub" style={{ marginTop: 10 }}>Annonces les plus proches :</span>
          <ul className="rp-comps">
            {mv.comparables.map((x, i) => (
              <li key={i}>
                {x.url ? <a href={x.url} target="_blank" rel="noopener noreferrer">{eurN(x.prix_eur)}</a> : <b>{eurN(x.prix_eur)}</b>}
                {" "}· {x.annee} · {x.km.toLocaleString("fr-FR")} km{x.puissance_kw ? ` · ${x.puissance_kw} kW` : ""} · {srcNom(x.source)}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

// Styles du rapport imprimé : fond blanc, encre sombre, pas d'animation, pas de coupure au milieu d'un bloc.
const PRINT_CSS = `
@page{size:A4;margin:14mm 12mm}
html,body{background:#fff;margin:0}
html body .rp{--line:#D3DAE3;--track:#E4E9EF;--panel:#F4F6F9;--chalk:#101823;--fog:#4F5D72;--signal:#0B6E99;
  --good:#16865F;--mid:#A86B00;--low:#C0392B;-webkit-print-color-adjust:exact;print-color-adjust:exact;font-size:12.5px}
.rp-arc.anim{animation:none!important}
.rp-noprint{display:none!important}
.rp-printonly{display:block!important}
.rp-head{margin:0 0 18px!important;padding-bottom:10px;border-bottom:1px solid var(--line)}
.rp-select{display:none!important}
.rp-more summary{display:none}
.rp-h{margin-top:30px!important;font-size:21px!important;break-after:avoid}
.rp-top{grid-template-columns:auto 1fr auto!important;gap:24px!important}
.rp-photo{width:170px!important;height:120px!important;order:0!important}
.rp-dials{grid-template-columns:repeat(4,1fr)!important;padding:18px 10px!important}
.rp-two{grid-template-columns:1fr 1fr!important;gap:28px!important}
.rp-row{grid-template-columns:200px 1fr!important}
.rp-row,.rp-bar,.rp-cell,.rp-eng,.rp-check,.rp-list li,.sv-carte{break-inside:avoid}
.sv-carte,.sv-crans i,.sv-lampe{animation:none!important}
.sv-trace,.sv-voiture{animation:none!important}
.sv-cartes{grid-template-columns:1fr 1fr!important;gap:10px!important}
.sv-feu{background:#1B2330!important}
.rp-srcs a,.rp-comps a{color:var(--signal)}
.rp-srcs a::after,.rp-comps a::after{content:" — " attr(href);color:var(--fog);font-size:10.5px;word-break:break-all}
`;

// engineAI : lance l'analyse IA du moteur (payante, une fois par voiture grâce au cache serveur).
// Désactivée pour l'exemple de la page d'accueil, affiché à chaque visite.
// premium : affiche la valeur de marché estimée (offre Premium, outil DMG). Sinon, le bilan est
// calculé sans elle et un encart indique qu'elle fait partie de l'offre Premium.
export default function Report({ c: input, market, engineAI = false, premium = false }: { c: Candidate; animate?: boolean; market?: MarketState; engineAI?: boolean; premium?: boolean }) {
  const rootRef = useRef<HTMLDivElement>(null);
  // Animations lancées quand le bloc devient visible (bilan fraîchement calculé ou exemple de l'accueil).
  const [topRef, runTop] = useInView<HTMLDivElement>();
  const [notesRef, runNotes] = useInView<HTMLDivElement>();
  const c: Candidate = premium ? input : { ...input, ...SANS_MARCHE };
  const raw0 = bilan(c);
  const raw = premium ? raw0 : {
    ...raw0,
    notes: raw0.notes.map((n) => n.key === "prix" && n.value === null
      ? { ...n, verdict: "Offre Premium", detail: "L'écart au prix du marché, calculé sur des annonces comparables, fait partie de l'offre Premium." }
      : n),
  };
  // Région de la carte grise : mémorisée dans ce navigateur, fourchette nationale par défaut.
  const [region, setRegion] = useState<string>("");
  useEffect(() => {
    try { const v = window.localStorage.getItem("av-region"); if (v) setRegion(v); } catch { /* stockage indisponible */ }
  }, []);
  const choisirRegion = (v: string) => {
    setRegion(v);
    try { window.localStorage.setItem("av-region", v); } catch { /* stockage indisponible */ }
  };
  const couts = coutsFrance(c, region || null);
  const b = {
    ...raw, verdict: nb(raw.verdict), resume: nb(raw.resume),
    forts: raw.forts.map(nb), vigilances: raw.vigilances.map(nb), questions: raw.questions.map(nb),
    notes: raw.notes.map((n) => ({ ...n, detail: nb(n.detail) })),
  };
  const [done, setDone] = useState<Record<number, boolean>>({});
  const fr = isFr(c.source);
  const checks = fr
    ? [
        "Procès-verbal du dernier contrôle technique (moins de 6 mois) et carnet d'entretien obtenus.",
        "Historique vérifié sur Histovec (rapport officiel demandé au vendeur) et VIN contrôlé.",
        "Essai routier fait, moteur démarré à froid.",
        "Points de vigilance du moteur contrôlés par un mécanicien.",
        "Identité du vendeur et carte grise vérifiées, certificat de non-gage obtenu.",
        "Aucun paiement avant d'avoir vu le véhicule et les documents.",
      ]
    : [
        "Rapports de contrôle technique allemands (HU/TÜV) et carnet d'entretien obtenus.",
        "Historique et VIN vérifiés (carVertical ou Histovec).",
        "Essai routier fait, moteur démarré à froid.",
        "Points de vigilance du moteur contrôlés par un mécanicien.",
        "Identité du vendeur et carte grise (Fahrzeugbrief) vérifiées.",
        "Aucun paiement avant d'avoir vu le véhicule et les documents.",
      ];
  // Analyse IA de la motorisation : marque et modèle de l'annonce, déduction des règles comme piste.
  const mo = raw.moteur;
  const words = (c.titre || "").split(/\s+/).filter(Boolean);
  const aiInput: EngineAIInput | null = (c.marque || words[0]) && (c.modele || words[1])
    ? {
        make: c.marque || words[0], model: c.modele || words[1], year: c.annee,
        fuel: c.carburant || null, power_kw: c.puissance_kw || mo.kw || null,
        power_ch: c.puissance_kw || mo.kw ? Math.round((c.puissance_kw || mo.kw || 0) / 0.7355) : null,
        title: c.titre || null, description: c.description ? c.description.slice(0, 2500) : null,
        hint: mo.label ? `${mo.label} (confiance ${mo.confiance ? CONFIANCE_LABEL[mo.confiance].toLowerCase() : "?"}) : ${mo.explication}` : null,
      }
    : null;
  const sticker = b.critair;
  const vehLine = [String(c.annee), km(c.km), c.carburant, c.puissance_kw ? `${c.puissance_kw} kW` : null]
    .filter(Boolean).join(", ");
  const today = new Date().toLocaleDateString("fr-FR", { day: "2-digit", month: "long", year: "numeric" });

  // Rapport PDF : le bilan est recopié dans une fenêtre propre (fond blanc), puis la boîte
  // d'impression s'ouvre ; choisir « Enregistrer au format PDF ». Fonctionne aussi sur mobile.
  // Logo du PDF : le fichier SVG est recopié dans le document imprimé (pas de chargement à attendre).
  const logoSvg = useRef<string>("");
  useEffect(() => {
    fetch("/brand/logo-statique.svg").then((r) => (r.ok ? r.text() : "")).then((t) => {
      logoSvg.current = t.replace(/<\?xml[^>]*>/, "").replace(/ width="\d+" height="\d+"/, "")
        .replace("<svg ", '<svg height="34" width="21" style="display:block" ');
    }).catch(() => {});
  }, []);

  function downloadPdf() {
    const node = rootRef.current;
    if (!node) return;
    const html = logoSvg.current
      ? node.outerHTML.replace(/<img[^>]*logo-statique\.svg[^>]*>/, logoSvg.current)
      : node.outerHTML;
    const w = window.open("", "_blank");
    if (!w) { window.print(); return; }
    const titre = (c.titre || "vehicule").replace(/[<>&"]/g, "");
    w.document.open();
    w.document.write(`<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>Rapport AutoVerdicts - ${titre}</title>`
      + `<base href="${window.location.origin}/"><meta name="viewport" content="width=device-width,initial-scale=1"><style>${CSS}${VIZ_CSS}${PRINT_CSS}</style></head>`
      + `<body>${html}</body></html>`);
    w.document.close();
    w.document.querySelectorAll("details").forEach((d) => { d.open = true; });
    const go = () => { w.focus(); w.print(); };
    const imgs = Array.from(w.document.images);
    if (imgs.length === 0) { setTimeout(go, 300); return; }
    let left = imgs.length;
    const done1 = () => { left -= 1; if (left <= 0) go(); };
    imgs.forEach((im) => { if (im.complete) done1(); else { im.onload = done1; im.onerror = done1; } });
    setTimeout(() => { if (left > 0) { left = 0; go(); } }, 4000);
  }

  return (
    <div className="rp" ref={rootRef}>
      <style>{CSS + VIZ_CSS}</style>

      <div className="rp-head">
        <div className="rp-head-l">
          <span className="rp-noprint"><LogoMark height={24} tone="light" /></span>
          <span className="rp-printonly"><LogoMark height={24} variante="statique" /></span>
          <span>Rapport édité le {today}</span>
        </div>
        {c.url && <div className="rp-printonly" style={{ color: "var(--fog)", fontSize: 11, wordBreak: "break-all", width: "100%" }}>Annonce : {c.url}</div>}
        <button type="button" className="rp-pdf rp-noprint" onClick={downloadPdf} disabled={premium && market?.state === "loading"}
          title="Dans la fenêtre qui s'ouvre, choisissez « Enregistrer au format PDF »">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
            <path d="M12 3v12m0 0l-5-5m5 5l5-5M4 19h16" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          {premium && market?.state === "loading" ? "Estimation du prix en cours…" : "Rapport PDF"}
        </button>
      </div>

      <div className="rp-top" ref={topRef}>
        <FeuTricolore value={b.globale} run={runTop} />
        <div>
          <p className="rp-kicker">Note globale, sur {b.evalues} critères évalués</p>
          <div className="rp-score">
            {b.globale === null ? <span>?</span> : <span><Compteur value={b.globale} run={runTop} ms={1500} /></span>}<small>/20</small>
          </div>
          <h2 className="rp-verdict">{b.verdict}</h2>
          <p className="rp-resume">{b.resume}</p>
          <Route value={b.globale} run={runTop} />
          <div className="rp-car">
            <div><strong>{c.titre || "Véhicule"}</strong><br /><span>{vehLine}</span></div>
            <div className="rp-price">{eur(c.prix_eur)}</div>
          </div>
        </div>
        {c.image && (
          <img className="rp-photo" src={c.image} alt="" referrerPolicy="no-referrer"
            onError={(e) => { e.currentTarget.style.display = "none"; }} />
        )}
      </div>

      <h3 className="rp-h">Le détail, critère par critère</h3>
      <p className="rp-hint">Vert : rassurant. Orange : à vérifier. Rouge : point faible. Feux éteints : l'annonce ne donne pas assez d'informations pour noter.</p>
      <div className="sv-cartes" ref={notesRef}>
        {b.notes.map((n: Note, i) => {
          const f = feu(n.value);
          const d = i * 90;
          return (
            <div key={n.key} className={`sv-carte ${f || "na"}${runNotes ? " run" : ""}`} style={{ ["--d" as string]: `${d}ms` } as React.CSSProperties}>
              <div className="sv-carte-h">
                <h4><MiniFeux value={n.value} />{n.label}</h4>
                {n.value === null
                  ? <span className="sv-note na">Non noté</span>
                  : <span className="sv-note"><Compteur value={n.value} run={runNotes} delay={d} /><small>/20</small></span>}
              </div>
              <Crans value={n.value} run={runNotes} delay={d + 150} />
              <span className={`sv-mot ${f || "na"}`}>{n.verdict}{n.partial && n.value !== null ? " · partiel" : ""}</span>
              <p className="sv-why">{n.detail}</p>
            </div>
          );
        })}
      </div>

      <h3 className="rp-h">À retenir</h3>
      <div className="rp-two" style={{ marginTop: 22 }}>
        <div>
          <h3><i style={{ background: "var(--good)" }} />Points forts</h3>
          {b.forts.length
            ? <ul className="rp-list">{b.forts.map((t, i) => <li key={i}>{t}</li>)}</ul>
            : <p className="rp-hint">Aucun point fort net d'après les données disponibles.</p>}
        </div>
        <div>
          <h3><i style={{ background: "var(--mid)" }} />Points de vigilance</h3>
          <ul className="rp-list">{b.vigilances.map((t, i) => <li key={i}>{t}</li>)}</ul>
        </div>
      </div>

      <h3 className="rp-h">{fr ? "Prix et coût d'achat" : "Prix et coût une fois en France"}</h3>
      <dl className="rp-rows" style={{ marginTop: 18 }}>
        <div className="rp-row"><dt>Prix de l'annonce</dt><dd><b>{eur(c.prix_eur)}</b></dd></div>
        <div className="rp-row"><dt>Valeur de marché estimée</dt><dd>
          {premium ? <MarketValueCell c={c} market={market} /> : (
            <div className="rp-premium">
              <span className="rp-lock" aria-hidden="true">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></svg>
              </span>
              <div>
                <b>Offre Premium</b>
                <span>Valeur de marché de cette voiture et écart de prix, calculés en direct sur des annonces comparables (même modèle, carburant, puissance, années et kilométrages voisins).</span>
              </div>
            </div>
          )}
        </dd></div>
        <div className="rp-row"><dt>Carte grise</dt><dd>
          <b>{fourchette(couts.carteGrise)}</b>
          <span className="rp-sub">{couts.region ? `Tarif ${couts.region.nom}.` : "Selon votre région : choisissez-la pour le montant exact."}</span>
          <select className="rp-select" value={region} onChange={(e) => choisirRegion(e.target.value)} aria-label="Région de la carte grise">
            <option value="">Toutes les régions de métropole</option>
            {REGIONS.map((r) => <option key={r.code} value={r.code}>{r.nom} ({r.cv.toLocaleString("fr-FR")} € par CV)</option>)}
          </select>
          <details className="rp-more">
            <summary>Détail du calcul</summary>
            <ul className="rp-dets">
              {couts.lignes.map((l) => (
                <li key={l.label}><span>{l.label}</span><b>{l.montant ? fourchette(l.montant) : "Non calculable"}</b><em>{nb(l.detail)}</em></li>
              ))}
            </ul>
          </details>
        </dd></div>
        {couts.frais.length > 0 && (
          <div className="rp-row"><dt>Frais d'import</dt><dd>
            <b>{fourchette({ bas: couts.frais.reduce((t, l) => t + (l.montant?.bas || 0), 0), haut: couts.frais.reduce((t, l) => t + (l.montant?.haut || 0), 0) })}</b>
            <span className="rp-sub">Rapatriement, certificat de conformité, contrôle technique et plaques (estimations courantes).</span>
            <details className="rp-more">
              <summary>Détail des frais</summary>
              <ul className="rp-dets">
                {couts.frais.map((l) => (
                  <li key={l.label}><span>{l.label}</span><b>{l.montant ? fourchette(l.montant) : "—"}</b><em>{nb(l.detail)}</em></li>
                ))}
              </ul>
            </details>
          </dd></div>
        )}
        <div className="rp-row"><dt>{fr ? "Coût total, carte grise comprise" : "Coût total une fois immatriculée en France"}</dt><dd>
          <span className="rp-total">{fourchette(couts.total)}</span>
          <span className="rp-sub">
            {fr
              ? "Prix de l'annonce et carte grise de changement de titulaire. Voiture déjà immatriculée en France : ni malus ni frais d'import."
              : "Prix de l'annonce, carte grise avec malus, et frais d'import. Fourchette basse et haute ; choisissez votre région pour l'affiner."}
          </span>
          {couts.avertissements.map((t, i) => <div key={i} className="rp-warn">{nb(t)}</div>)}
        </dd></div>
      </dl>

      {sticker && (
        <>
          <h3 className="rp-h">Crit'Air et zones à faibles émissions</h3>
          <div className="rp-crit" style={{ marginTop: 18 }}>
            <div className={sticker.classe === "Non classée" ? "rp-vignette nc" : "rp-vignette"} style={{ background: sticker.couleur }}>
              {sticker.classe}
            </div>
            <div>
              <div style={{ fontWeight: 600, fontSize: 18 }}>
                {sticker.classe === "Non classée" ? "Non classé Crit'Air" : `Crit'Air ${sticker.classe}`}, norme {sticker.euro}
              </div>
              <p className="rp-hint" style={{ margin: "6px 0 0" }}>{sticker.zfe} Classe estimée à partir du carburant et de l'année ; la classe exacte figure sur le certificat d'immatriculation.</p>
            </div>
          </div>
        </>
      )}

      <h3 className="rp-h">Kilométrage</h3>
      <dl className="rp-rows" style={{ marginTop: 18 }}>
        <div className="rp-row"><dt>Kilométrage affiché</dt><dd><b>{km(c.km)}</b></dd></div>
        <div className="rp-row"><dt>Moyenne par an</dt><dd>{b.kmAn ? `${b.kmAn.toLocaleString("fr-FR")} km` : "Non calculable"}</dd></div>
        <div className="rp-row"><dt>Lecture</dt><dd>
          {b.mileage ? nb(b.mileage.text) : "Dans la fourchette habituelle (5 000 à 30 000 km par an selon l'usage et la région)."}
        </dd></div>
      </dl>

      <h3 className="rp-h">Motorisation et fiabilité</h3>
      {mo.label ? (
        <dl className="rp-rows" style={{ marginTop: 18 }}>
          <div className="rp-row"><dt>Moteur déduit</dt><dd>
            <b>{mo.label}</b>
            {mo.confiance && <span className={`rp-conf ${mo.confiance}`}>Confiance {CONFIANCE_LABEL[mo.confiance].toLowerCase()}</span>}
            <span className="rp-sub">{nb(mo.explication)}</span>
            {mo.alternatives.length > 0 && <span className="rp-sub">Autres possibilités : {mo.alternatives.join(" · ")}.</span>}
          </dd></div>
        </dl>
      ) : (
        <p className="rp-hint">{nb(mo.explication)} Demandez au vendeur le code moteur (carte grise, carnet d'entretien) pour connaître ses problèmes connus.</p>
      )}
      {engineAI && <EngineAI input={aiInput} />}
      {b.engines.length > 0 && (
        <>
          <p className="rp-hint">Seuls les problèmes appuyés par une source publique sont retenus, pour l'année de cette voiture. Niveaux de preuve : {PREUVE_LABEL.officiel.toLowerCase()} ({PREUVE_DETAIL.officiel}), {PREUVE_LABEL.enquete.toLowerCase()}, {PREUVE_LABEL.retours.toLowerCase()}.</p>
          {b.engines.map((e) => (
            <div key={e.id} className="rp-eng">
              <h3>{e.label}</h3>
              <dl className="rp-rows">
                {e.avantages.map((t, i) => <div className="rp-row" key={"a" + i}><dt><span className="rp-tag g">Point fort</span></dt><dd>{t}.</dd></div>)}
                {e.problemes.length === 0 && (
                  <div className="rp-row"><dt><span className="rp-tag g">Problème documenté</span></dt><dd>Aucun problème grave documenté pour cette année.</dd></div>
                )}
                {e.problemes.map((p, i) => {
                  const lvl = bestPreuve(p);
                  return (
                    <div className="rp-row" key={"p" + i}>
                      <dt><span className={p.gravite === "majeur" ? "rp-tag r" : "rp-tag a"}>{p.gravite === "majeur" ? "Problème majeur" : "Problème connu"}</span></dt>
                      <dd>
                        {p.texte}.{p.de ? <span style={{ color: "var(--fog)" }}> Concerne {p.a && p.a !== p.de ? `${p.de} à ${p.a}` : p.de}.</span> : null}
                        <span className={`rp-badge ${lvl}`}>{PREUVE_LABEL[lvl]}</span>
                        <SourceList sources={p.sources} />
                      </dd>
                    </div>
                  );
                })}
                {e.vigilance.map((t, i) => <div className="rp-row" key={"v" + i}><dt><span className="rp-tag a">Point de vigilance</span></dt><dd>{t}.</dd></div>)}
              </dl>
            </div>
          ))}
        </>
      )}

      <h3 className="rp-h">Questions à poser au vendeur</h3>
      <ul className="rp-list" style={{ marginTop: 18 }}>{b.questions.map((q, i) => <li key={i}>{q}</li>)}</ul>

      <h3 className="rp-h">Avant d'acheter</h3>
      <p className="rp-hint">Cochez au fur et à mesure.</p>
      <div className="rp-checks">
        {checks.map((t, i) => (
          <label key={i} className={done[i] ? "rp-check done" : "rp-check"}>
            <input type="checkbox" checked={!!done[i]} onChange={() => setDone({ ...done, [i]: !done[i] })} />
            <span>{t}</span>
          </label>
        ))}
      </div>

      <div className="rp-method">
        <p><strong style={{ color: "var(--chalk)", fontWeight: 600 }}>Comment les notes sont calculées.</strong> Chaque note sur 20 applique des règles fixes et identiques pour toutes les annonces : problèmes documentés et sourcés du moteur, âge, kilométrage, complétude de l'annonce, contrôle technique, dommages déclarés, Crit'Air, et évaluation de prix du site d'annonce quand elle existe. La note globale est une moyenne pondérée des seules notes évaluées.</p>
        {premium && <p>Le prix de marché est calculé en direct sur des annonces comparables (même modèle, carburant et puissance proches, années et kilométrages voisins), sans les annonces accidentées, en doublon ou aberrantes : une régression sur l'âge et le kilométrage donne le prix attendu pour cette voiture, et la fourchette correspond au prix courant, du quart le moins cher au quart le plus cher.</p>}
        <p>La carte grise suit le calcul officiel 2026 : puissance fiscale × tarif du cheval fiscal de la région (moitié prix à partir de 10 ans) + 13,76 € de taxes fixes ; pour une voiture importée, malus CO2 et malus au poids du barème de l'année de 1re immatriculation, réduits de la décote forfaitaire liée à l'âge. Les frais d'import sont des estimations courantes.</p>
        <p>Les données viennent de l'annonce, donc du vendeur, et ne sont pas vérifiées. Ce bilan est indicatif : ce n'est ni une expertise ni un conseil d'achat, et il ne remplace pas vos propres vérifications.</p>
        <p style={{ marginBottom: 4 }}>Pour vérifier les rappels et la fiabilité d'un modèle :</p>
        <SourceList sources={SOURCES_GENERALES} />
      </div>
    </div>
  );
}
