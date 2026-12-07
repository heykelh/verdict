// Logo AutoVerdicts : un A en haut, un V en bas, une autoroute au milieu et trois feux tricolores.
// Les dessins sont des fichiers SVG dans public/brand/, modifiables par un graphiste sans toucher
// au code (voir public/brand/README.md). Les feux s'allument au chargement (animation dans le SVG).
const RATIO = 120 / 194; // largeur / hauteur du dessin

type Variante = "sombre" | "blanc" | "statique" | "attente";
const FICHIER: Record<Variante, string> = {
  sombre: "/brand/logo.svg",
  blanc: "/brand/logo-blanc.svg",
  statique: "/brand/logo-statique.svg",
  attente: "/brand/logo-attente.svg",
};

// tone : "dark" = encre sombre pour fond clair, "light" = encre blanche pour fond sombre.
export function LogoMark({ height = 30, tone = "dark", variante, title = "AutoVerdicts" }:
  { height?: number; tone?: "dark" | "light"; variante?: Variante; title?: string }) {
  const v: Variante = variante || (tone === "light" ? "blanc" : "sombre");
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img src={FICHIER[v]} alt={title} width={Math.round(height * RATIO)} height={height}
      style={{ display: "block", flex: "none", height, width: "auto" }} />
  );
}

export default function Logo({ height = 30, tone = "dark", name = true }: { height?: number; tone?: "dark" | "light"; name?: boolean }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: Math.round(height * 0.3) }}>
      <LogoMark height={height} tone={tone} />
      {name && (
        <span style={{ fontWeight: 700, fontSize: Math.round(height * 0.56), letterSpacing: "-.03em", color: tone === "dark" ? "#101823" : "#F2F5F9", lineHeight: 1 }}>
          AutoVerdicts
        </span>
      )}
    </span>
  );
}
