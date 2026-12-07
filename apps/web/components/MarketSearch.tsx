"use client";
// Outil interne DJOHN MARA GAMOS : recherche des meilleures affaires sur un marché.
//  - market="de" : Allemagne (mobile.de, AutoScout24, Kleinanzeigen), coût posé avec import et malus ;
//  - market="fr" : France (Leboncoin, La Centrale, AutoScout24 France), voiture déjà immatriculée.
// Même collecte, même tri et même note bon plan sur 100 pour les deux marchés.
import { useState, useEffect } from "react";
import Link from "next/link";
import type { Candidate, SearchResults } from "@/lib/types";
import { VEHICLES } from "@/lib/vehicles";
import { bestPreuve, PREUVE_LABEL } from "@/lib/engines";
import { identifyEngine, CONFIANCE_LABEL } from "@/lib/powertrain";
import { sourcesOf, srcNom, type Market } from "@/lib/markets";
import PlaqueTool from "@/components/PlaqueTool";
import ServerStatus from "@/components/ServerStatus";
import { API, ensureServer, markServerOk, useServerStatus } from "@/lib/server";
import { mileageFlag } from "@/lib/checks";

type SiteProgress = { etat: "en_cours" | "termine" | "erreur"; annonces?: number; erreur?: string };
type JobStatus = { state: "running" | "done"; elapsed_s: number; progress: Record<string, SiteProgress>; result?: SearchResults };

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

const INK = "#17140d", SAND = "#efe7cf", GOLD = "#efa808";
const BLUE = "#2f6f9f", RED = "#b2321f", GREEN = "#3e7d34", OCRE = "#9c6b00";

const eur = (n: number | null | undefined) =>
  n === null || n === undefined ? "n/a" : Math.round(n).toLocaleString("fr-FR") + " EUR";
const km = (n: number) => n.toLocaleString("fr-FR") + " km";

const panel: React.CSSProperties = {
  background: SAND, border: `3px solid ${INK}`, borderRadius: 4,
  padding: 18, marginBottom: 16, boxShadow: "5px 5px 0 rgba(0,0,0,0.35)",
};
const label: React.CSSProperties = {
  color: "#5c5338", fontSize: 12.5, fontWeight: 600,
  textTransform: "uppercase", letterSpacing: 0.5,
};
const hint: React.CSSProperties = { color: "#6b6246", fontSize: 12, marginTop: 4, lineHeight: 1.4 };
const input: React.CSSProperties = {
  background: "#fffef7", color: INK, border: `2px solid ${INK}`,
  borderRadius: 3, padding: "9px 11px", fontSize: 14,
  fontFamily: '"Oswald", sans-serif', boxSizing: "border-box", width: "100%",
};
const btn = (bg: string, disabled: boolean): React.CSSProperties => ({
  padding: "11px 20px", background: disabled ? "#9a926f" : bg, color: INK,
  border: `2px solid ${INK}`, borderRadius: 3, fontFamily: '"Anton", sans-serif',
  letterSpacing: 0.8, textTransform: "uppercase", fontSize: 14,
  cursor: disabled ? "default" : "pointer", boxShadow: "3px 3px 0 rgba(0,0,0,0.4)",
});
const sectionTitle: React.CSSProperties = {
  fontFamily: '"Anton", sans-serif', fontSize: 20, color: INK,
  textTransform: "uppercase", letterSpacing: 0.8, margin: "26px 0 10px",
};
const grid = (min: number): React.CSSProperties => ({
  display: "grid", gridTemplateColumns: `repeat(auto-fit, minmax(${min}px, 1fr))`, gap: 10,
});

const PAYS: Record<Market, { nom: string; slogan: string; zone: string; href: string; onglet: string }> = {
  de: { nom: "Allemagne", slogan: "Les bons plans auto en Allemagne, sans les arnaques", zone: "toute l'Allemagne", href: "/admin", onglet: "Allemagne (import)" },
  fr: { nom: "France", slogan: "Les bons plans auto en France, sans les arnaques", zone: "toute la France", href: "/admin/france", onglet: "France" },
};
const FUELS = [
  { id: "diesel", nom: "Diesel" }, { id: "essence", nom: "Essence" },
  { id: "hybride", nom: "Hybride" }, { id: "electrique", nom: "Electrique" },
];
const loadMsgs = (market: Market) => [
  `Interrogation de ${sourcesOf(market).map((s) => s.nom).join(", ")}...`,
  "Recuperation des annonces...",
  "Analyse des prix et detection des risques...",
  "Classement des meilleures affaires...",
  "Presque fini, encore quelques secondes...",
];

// Date de publication de l'annonce sur le site, avec l'ancienneté en jours.
function datePub(c: Candidate): string {
  if (!c.date_annonce) return `Date de publication non communiquee par ${srcNom(c.source)}`;
  const d = new Date(c.date_annonce + "T00:00:00");
  if (isNaN(d.getTime())) return `Date de publication non communiquee par ${srcNom(c.source)}`;
  const today = new Date(); today.setHours(0, 0, 0, 0);
  const n = Math.round((today.getTime() - d.getTime()) / 86400000);
  const quand = n <= 0 ? "aujourd'hui" : n === 1 ? "hier" : `il y a ${n} jours`;
  return `Publiee le ${d.toLocaleDateString("fr-FR", { day: "numeric", month: "long", year: "numeric" })} (${quand})`;
}

// Note « bon plan » sur 100 : memes criteres et memes poids que le serveur (engine/ranking.py).
const CRITERES: { key: string; nom: string; max: number }[] = [
  { key: "prix", nom: "Prix", max: 40 },
  { key: "etat", nom: "Etat", max: 25 },
  { key: "usage", nom: "Usage", max: 15 },
  { key: "fraicheur", nom: "Fraicheur", max: 10 },
  { key: "transparence", nom: "Transparence", max: 5 },
  { key: "vendeur", nom: "Vendeur", max: 5 },
];
const AVIS_SITE: Record<string, string> = {
  GREAT_PRICE: "tres bon prix", VERY_GOOD_PRICE: "tres bon prix", GOOD_PRICE: "bon prix",
  REASONABLE_PRICE: "prix correct", FAIR_PRICE: "prix correct", INCREASED_PRICE: "prix un peu eleve",
  HIGH_PRICE: "prix eleve", VERY_HIGH_PRICE: "prix tres eleve",
};
const fmt = (n: number) => (Math.round(n * 10) / 10).toLocaleString("fr-FR");

const keyOf = (c: Candidate) => c.url || `${c.titre}|${c.prix_eur}|${c.km}`;
function mergeByKey(prev: Candidate[], next: Candidate[]): Candidate[] {
  const seen = new Set(prev.map(keyOf));
  return [...prev, ...next.filter((c) => !seen.has(keyOf(c)))];
}

function dealBadge(c: Candidate): { t: string; col: string } {
  const grave = c.risks.some((r) => /arnaque|accident/i.test(r));
  if (grave) return { t: "A eviter", col: RED };
  if (c.score >= 70) return { t: "Bon plan", col: GREEN };
  if (c.score >= 55) return { t: "Correct", col: OCRE };
  return { t: "Moyen", col: "#c65d12" };
}

// Explication complete et exacte du choix des annonces (a garder alignee sur ranking.py et search_sources.py).
function Methode({ market }: { market: Market }) {
  const fr = market === "fr";
  const sites = sourcesOf(market).map((s) => s.nom).join(", ");
  const th: React.CSSProperties = { textAlign: "left", padding: "6px 8px", borderBottom: `2px solid ${INK}`, fontSize: 12 };
  const td: React.CSSProperties = { padding: "6px 8px", borderBottom: "1px solid #c9bd97", fontSize: 12, verticalAlign: "top", lineHeight: 1.45 };
  const p: React.CSSProperties = { fontSize: 12.5, lineHeight: 1.55, margin: "6px 0" };
  const h: React.CSSProperties = { fontFamily: '"Anton", sans-serif', fontSize: 14, letterSpacing: 0.5, margin: "16px 0 4px", textTransform: "uppercase" };
  return (
    <details style={panel}>
      <summary style={{ cursor: "pointer", fontFamily: '"Anton", sans-serif', fontSize: 17, color: INK, textTransform: "uppercase", letterSpacing: 0.6 }}>
        Comment les annonces sont choisies et notees
      </summary>
      <p style={p}>Objectif : trouver ce qu'un chasseur de bonnes affaires professionnel proposerait a son client, une voiture <b>fiable, en bon etat et pas chere</b>.
        Les trois sites ({sites}) sont traites exactement de la meme facon.</p>

      <div style={h}>1. Collecte</div>
      <p style={p}>Pour N annonces demandees, chaque site coche est interroge pour au moins 20 annonces (60 au maximum).
        Les trois sites recoivent directement vos filtres (marque, modele, budget, annee, km), sur {PAYS[market].zone}, les annonces les plus recentes d'abord.
        {fr
          ? " Sur Leboncoin (et sur La Centrale quand le modele demande est plus precis que leur classement, par exemple « 320 » dans « Série 3 »), on verifie en plus que le modele figure dans l'annonce."
          : " Sur Kleinanzeigen, on verifie en plus que le modele figure dans le titre (sinon l'annonce est ecartee), et on demande 20 % d'annonces en plus pour compenser."}
        Vos filtres sont de toute facon reverifies ensuite sur chaque annonce.</p>

      <div style={h}>2. Annonces ecartees avant le classement</div>
      <ul style={{ ...p, paddingLeft: 18 }}>
        <li><b>Publiees il y a plus de 30 jours</b> (ou plus que la fraicheur choisie) : une vraie bonne affaire ne reste pas un mois en ligne. Les annonces dont le site ne donne pas la date sont gardees.</li>
        <li><b>Illisibles</b> : sans prix, sans kilometrage ou sans annee.</li>
        <li><b>Hors criteres</b> : budget, annee, kilometrage ou carburant en dehors de vos filtres.</li>
        <li><b>Doublons</b> : la meme voiture publiee sur deux sites (meme annee, meme km, meme prix). On garde l'annonce la plus complete.</li>
      </ul>

      <div style={h}>3. Prix du marche estime</div>
      <p style={p}>Pour chaque voiture, on estime le prix normal pour son age et son kilometrage, a partir des AUTRES annonces de la meme recherche :
        sans les accidentees, les doublons et les prix aberrants, avec le meme carburant et une puissance proche (+/- 20 %) quand il en reste assez.
        Calcul sur le logarithme du prix (une voiture perd un pourcentage par an, pas un montant fixe) : regression sur l'age et le kilometrage,
        corrigee des annonces trop eloignees, bornee entre 50 % et 180 % du prix median. De 3 a 7 comparables : mediane ramenee a l'age et au km
        (decote standard 9 %/an et 2 %/10 000 km), confiance faible. Moins de 3 : prix median du lot.
        L'ecart a ce prix est la base du critere Prix. La fourchette affichee va du quart le moins cher au quart le plus cher des annonces equivalentes.</p>

      <div style={h}>4. Note bon plan sur 100</div>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 520 }}>
          <thead><tr><th style={th}>Critere</th><th style={th}>Points</th><th style={th}>Calcul</th></tr></thead>
          <tbody>
            <tr><td style={td}><b>Prix</b></td><td style={td}>40</td><td style={td}>20 % sous le marche ou mieux : 40. Au prix du marche : 22. 24 % au-dessus ou plus : 0 (lineaire entre les deux).
              Prix 40 % sous le marche ou plus : 10 seulement, signale « risque d'arnaque ou de vice cache ». Prix non comparable : 20.</td></tr>
            <tr><td style={td}><b>Etat</b></td><td style={td}>25</td><td style={td}>Part de 25. Accidente : −25. Etat non declare : −3. Controle technique a refaire : −8 ; non precise : −3.
              4 proprietaires ou plus : −8 ; 3 proprietaires : −4 ; nombre non precise : −2.</td></tr>
            <tr><td style={td}><b>Usage</b></td><td style={td}>15</td><td style={td}>Km par an : 12 000 ou moins : 15 ; jusqu'a 18 000 : 12 ; jusqu'a 25 000 : 8 ; jusqu'a 30 000 : 5 ; au-dela : 2.
              Plus de 200 000 km : −4 ; plus de 250 000 km : −7.</td></tr>
            <tr><td style={td}><b>Fraicheur</b></td><td style={td}>10</td><td style={td}>Publiee depuis 3 jours ou moins : 10 ; 7 jours : 8 ; 14 jours : 6 ; 30 jours : 3. Date inconnue : 5.</td></tr>
            <tr><td style={td}><b>Transparence</b></td><td style={td}>5</td><td style={td}>Proportion des informations fournies : puissance, controle technique, etat, proprietaires, photo, carburant.</td></tr>
            <tr><td style={td}><b>Vendeur</b></td><td style={td}>5</td><td style={td}>Professionnel (garantie legale) : 5. Particulier ou inconnu : 3.</td></tr>
          </tbody>
        </table>
      </div>
      <p style={p}><b>Plafonds :</b> une voiture accidentee ne depasse jamais 40/100 ; un prix 40 % sous le marche ne depasse jamais 35/100.</p>
      <p style={p}><b>Note du site</b> ({fr ? "badge « Très bonne affaire » de La Centrale" : "« Sehr guter Preis »..."}) : affichee sur la fiche pour information, mais <b>elle ne compte pas</b> dans la note, car {fr ? "Leboncoin" : "Kleinanzeigen"} n'en a pas.</p>

      <div style={h}>5. Classement et badges</div>
      <p style={p}>Les N annonces avec la meilleure note sont affichees. La note est affichee en grand sous la photo, en couleur :
        <b style={{ color: GREEN }}> vert Bon plan</b> a partir de 70/100, <b style={{ color: OCRE }}>ocre Correct</b> de 55 a 69,
        <b style={{ color: "#c65d12" }}> orange Moyen</b> en dessous, <b style={{ color: RED }}>rouge A eviter</b> si la voiture est accidentee ou si le prix est suspect.
        <b> MAX VALUE</b> (violet) : entre 35 % et 40 % sous le marche.</p>
      <p style={p}><b>Cout affiche :</b> {fr
        ? "voiture deja immatriculee en France, donc ni frais d'import ni malus : c'est le prix de l'annonce (carte grise de changement de titulaire en plus, selon la region)."
        : "prix d'achat + frais d'import (transport, quitus fiscal, carte grise) + malus ecologique 2026 (CO2 et poids)."}</p>
      <p style={{ ...hint, marginTop: 8 }}>Limite : le prix du marche est compare aux annonces de la meme recherche, pas a une cote officielle. Le moteur est deduit de la marque, du modele, de l'annee, du carburant et de la puissance ; ses problemes documentes (avec leurs sources, selon l'annee) sont affiches sur chaque annonce mais ne comptent pas dans la note bon plan.</p>
    </details>
  );
}

function sortCands(list: Candidate[], key: string): Candidate[] {
  const a = [...list];
  switch (key) {
    case "prix_asc": return a.sort((x, y) => x.prix_eur - y.prix_eur);
    case "prix_desc": return a.sort((x, y) => y.prix_eur - x.prix_eur);
    case "km_asc": return a.sort((x, y) => x.km - y.km);
    case "annee_desc": return a.sort((x, y) => y.annee - x.annee);
    case "ecart_asc": return a.sort((x, y) => (x.ecart_marche_pct ?? 0) - (y.ecart_marche_pct ?? 0));
    case "annonce_recente": return a.sort((x, y) => (y.date_annonce || "").localeCompare(x.date_annonce || ""));
    default: return a;
  }
}

function CandCard({ c, rank, fallback, market }: { c: Candidate; rank: number; fallback: string; market: Market }) {
  const VIOLET = "#a435f0";
  const b = dealBadge(c);
  // Moteur : titre, puis deduction marque + modele + annee + carburant + puissance.
  const moteur = identifyEngine(c, null, fallback.split(" ")[0]);
  const engs = moteur.engines;
  const mf = mileageFlag(c);
  const ec = c.ecart_marche_pct;
  const maxValue = ec !== null && ec !== undefined && ec <= -35 && ec > -40;
  const marche = c.prix_marche_estime_eur ??
    (ec !== null && ec !== undefined && ec > -100 ? Math.round((c.prix_eur / (1 + ec / 100)) / 50) * 50 : null);
  return (
    <div style={{ ...panel, display: "flex", gap: 14, alignItems: "flex-start", flexWrap: "wrap" }}>
      <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 22, color: GOLD, minWidth: 30, textShadow: "2px 2px 0 #000" }}>#{rank}</div>
      <div style={{ width: 118, flex: "0 0 auto", display: "flex", flexDirection: "column", gap: 6 }}>
        {c.image ? (
          <img src={c.image} alt="" loading="lazy"
            style={{ width: 118, height: 88, objectFit: "cover", border: `2px solid ${INK}`, borderRadius: 3 }} />
        ) : (
          <div style={{ width: 118, height: 88, border: `2px dashed ${INK}`, borderRadius: 3, display: "grid", placeItems: "center", fontSize: 11, color: "#6b6246" }}>Pas de photo</div>
        )}
        {/* Note bon plan : couleur selon le seuil (vert >= 70, ocre 55-69, orange < 55, rouge si a eviter). */}
        <div title={`Note bon plan : ${fmt(c.score)} sur 100 (${b.t})`} style={{
          background: b.col, color: "#fff", border: `2px solid ${INK}`, borderRadius: 3,
          textAlign: "center", padding: "4px 2px 5px", boxShadow: "2px 2px 0 rgba(0,0,0,0.4)",
        }}>
          <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 26, lineHeight: 1, textShadow: "1px 1px 0 #000" }}>
            {Math.round(c.score)}<span style={{ fontSize: 13 }}>/100</span>
          </div>
          <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 11, letterSpacing: 0.8, textTransform: "uppercase", marginTop: 2 }}>{b.t}</div>
        </div>
        <div style={{ height: 6, background: "#d8cba0", border: `1px solid ${INK}`, borderRadius: 3, overflow: "hidden" }} aria-hidden="true">
          <div style={{ width: `${Math.max(0, Math.min(100, c.score))}%`, height: "100%", background: b.col }} />
        </div>
      </div>
      <div style={{ flex: "1 1 180px" }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <span style={{
            fontFamily: '"Anton", sans-serif', fontSize: 13, color: "#fff",
            background: b.col, border: `2px solid ${INK}`, padding: "2px 9px",
            textTransform: "uppercase", letterSpacing: 0.6,
          }}>{b.t}</span>
          {maxValue && (
            <span style={{
              fontFamily: '"Anton", sans-serif', fontSize: 13, color: "#fff",
              background: VIOLET, border: `2px solid ${INK}`, padding: "2px 9px",
              textTransform: "uppercase", letterSpacing: 0.8,
              boxShadow: `0 0 10px ${VIOLET}, 0 0 14px ${VIOLET}`,
            }}>MAX VALUE</span>
          )}
          <span style={{ fontFamily: '"Anton", sans-serif', fontSize: 15, color: INK }}>{c.titre || fallback}</span>
        </div>
        <div style={{ ...label, marginTop: 4 }}>
          {srcNom(c.source)} · {c.annee} · {km(c.km)} · {c.carburant || "?"}
          {c.puissance_kw ? ` · ${c.puissance_kw} kW` : ""}
          {c.seller_type ? ` · ${c.seller_type}` : ""}
        </div>
        <div style={{ fontSize: 12, marginTop: 3, color: c.date_annonce ? INK : "#8a7f5c", fontStyle: c.date_annonce ? "normal" : "italic" }}>
          {datePub(c)}
        </div>
        <div style={{ fontSize: 12, marginTop: 3 }} title={moteur.explication}>
          Moteur : <b>{moteur.label || "non identifie"}</b>
          {moteur.confiance ? <span style={{ color: "#6b6246" }}> (confiance {CONFIANCE_LABEL[moteur.confiance].toLowerCase()})</span> : null}
        </div>
        <div style={{ marginTop: 7, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
          <span style={{ fontFamily: '"Anton", sans-serif', fontSize: 13, letterSpacing: 0.4 }}>Note bon plan {fmt(c.score)}/100</span>
          {c.score_details && CRITERES.map((k) => (
            <span key={k.key} title={`${k.nom} : ${fmt(c.score_details?.[k.key] ?? 0)} sur ${k.max}`}
              style={{ fontSize: 11, border: `1px solid ${INK}`, borderRadius: 3, padding: "1px 6px", background: "#f7f0da" }}>
              {k.nom} {fmt(c.score_details?.[k.key] ?? 0)}/{k.max}
            </span>
          ))}
        </div>
        {c.price_rating && AVIS_SITE[c.price_rating.toUpperCase()] && (
          <div style={{ fontSize: 11.5, marginTop: 4, color: "#5c5338" }}>
            Avis de {srcNom(c.source)} : {AVIS_SITE[c.price_rating.toUpperCase()]} (pour information, non compte dans la note)
          </div>
        )}
        {c.risks.length > 0 && (
          <div style={{ marginTop: 7, display: "flex", gap: 7, flexWrap: "wrap" }}>
            {c.risks.map((r, j) => (
              <span key={j} style={{ fontSize: 11.5, color: RED, border: `1px solid ${RED}`, borderRadius: 3, padding: "2px 7px", fontWeight: 600 }}>{r}</span>
            ))}
          </div>
        )}
        {mf && (
          <div style={{
            marginTop: 8, fontSize: 12, lineHeight: 1.45, borderRadius: 3, padding: "6px 9px",
            border: `1px solid ${mf.level === "high" ? RED : INK}`,
            background: mf.level === "high" ? "#f3e2b8" : "#e4d9b5",
          }}>
            <span style={{ color: mf.level === "high" ? RED : INK, fontWeight: 700 }}>
              {mf.level === "high" ? "Usure : " : "Kilométrage : "}
            </span>
            {mf.text}
          </div>
        )}
        {engs.map((e) => (
          <div key={e.id} style={{ marginTop: 8, background: "#e4d9b5", border: `1px solid ${INK}`, borderRadius: 3, padding: "6px 9px", fontSize: 12, lineHeight: 1.45 }}>
            <div style={{ fontFamily: '"Anton", sans-serif', letterSpacing: 0.4 }}>{e.label}</div>
            {e.avantages.length > 0 && <div><span style={{ color: GREEN, fontWeight: 700 }}>Point fort : </span>{e.avantages.join(" ; ")}</div>}
            {e.problemes.map((p, i) => (
              <div key={i}>
                <span style={{ color: p.gravite === "majeur" ? RED : OCRE, fontWeight: 700 }}>{p.gravite === "majeur" ? "Probleme majeur" : "Probleme connu"} : </span>
                {p.texte}{p.de ? ` (${p.a && p.a !== p.de ? `${p.de} a ${p.a}` : p.de})` : ""}
                {" "}<span style={{ fontSize: 10.5, fontWeight: 700, border: `1px solid ${INK}`, borderRadius: 3, padding: "0 4px" }}>{PREUVE_LABEL[bestPreuve(p)]}</span>
                {" "}{p.sources.map((s, j) => (
                  <a key={s.url} href={s.url} target="_blank" rel="noopener noreferrer" title={`${s.titre} (${s.editeur})`} style={{ color: BLUE, marginLeft: 3 }}>[{j + 1}]</a>
                ))}
              </div>
            ))}
            {e.vigilance.length > 0 && <div><span style={{ color: OCRE, fontWeight: 700 }}>Vigilance : </span>{e.vigilance.join(" ; ")}</div>}
          </div>
        ))}
      </div>
      <div style={{ textAlign: "right", flex: "1 1 160px", minWidth: 150 }}>
        <div style={{ ...label, fontSize: 10.5, marginBottom: 1 }}>Prix de l'annonce</div>
        <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 20, color: INK, lineHeight: 1 }}>{eur(c.prix_eur)}</div>
        {marche !== null && (
          <div style={{ fontSize: 11.5, color: INK, marginTop: 6 }}>
            Prix du marche estime ~{eur(marche)}
            {c.prix_marche_bas_eur && c.prix_marche_haut_eur ? (
              <div style={{ fontSize: 10.5, color: "#6a5a2a" }}>
                fourchette {eur(c.prix_marche_bas_eur)} a {eur(c.prix_marche_haut_eur)}
                {c.prix_marche_n ? ` · ${c.prix_marche_n} comparables` : ""}{c.prix_marche_confiance ? ` · confiance ${c.prix_marche_confiance}` : ""}
              </div>
            ) : (
              <div style={{ fontSize: 10, color: "#6a5a2a" }}>(ajuste a l'age et au kilometrage)</div>
            )}
          </div>
        )}
        {ec !== null && ec !== undefined && (
          <div style={{ fontSize: 12.5, fontWeight: 700, marginTop: 4, color: ec <= 0 ? GREEN : OCRE }}>
            {ec <= 0 ? `${Math.abs(Math.round(ec))} % sous le marche` : `${Math.round(ec)} % au-dessus`}
          </div>
        )}
        {market === "de" ? (
          <div style={{ fontSize: 11.5, color: INK, marginTop: 6 }}>
            Cout estime une fois pose en France
            <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 15, color: INK }}>~{eur(c.cout_pose_estime_eur)}</div>
            <div style={{ fontSize: 9.5, color: "#6a5a2a", lineHeight: 1.3, marginTop: 2 }}>
              prix d'achat + frais d'import (transport, quitus fiscal, carte grise) + malus ecologique 2026 (CO2 et poids)
            </div>
          </div>
        ) : (
          <div style={{ fontSize: 9.5, color: "#6a5a2a", lineHeight: 1.3, marginTop: 6 }}>
            Deja immatriculee en France : ni import ni malus.<br />Carte grise de changement de titulaire en plus.
          </div>
        )}
        {c.url && (
          <a href={c.url} target="_blank" rel="noreferrer" style={{ color: BLUE, fontSize: 12.5, fontWeight: 600, display: "inline-block", marginTop: 8 }}>Voir l'annonce</a>
        )}
      </div>
    </div>
  );
}

const ONGLETS: { id: Market | "incidents" | "premium"; href: string; label: string }[] = [
  { id: "de", href: PAYS.de.href, label: PAYS.de.onglet },
  { id: "fr", href: PAYS.fr.href, label: PAYS.fr.onglet },
  { id: "premium", href: "/admin/premium", label: "Analyse premium" },
  { id: "incidents", href: "/admin/incidents", label: "Incidents" },
];

/** Onglets de l'admin : marchés, analyse premium d'un lien et journal des incidents. */
export function Onglets({ market }: { market: Market | "incidents" | "premium" }) {
  return (
    <nav style={{ display: "flex", gap: 8, marginTop: 14, flexWrap: "wrap" }} aria-label="Admin">
      {ONGLETS.map((o) => (
        <Link key={o.id} href={o.href} aria-current={o.id === market ? "page" : undefined} style={{
          fontFamily: '"Anton", sans-serif', fontSize: 13, letterSpacing: 0.8, textTransform: "uppercase", textDecoration: "none",
          padding: "6px 14px", border: `2px solid ${GOLD}`, borderRadius: 3,
          background: o.id === market ? GOLD : "transparent", color: o.id === market ? INK : GOLD,
        }}>{o.label}</Link>
      ))}
    </nav>
  );
}

export default function MarketSearch({ market }: { market: Market }) {
  const SOURCES = sourcesOf(market);
  const LOAD_MSGS = loadMsgs(market);
  const [sRes, setSRes] = useState<SearchResults | null>(null);
  const [cands, setCands] = useState<Candidate[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [msgIdx, setMsgIdx] = useState(0);
  const [moreErr, setMoreErr] = useState<string | null>(null);
  const [moreInfo, setMoreInfo] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState("score");

  const [make, setMake] = useState("BMW");
  const [model, setModel] = useState("320");
  const [budgetMin, setBudgetMin] = useState("");
  const [budgetMax, setBudgetMax] = useState("");
  const [yearMinS, setYearMinS] = useState("");
  const [yearMaxS, setYearMaxS] = useState("");
  const [kmMinS, setKmMinS] = useState("");
  const [kmMaxS, setKmMaxS] = useState("");
  const [fuels, setFuels] = useState<string[]>([]);
  const [limit, setLimit] = useState(10);
  const [fresh, setFresh] = useState(0);
  const [srcSel, setSrcSel] = useState<string[]>(SOURCES.map((s) => s.id));
  // Voyant du serveur (réveil automatique à l'ouverture) et avancement de la recherche par site.
  const [server, recheckServer, setServer] = useServerStatus();
  const [progress, setProgress] = useState<Record<string, SiteProgress> | null>(null);
  const [elapsed, setElapsed] = useState(0);
  useEffect(() => {
    if (!loading) return;
    setMsgIdx(0);
    const id = setInterval(() => setMsgIdx((i) => (i + 1) % LOAD_MSGS.length), 2500);
    return () => clearInterval(id);
  }, [loading]);

  const toggle = (arr: string[], set: (v: string[]) => void, id: string) =>
    set(arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id]);
  const num = (s: string) => (s ? Number(s) : null);

  async function doSearch(lim = limit, mode: "new" | "more" = "new") {
    if (mode === "new") { setLoading(true); setSRes(null); setCands([]); setErr(null); }
    else { setLoadingMore(true); }
    setMoreErr(null); setMoreInfo(null);
    const body = JSON.stringify({
      make, model,
      price_min: num(budgetMin), price_max: num(budgetMax),
      year_min: num(yearMinS), year_max: num(yearMaxS),
      km_min: num(kmMinS), km_max: num(kmMaxS),
      fuel_types: fuels.length ? fuels : null,
      days_max: fresh || null, limit: lim, sources: srcSel, market,
    });
    const t0 = Date.now();
    setProgress(null); setElapsed(0);
    try {
      // 1. Serveur réveillé (jusqu'à 2 minutes si Render dormait).
      if (!(await ensureServer(setServer))) {
        throw new Error("le serveur d'analyse ne répond pas depuis 5 minutes. Vérifie son état sur Render (Events, Logs), puis clique sur Réessayer à côté du voyant");
      }
      // 2. Lancement de la recherche : le serveur répond tout de suite avec un numéro.
      const post = (path: string) => fetch(`${API}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body });
      let start: Response | null = null;
      for (let i = 0; i < 3 && !start; i++) {
        try { start = await post("/search/start"); }
        catch { await sleep(3000); }
      }
      if (!start) throw new Error("le serveur n'a pas accepté la recherche (connexion impossible)");
      let data: SearchResults;
      if (start.status === 404) {
        // API pas encore redéployée : ancienne recherche en une seule requête.
        const r = await post("/search");
        if (!r.ok) throw new Error("Erreur API " + r.status);
        data = await r.json();
      } else {
        if (!start.ok) {
          const t = await start.json().catch(() => null);
          throw new Error(t?.detail || "Erreur API " + start.status);
        }
        const { job_id, sources } = await start.json() as { job_id: string; sources: string[] };
        setProgress(Object.fromEntries(sources.map((s) => [s, { etat: "en_cours" } as SiteProgress])));
        // 3. Avancement toutes les 3 secondes, jusqu'à 7 minutes.
        let fails = 0;
        let done: SearchResults | null = null;
        while (!done) {
          await sleep(3000);
          setElapsed(Math.round((Date.now() - t0) / 1000));
          if (Date.now() - t0 > 7 * 60 * 1000) throw new Error("la recherche dure depuis plus de 7 minutes, elle a été abandonnée");
          let st: Response;
          try { st = await fetch(`${API}/search/status/${job_id}`, { cache: "no-store" }); }
          catch {
            if (++fails >= 8) throw new Error("connexion au serveur perdue pendant la recherche");
            continue;
          }
          fails = 0;
          if (st.status === 404) {
            throw new Error("le serveur a redémarré pendant la recherche (mise en veille ou manque de mémoire sur Render) : relance la recherche");
          }
          if (!st.ok) throw new Error("Erreur API " + st.status);
          const js = await st.json() as JobStatus;
          setProgress(js.progress);
          if (js.state === "done" && js.result) done = js.result;
        }
        data = done;
      }
      markServerOk();
      if (mode === "new") {
        setErr(null);
        setSRes(data);
        setCands(data.candidates);
      } else {
        // On garde toutes les annonces deja affichees et on ajoute seulement les nouvelles, a la suite.
        setSRes((prev) => (prev ? { ...data, candidates: prev.candidates } : data));
        setCands((prev) => {
          const merged = mergeByKey(prev, data.candidates);
          const added = merged.length - prev.length;
          setMoreInfo(added > 0
            ? `+${added} nouvelle${added > 1 ? "s" : ""} annonce${added > 1 ? "s" : ""} ajoutee${added > 1 ? "s" : ""} en bas de la liste.`
            : "Aucune nouvelle annonce : les sites n'ont pas renvoye plus de resultats pour ces criteres.");
          return merged;
        });
      }
    } catch (e) {
      const detail = e instanceof Error ? e.message : String(e);
      const sec = Math.round((Date.now() - t0) / 1000);
      if (mode === "new") {
        setErr(`La recherche n'a pas abouti au bout de ${sec} s : ${detail}.`);
      } else {
        setMoreErr(`Les annonces supplementaires n'ont pas pu etre chargees (${detail}). Les annonces deja trouvees restent affichees.`);
      }
    } finally {
      if (mode === "new") setLoading(false); else setLoadingMore(false);
    }
  }

  const shown = sortCands(cands, sortKey);
  const srcCounts = cands.reduce((m, c) => { m[c.source] = (m[c.source] || 0) + 1; return m; }, {} as Record<string, number>);

  return (
    <main style={{ maxWidth: 880, margin: "0 auto", padding: "20px 16px" }}>
      <style>{`@keyframes dmg-slide{0%{left:-45%}100%{left:100%}}`}</style>

      <div style={{
        background: "linear-gradient(180deg,#141008,#2a2112)", border: `4px solid ${INK}`,
        borderRadius: 6, padding: "20px 18px", marginBottom: 20, boxShadow: "7px 7px 0 rgba(0,0,0,0.45)",
      }}>
        <h1 style={{
          fontFamily: '"Anton", sans-serif', fontSize: "clamp(30px,8vw,62px)", color: GOLD,
          textTransform: "uppercase", letterSpacing: 1, lineHeight: 0.92, margin: 0,
          transform: "skewX(-6deg)", textShadow: "4px 4px 0 #000, 2px 2px 0 #000, -1px -1px 0 #5a4300",
        }}>Djohn Mara Gamos</h1>
        <div style={{ fontFamily: '"Anton", sans-serif', color: "#d9c18a", letterSpacing: 1.5, fontSize: "clamp(11px,3vw,14px)", marginTop: 6, textTransform: "uppercase" }}>
          {PAYS[market].slogan}
        </div>
        <Onglets market={market} />
        <ServerStatus state={server} onRetry={recheckServer} variant="admin" />
        <div style={{ height: 10, marginTop: 16, border: `2px solid ${INK}`, background: "repeating-linear-gradient(90deg,#efa808 0 18px,#141008 18px 36px)" }} />
      </div>

      <div style={panel}>
        <div style={{ ...sectionTitle, margin: "0 0 12px" }}>Recherche par criteres</div>
        <div style={{ ...grid(150), marginBottom: 10 }}>
          <select value={make} onChange={(e) => { setMake(e.target.value); setModel(VEHICLES[e.target.value][0]); }} style={input}>
            {Object.keys(VEHICLES).map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
          <select value={model} onChange={(e) => setModel(e.target.value)} style={input}>
            {(VEHICLES[make] || []).map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </div>
        <div style={{ ...grid(140), marginBottom: 10 }}>
          <input value={budgetMin} onChange={(e) => setBudgetMin(e.target.value)} placeholder="Budget min EUR" style={input} />
          <input value={budgetMax} onChange={(e) => setBudgetMax(e.target.value)} placeholder="Budget max EUR" style={input} />
          <input value={yearMinS} onChange={(e) => setYearMinS(e.target.value)} placeholder="Annee min" style={input} />
          <input value={yearMaxS} onChange={(e) => setYearMaxS(e.target.value)} placeholder="Annee max" style={input} />
          <input value={kmMinS} onChange={(e) => setKmMinS(e.target.value)} placeholder="Km min" style={input} />
          <input value={kmMaxS} onChange={(e) => setKmMaxS(e.target.value)} placeholder="Km max" style={input} />
        </div>
        <div style={{ marginBottom: 10 }}>
          <div style={{ ...label, marginBottom: 6 }}>Carburants (aucun coche = tous)</div>
          <div style={{ display: "flex", gap: 14, flexWrap: "wrap" }}>
            {FUELS.map((f) => (
              <label key={f.id} style={{ ...label, display: "flex", gap: 6, alignItems: "center", cursor: "pointer" }}>
                <input type="checkbox" checked={fuels.includes(f.id)} onChange={() => toggle(fuels, setFuels, f.id)} />{f.nom}
              </label>
            ))}
          </div>
        </div>
        <div style={{ display: "flex", gap: 16, alignItems: "center", marginBottom: 10, flexWrap: "wrap" }}>
          <span style={label}>Nombre</span>
          <select value={limit} onChange={(e) => setLimit(Number(e.target.value))} style={{ ...input, width: 90 }}>
            {[5, 10, 15, 20, 30, 50].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
          <span style={label}>Fraicheur</span>
          <select value={fresh} onChange={(e) => setFresh(Number(e.target.value))} style={{ ...input, width: 170 }}>
            <option value={0}>30 derniers jours</option><option value={1}>Dans les 24h</option>
            <option value={3}>3 derniers jours</option><option value={7}>7 derniers jours</option>
            <option value={14}>14 derniers jours</option>
          </select>
        </div>
        <div style={{ display: "flex", gap: 14, alignItems: "center", flexWrap: "wrap" }}>
          {SOURCES.map((s) => (
            <label key={s.id} style={{ ...label, display: "flex", gap: 6, alignItems: "center", cursor: "pointer" }}>
              <input type="checkbox" checked={srcSel.includes(s.id)} onChange={() => toggle(srcSel, setSrcSel, s.id)} />{s.nom}
            </label>
          ))}
          <button onClick={() => doSearch(limit, "new")} disabled={loading || srcSel.length === 0}
            style={{ ...btn(GOLD, loading || srcSel.length === 0), marginLeft: "auto" }}>
            {loading ? "Recherche..." : "Chercher"}
          </button>
        </div>
      </div>

      <Methode market={market} />

      <PlaqueTool />

      {/* Loader pendant la recherche */}
      {loading && (
        <div style={{ ...panel, textAlign: "center" }}>
          <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 16, color: INK, marginBottom: 10 }}>
            {server === "reveil" ? "Reveil du serveur (1 a 3 minutes apres une pause)..." : progress ? `Recherche en cours, ${elapsed} s` : LOAD_MSGS[msgIdx]}
          </div>
          <div style={{ position: "relative", height: 10, background: "#d8cba0", border: `2px solid ${INK}`, borderRadius: 3, overflow: "hidden" }}>
            <div style={{ position: "absolute", top: 0, bottom: 0, width: "45%", background: GOLD, animation: "dmg-slide 1.2s linear infinite" }} />
          </div>
          {progress && (
            <div style={{ display: "flex", gap: 14, justifyContent: "center", flexWrap: "wrap", marginTop: 10, fontSize: 13, color: INK }}>
              {Object.entries(progress).map(([site, p]) => (
                <span key={site}>
                  <b>{srcNom(site)}</b> :{" "}
                  {p.etat === "termine" ? <span style={{ color: "#3e7d34" }}>termine ({p.annonces} annonce{(p.annonces || 0) > 1 ? "s" : ""})</span>
                    : p.etat === "erreur" ? <span style={{ color: RED }} title={p.erreur}>indisponible</span>
                    : <span style={{ color: "#8a6a10" }}>en cours...</span>}
                </span>
              ))}
            </div>
          )}
          <div style={{ ...hint, marginTop: 8 }}>
            Tu peux rester sur la page : chaque site a 3 minutes au plus. Un site trop lent est mis de cote et les autres donnent leurs annonces.
          </div>
        </div>
      )}

      {err && <p style={{ color: RED, fontWeight: 700, marginTop: 8 }}>{err}</p>}

      {sRes && !loading && (
        <div>
          <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap", margin: "24px 0 6px" }}>
            <span style={sectionTitle as React.CSSProperties}>Top {cands.length}</span>
            {cands.length > 0 && (
              <>
                <span style={label}>Trier par</span>
                <select value={sortKey} onChange={(e) => setSortKey(e.target.value)} style={{ ...input, width: 190 }}>
                  <option value="score">Meilleur plan</option>
                  <option value="prix_asc">Prix croissant</option>
                  <option value="prix_desc">Prix decroissant</option>
                  <option value="km_asc">Kilometrage</option>
                  <option value="annee_desc">Plus recentes (annee)</option>
                  <option value="annonce_recente">Annonce la plus recente</option>
                  <option value="ecart_asc">Sous le marche</option>
                </select>
              </>
            )}
          </div>
          {cands.length > 0 && (
            <div style={{ ...hint, marginBottom: 8 }}>
              Annonces affichees par source : {SOURCES.map((s) => `${s.nom} ${srcCounts[s.id] || 0}`).join(" · ")}
            </div>
          )}
          {sRes.funnel && Object.keys(sRes.funnel).length > 0 && (
            <details style={{ ...panel, padding: 12 }}>
              <summary style={{ cursor: "pointer", ...label }}>Entonnoir par site (derniere recherche)</summary>
              <div style={{ overflowX: "auto", marginTop: 8 }}>
                <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 560, fontSize: 12 }}>
                  <thead>
                    <tr>{["Site", "Recues", "Plus de 30 j", "Illisibles", "Hors criteres", "Doublons", "Retenues", "Sans date", "Dans le top"].map((h) => (
                      <th key={h} style={{ textAlign: "left", padding: "4px 6px", borderBottom: `2px solid ${INK}` }}>{h}</th>
                    ))}</tr>
                  </thead>
                  <tbody>
                    {Object.entries(sRes.funnel).map(([s, f]) => (
                      <tr key={s}>
                        {[srcNom(s), f.recues, f.trop_anciennes, f.illisibles, f.hors_criteres, f.doublons ?? 0, f.retenues, f.sans_date, f.dans_le_top ?? 0].map((v, i) => (
                          <td key={i} style={{ padding: "4px 6px", borderBottom: "1px solid #c9bd97", fontWeight: i === 0 || i === 8 ? 700 : 400 }}>{v}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div style={{ ...hint, marginTop: 6 }}>
                Si un site recoit beaucoup d'annonces mais en retient peu, c'est le tri qui les ecarte (dates, champs manquants, criteres).
                S'il en retient beaucoup mais n'en place aucune dans le top, ce sont simplement de moins bonnes affaires.
              </div>
            </details>
          )}
          {Object.keys(sRes.errors).length > 0 && (
            <div style={{ ...panel, borderColor: RED }}>
              <div style={label}>Sites indisponibles</div>
              {Object.entries(sRes.errors).map(([s, m]) => (
                <div key={s} style={{ fontSize: 12.5, marginTop: 4 }}>{srcNom(s)} : {m}</div>
              ))}
            </div>
          )}
          {cands.length === 0 ? (
            <div style={{ ...panel, textAlign: "center" }}>
              <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 16, color: INK, marginBottom: 6 }}>Aucune annonce trouvee</div>
              <div style={hint}>
                Rien ne correspond a ces criteres{Object.keys(sRes.errors).length > 0 ? " (et certains sites n'ont pas repondu, voir ci-dessus)" : ""}.
                Elargis le budget / l'annee / le kilometrage, verifie l'orthographe du modele, ou mets la fraicheur sur "30 derniers jours", puis relance.
              </div>
            </div>
          ) : (
            <>
              {shown.map((c, i) => <CandCard key={keyOf(c)} c={c} rank={i + 1} fallback={`${make} ${model}`} market={market} />)}
              {loadingMore && (
                <div style={{ ...panel, textAlign: "center" }}>
                  <div style={{ fontFamily: '"Anton", sans-serif', fontSize: 14, color: INK, marginBottom: 8 }}>Recherche de 10 annonces de plus...</div>
                  <div style={{ position: "relative", height: 8, background: "#d8cba0", border: `2px solid ${INK}`, borderRadius: 3, overflow: "hidden" }}>
                    <div style={{ position: "absolute", top: 0, bottom: 0, width: "45%", background: GOLD, animation: "dmg-slide 1.2s linear infinite" }} />
                  </div>
                  <div style={{ ...hint, marginTop: 6 }}>Les annonces deja trouvees restent affichees.</div>
                </div>
              )}
              {moreInfo && !loadingMore && <div style={{ ...hint, margin: "0 0 8px", fontWeight: 600 }}>{moreInfo}</div>}
              {moreErr && !loadingMore && <p style={{ color: RED, fontWeight: 700, margin: "0 0 8px" }}>{moreErr}</p>}
              <button onClick={() => { const nl = limit + 10; setLimit(nl); doSearch(nl, "more"); }} disabled={loadingMore}
                style={{ ...btn(GOLD, loadingMore), width: "100%", marginTop: 4 }}>
                {loadingMore ? "Chargement..." : "Voir 10 annonces de plus"}
              </button>
            </>
          )}
        </div>
      )}

      <footer style={{ marginTop: 30, paddingTop: 14, borderTop: `2px solid ${INK}`, color: "#6b6246", fontSize: 11, lineHeight: 1.5 }}>
        DJOHN MARA GAMOS est un outil d'aide a la recherche. Scores, prix du marche, cout pose et risques sont
        indicatifs et automatises : ils ne constituent pas un conseil en investissement et ne remplacent pas vos
        propres verifications (essai, inspection mecanique, controle technique, historique / VIN, authenticite du
        vendeur). L'editeur n'est pas responsable des decisions d'achat ou de revente prises a partir de l'outil.
      </footer>

    </main>
  );
}
