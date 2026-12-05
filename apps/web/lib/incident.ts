// Signale un échec vu par le navigateur (serveur injoignable, plantage du bilan…) au journal des
// incidents. Passe par la route serveur /api/incident (même origine : ni CORS ni jeton dans le
// navigateur), qui transmet à l'API avec le jeton admin. Ne bloque et ne casse jamais la page.
export type IncidentKind = "reseau" | "affichage" | "prix" | "lecture" | "autre";

export function reportIncident(inc: { kind: IncidentKind; url?: string | null; source?: string | null; status?: number | null; detail?: string }) {
  try {
    void fetch("/api/incident", {
      method: "POST", headers: { "Content-Type": "application/json" }, keepalive: true,
      body: JSON.stringify({ ...inc, detail: (inc.detail || "").slice(0, 600) }),
    }).catch(() => {});
  } catch {
    /* rien : le journal ne doit jamais gêner le client */
  }
}
