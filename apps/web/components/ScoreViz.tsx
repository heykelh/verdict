"use client";
// Visuel des notes AutoVerdicts, aux couleurs du logo : feu tricolore pour le verdict, route sur
// laquelle une voiture roule jusqu'à la note, et cartes de critères avec leurs trois feux.
// L'état sans animation est l'état final : le rapport PDF et l'impression l'affichent tel quel.
import { useEffect, useRef, useState } from "react";

export type Feu = "vert" | "orange" | "rouge" | null;
export const feu = (v: number | null): Feu => (v === null ? null : v >= 15 ? "vert" : v >= 10 ? "orange" : "rouge");

// Démarre l'animation quand le bloc devient visible (une seule fois).
export function useInView<T extends HTMLElement>(): [React.RefObject<T | null>, boolean] {
  const ref = useRef<T>(null);
  const [vu, setVu] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || vu) return;
    if (typeof IntersectionObserver === "undefined") { setVu(true); return; }
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setVu(true); io.disconnect(); } }, { threshold: 0.25 });
    io.observe(el);
    return () => io.disconnect();
  }, [vu]);
  return [ref, vu];
}

const reduit = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// Nombre qui monte jusqu'à la note.
export function Compteur({ value, run, ms = 1100, delay = 0 }: { value: number; run: boolean; ms?: number; delay?: number }) {
  // Hors animation, la note finale est affichée (rapport PDF, bloc pas encore vu à l'écran).
  const [n, setN] = useState(value);
  useEffect(() => {
    if (!run || reduit()) { setN(value); return; }
    let raf = 0;
    const t0 = performance.now() + delay;
    const step = (t: number) => {
      const p = Math.min(1, Math.max(0, (t - t0) / ms));
      setN(Math.round(value * (1 - Math.pow(1 - p, 3))));
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, [run, value, ms, delay]);
  return <>{n}</>;
}

// Feu tricolore vertical : les trois feux s'allument tour à tour, puis seul celui du verdict reste.
export function FeuTricolore({ value, run }: { value: number | null; run: boolean }) {
  const f = feu(value);
  return (
    <div className={`sv-feu${run ? " run" : ""}`} role="img"
      aria-label={f ? `Feu ${f}` : "Feu éteint : note non calculable"}>
      {(["rouge", "orange", "vert"] as const).map((c, i) => (
        <i key={c} className={`sv-lampe ${c}${f === c ? " on" : ""}`} style={{ ["--i" as string]: i } as React.CSSProperties} />
      ))}
    </div>
  );
}

// Route graduée de 0 à 20 : une voiture roule jusqu'à la note.
export function Route({ value, run }: { value: number | null; run: boolean }) {
  const pos = value === null ? 0 : (value / 20) * 100;
  const f = feu(value);
  return (
    <div className="sv-route" aria-hidden="true">
      <div className="sv-asphalte">
        <div className={`sv-trace ${f || ""}${run ? " run" : ""}`} style={{ width: `${pos}%` }} />
        <div className="sv-ligne" />
        <div className={`sv-voiture${run ? " run" : ""}`} style={{ left: `${pos}%` }}>
          <svg viewBox="0 0 28 13" width="30" height="14">
            <path d="M0 9.5 L1.4 6.6 C2 5.3 2.9 4.9 4.1 4.6 L7.6 3.9 L10.4 1.2 C11 .6 11.7 .4 12.6 .4 L18.2 .4 C19.1 .4 19.8 .8 20.4 1.4 L22.8 3.9 L25.6 4.5 C26.8 4.8 27.4 5.5 27.4 6.7 L27.4 9.5 Z" fill="currentColor" />
            <circle cx="6.6" cy="9.8" r="2.3" fill="#0E1520" stroke="currentColor" strokeWidth="1.2" />
            <circle cx="21.2" cy="9.8" r="2.3" fill="#0E1520" stroke="currentColor" strokeWidth="1.2" />
          </svg>
        </div>
      </div>
      <div className="sv-bornes">{[0, 5, 10, 15, 20].map((b) => <span key={b} style={{ left: `${b * 5}%` }}>{b}</span>)}</div>
    </div>
  );
}

// Trois petits feux horizontaux (les « … » du logo) : celui de la note est allumé.
export function MiniFeux({ value }: { value: number | null }) {
  const f = feu(value);
  return (
    <span className="sv-mini" aria-hidden="true">
      {(["rouge", "orange", "vert"] as const).map((c) => <i key={c} className={`${c}${f === c ? " on" : ""}`} />)}
    </span>
  );
}

// Barre en 20 crans qui se remplissent un à un.
export function Crans({ value, run, delay = 0 }: { value: number | null; run: boolean; delay?: number }) {
  const f = feu(value);
  return (
    <div className={`sv-crans ${f || "na"}${run ? " run" : ""}`} aria-hidden="true">
      {Array.from({ length: 20 }, (_, i) => (
        <i key={i} className={value !== null && i < value ? "on" : ""} style={{ ["--d" as string]: `${delay + i * 35}ms` } as React.CSSProperties} />
      ))}
    </div>
  );
}

export const VIZ_CSS = `
.sv-feu{width:58px;padding:10px 0;border-radius:18px;background:#070C14;border:1px solid var(--line);
  display:flex;flex-direction:column;align-items:center;gap:9px;box-shadow:inset 0 2px 8px rgba(0,0,0,.6);flex:none}
.sv-lampe{width:34px;height:34px;border-radius:50%;display:block;opacity:.16;transition:opacity .3s}
.sv-lampe.rouge{background:radial-gradient(circle at 38% 34%,#FF9B8E,#E5483B 60%,#9E2A20)}
.sv-lampe.orange{background:radial-gradient(circle at 38% 34%,#FFD58A,#F2A32E 60%,#A86B00)}
.sv-lampe.vert{background:radial-gradient(circle at 38% 34%,#8EF0C4,#2FB67C 60%,#16704A)}
.sv-lampe.on{opacity:1}
.sv-lampe.rouge.on{box-shadow:0 0 22px rgba(229,72,59,.75)}
.sv-lampe.orange.on{box-shadow:0 0 22px rgba(242,163,46,.75)}
.sv-lampe.vert.on{box-shadow:0 0 22px rgba(47,182,124,.75)}
.sv-feu.run .sv-lampe{animation:sv-cycle .42s ease-in-out calc(var(--i) * .42s) 2 alternate}
.sv-feu.run .sv-lampe.on{animation:sv-final .5s ease-out 1.75s backwards,sv-cycle .42s ease-in-out calc(var(--i) * .42s) 2 alternate}
@keyframes sv-cycle{from{opacity:.16}to{opacity:1}}
@keyframes sv-final{from{opacity:.16;transform:scale(.85)}to{opacity:1;transform:scale(1)}}

.sv-route{margin-top:18px;max-width:520px}
.sv-asphalte{position:relative;height:30px;border-radius:8px;background:#1A2433;overflow:visible;
  box-shadow:inset 0 0 0 1px var(--line)}
.sv-trace{position:absolute;left:0;top:0;bottom:0;border-radius:8px 0 0 8px;opacity:.28}
.sv-trace.run{animation:sv-trace 1.6s cubic-bezier(.3,.7,.2,1) .2s backwards}
@keyframes sv-trace{from{width:0}}
.sv-voiture.run{animation:sv-roule 1.6s cubic-bezier(.3,.7,.2,1) .2s backwards}
@keyframes sv-roule{from{left:0}}
.sv-trace.vert{background:var(--good)} .sv-trace.orange{background:var(--mid)} .sv-trace.rouge{background:var(--low)}
.sv-ligne{position:absolute;left:10px;right:10px;top:50%;height:2px;margin-top:-1px;
  background:repeating-linear-gradient(90deg,rgba(255,255,255,.55) 0 12px,transparent 12px 22px)}
.sv-voiture{position:absolute;top:50%;transform:translate(-50%,-62%);color:var(--chalk);
  filter:drop-shadow(0 2px 3px rgba(0,0,0,.5))}
.sv-bornes{position:relative;height:18px;margin-top:6px;font-family:'Cascadia Mono',ui-monospace,monospace;font-size:11px;color:var(--fog)}
.sv-bornes span{position:absolute;transform:translateX(-50%)}
.sv-bornes span:first-child{transform:none} .sv-bornes span:last-child{transform:translateX(-100%)}

.sv-mini{display:inline-flex;gap:4px;vertical-align:middle}
.sv-mini i{width:8px;height:8px;border-radius:50%;display:block;opacity:.18}
.sv-mini .rouge{background:#E5483B} .sv-mini .orange{background:#F2A32E} .sv-mini .vert{background:#2FB67C}
.sv-mini i.on{opacity:1;box-shadow:0 0 8px currentColor}
.sv-mini .rouge.on{color:#E5483B} .sv-mini .orange.on{color:#F2A32E} .sv-mini .vert.on{color:#2FB67C}

.sv-crans{display:grid;grid-template-columns:repeat(20,1fr);gap:3px;margin:12px 0 10px}
.sv-crans i{height:9px;border-radius:2px;background:var(--track);display:block}
.sv-crans.vert i.on{background:var(--good)} .sv-crans.orange i.on{background:var(--mid)} .sv-crans.rouge i.on{background:var(--low)}
.sv-crans.run i.on{animation:sv-cran .3s ease-out var(--d) backwards}
@keyframes sv-cran{from{background:var(--track);transform:scaleY(.4)}to{transform:scaleY(1)}}

.sv-cartes{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.sv-carte{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:18px 20px 16px;position:relative;overflow:hidden}
.sv-carte::before{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;background:var(--line)}
.sv-carte.vert::before{background:var(--good)} .sv-carte.orange::before{background:var(--mid)} .sv-carte.rouge::before{background:var(--low)}
.sv-carte-h{display:flex;align-items:center;justify-content:space-between;gap:12px}
.sv-carte-h h4{margin:0;font-size:16px;font-weight:600;display:flex;align-items:center;gap:10px}
.sv-note{font-family:'Cascadia Mono',ui-monospace,monospace;font-size:30px;letter-spacing:-.05em;line-height:1;font-variant-numeric:tabular-nums}
.sv-note small{font-size:14px;color:var(--fog);margin-left:2px}
.sv-note.na{font-family:'Inter',sans-serif;font-size:14px;color:var(--fog);letter-spacing:0}
.sv-mot{font-size:13px;font-weight:600;text-transform:uppercase;letter-spacing:.06em}
.sv-mot.vert{color:var(--good)} .sv-mot.orange{color:var(--mid)} .sv-mot.rouge{color:var(--low)} .sv-mot.na{color:var(--fog)}
.sv-why{color:var(--fog);font-size:14px;line-height:1.5;margin:6px 0 0}
.sv-carte.run{animation:sv-in .5s ease-out var(--d) backwards}
@keyframes sv-in{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
@media (max-width:860px){.sv-cartes{grid-template-columns:1fr}.sv-feu{width:48px}.sv-lampe{width:28px;height:28px}}
@media (prefers-reduced-motion:reduce){.sv-feu.run .sv-lampe,.sv-crans.run i.on,.sv-carte.run{animation:none!important}
  .sv-trace.run,.sv-voiture.run{animation:none!important}}
`;
