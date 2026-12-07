import { useId } from "react";
// Logo AutoVerdicts : un « A » et un « V » dessinés chacun avec une voiture, suivis de points
// de suspension en feu tricolore (rouge, orange, vert).
// `tone` : "dark" pour un fond clair (encre sombre), "light" pour un fond sombre.
const CAR = "M0 9.5 L1.4 6.6 C2 5.3 2.9 4.9 4.1 4.6 L7.6 3.9 L10.4 1.2 C11 .6 11.7 .4 12.6 .4 L18.2 .4 C19.1 .4 19.8 .8 20.4 1.4 L22.8 3.9 L25.6 4.5 C26.8 4.8 27.4 5.5 27.4 6.7 L27.4 9.5 Z";
const WINDOWS = "M11.2 3.6 L12.9 1.9 L16.4 1.9 L16.4 3.6 Z M17.6 3.6 L17.6 1.9 L19.4 1.9 L21 3.6 Z";

// Voiture dans le masque : un liseré transparent la détache de la lettre, vitres et jantes évidées.
function CarMask({ x, y, s, gap }: { x: number; y: number; s: number; gap: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <path d={CAR} fill="black" stroke="black" strokeWidth={gap} strokeLinejoin="round" />
      <circle cx="6.6" cy="9.6" r={2.4 + gap / 2} fill="black" />
      <circle cx="21.2" cy="9.6" r={2.4 + gap / 2} fill="black" />
      <path d={CAR} fill="white" />
      <path d={WINDOWS} fill="black" />
      <circle cx="6.6" cy="9.6" r="2.9" fill="black" />
      <circle cx="21.2" cy="9.6" r="2.9" fill="black" />
      <circle cx="6.6" cy="9.6" r="2.1" fill="white" />
      <circle cx="21.2" cy="9.6" r="2.1" fill="white" />
      <circle cx="6.6" cy="9.6" r=".8" fill="black" />
      <circle cx="21.2" cy="9.6" r=".8" fill="black" />
    </g>
  );
}

export function LogoMark({ height = 30, tone = "dark", title = "AutoVerdicts" }: { height?: number; tone?: "dark" | "light"; title?: string }) {
  const ink = tone === "dark" ? "#101823" : "#F2F5F9";
  const id = "avm" + useId().replace(/[^a-zA-Z0-9]/g, "");
  return (
    <svg height={height} viewBox="0 0 134 48" role="img" aria-label={title} style={{ display: "block", flex: "none", overflow: "visible" }}>
      <title>{title}</title>
      <defs>
        <mask id={id} maskUnits="userSpaceOnUse" x="-4" y="-4" width="142" height="56">
          {/* A sans barre : la barre est une voiture qui traverse la lettre */}
          <path d="M3 45 L19.5 3 L26.5 3 L43 45 L34.8 45 L23 14 L11.2 45 Z" fill="white" />
          <CarMask x={5.2} y={26.4} s={1.27} gap={2.6} />
          {/* V : la voiture est posée dans l'ouverture de la lettre */}
          <path d="M45 3 L53.4 3 L64 33 L74.6 3 L83 3 L68.2 45 L59.8 45 Z" fill="white" />
          <CarMask x={55.2} y={4.4} s={0.64} gap={3.4} />
        </mask>
      </defs>
      <rect x="-4" y="-4" width="142" height="56" fill={ink} mask={`url(#${id})`} />
      {/* … : feu tricolore */}
      <circle cx="94" cy="40" r="5" fill="#E5483B" />
      <circle cx="109" cy="40" r="5" fill="#F2A32E" />
      <circle cx="124" cy="40" r="5" fill="#2FB67C" />
    </svg>
  );
}

export default function Logo({ height = 30, tone = "dark", name = true }: { height?: number; tone?: "dark" | "light"; name?: boolean }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: Math.round(height * 0.38) }}>
      <LogoMark height={height} tone={tone} />
      {name && (
        <span style={{ fontWeight: 700, fontSize: Math.round(height * 0.6), letterSpacing: "-.03em", color: tone === "dark" ? "#101823" : "#F2F5F9", lineHeight: 1 }}>
          AutoVerdicts
        </span>
      )}
    </span>
  );
}
