"use client";
// Aperçu animé d'un bilan dans le haut de l'accueil : le visiteur voit tout de suite ce qu'il obtient.
// L'animation (feux, voiture sur la route, notes) se rejoue toutes les 9 secondes.
import { useEffect, useState } from "react";
import type { Candidate } from "@/lib/types";
import { bilan } from "@/lib/scoring";
import { coutsFrance } from "@/lib/couts";
import { FeuTricolore, Route, MiniFeux, Compteur, VIZ_CSS, feu } from "@/components/ScoreViz";

const CSS = `
.hp{--line:#24344A;--track:#1D2B3D;--panel:#142030;--chalk:#E6EDF5;--fog:#8A98AD;--good:#3CCFA0;--mid:#F2B63D;--low:#EF6B5B;
  color:var(--chalk);font-family:'Inter',system-ui,sans-serif;padding:34px 36px;display:flex;flex-direction:column;justify-content:center;height:100%}
.hp-tag{font-family:'Cascadia Mono',ui-monospace,monospace;font-size:12px;color:var(--fog);text-transform:uppercase;letter-spacing:.08em}
.hp-car{font-weight:600;font-size:17px;margin:6px 0 18px}
.hp-car span{display:block;color:var(--fog);font-weight:400;font-size:14px;margin-top:2px}
.hp-top{display:flex;gap:22px;align-items:center}
.hp-score{font-family:'Cascadia Mono',ui-monospace,monospace;font-size:54px;letter-spacing:-.06em;line-height:1}
.hp-score small{font-size:20px;color:var(--fog)}
.hp-verdict{font-family:'Cascadia Mono',ui-monospace,monospace;font-size:19px;letter-spacing:-.04em;margin:6px 0 0;max-width:24ch}
.hp-notes{list-style:none;margin:20px 0 0;padding:0;display:grid;gap:9px}
.hp-notes li{display:flex;align-items:center;gap:10px;font-size:15px;padding:9px 12px;border-radius:10px;background:var(--panel);border:1px solid var(--line);
  animation:hp-in .45s ease-out var(--d) backwards}
.hp-notes b{margin-left:auto;font-family:'Cascadia Mono',ui-monospace,monospace;font-weight:400;font-size:17px}
.hp-notes b small{color:var(--fog);font-size:12px}
.hp-cout{margin-top:16px;font-size:14px;color:var(--fog)}
.hp-cout strong{color:var(--chalk);font-weight:600}
@keyframes hp-in{from{opacity:0;transform:translateX(12px)}to{opacity:1;transform:none}}
@media (max-width:860px){.hp{padding:26px 20px}.hp-score{font-size:44px}}
@media (prefers-reduced-motion:reduce){.hp-notes li{animation:none}}
`;

const eur = (n: number) => Math.round(n).toLocaleString("fr-FR") + " €";

export default function HeroPreview({ sample }: { sample: Candidate }) {
  const b = bilan(sample);
  const couts = coutsFrance(sample, null);
  const [tour, setTour] = useState(0);
  const [run, setRun] = useState(false);
  useEffect(() => {
    const t = window.setTimeout(() => setRun(true), 250);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return () => window.clearTimeout(t);
    const id = window.setInterval(() => { setRun(false); setTour((n) => n + 1); window.setTimeout(() => setRun(true), 120); }, 9000);
    return () => { window.clearTimeout(t); window.clearInterval(id); };
  }, []);
  const notes = b.notes.filter((n) => n.value !== null).slice(0, 4);
  return (
    <div className="hp" key={tour}>
      <style>{CSS + VIZ_CSS}</style>
      <span className="hp-tag">Exemple de bilan</span>
      <div className="hp-car">{sample.titre}<span>{sample.annee}, {sample.km.toLocaleString("fr-FR")} km, {eur(sample.prix_eur)}</span></div>
      <div className="hp-top">
        <FeuTricolore value={b.globale} run={run} />
        <div>
          <div className="hp-score">{b.globale === null ? "?" : <Compteur value={b.globale} run={run} ms={1500} />}<small>/20</small></div>
          <p className="hp-verdict">{b.verdict}</p>
        </div>
      </div>
      <Route value={b.globale} run={run} />
      <ul className="hp-notes">
        {notes.map((n, i) => (
          <li key={n.key} style={{ ["--d" as string]: `${600 + i * 140}ms` } as React.CSSProperties}>
            <MiniFeux value={n.value} />{n.label}
            <b>{n.value}<small>/20</small></b>
            <span className="sr-only" style={{ position: "absolute", left: -9999 }}>{feu(n.value)}</span>
          </li>
        ))}
      </ul>
      <p className="hp-cout">Coût une fois immatriculée en France : <strong>{eur(couts.total.bas)} à {eur(couts.total.haut)}</strong></p>
    </div>
  );
}
