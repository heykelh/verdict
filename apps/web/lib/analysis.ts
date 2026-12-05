// Étapes de l'analyse d'un lien partagées par la page d'accueil et le banc d'essai
// (scripts/bench.ts) : le banc rejoue EXACTEMENT ce que fait le site.
import type { Candidate, MarketValue } from "./types";
import { marketOf } from "./markets";

/** Corps envoyé à /market-value pour une annonce lue. */
export function marketValueBody(cand: Candidate) {
  // Kleinanzeigen range ses modèles par série (« 3er Reihe ») : le titre est plus précis.
  // Le marché des comparables suit celui de l'annonce (France ou Allemagne).
  const fromKlein = cand.source === "kleinanzeigen";
  return {
    marque: cand.marque || null, modele: fromKlein ? null : cand.modele || null, titre: cand.titre,
    annee: cand.annee, km: cand.km, carburant: cand.carburant, puissance_kw: cand.puissance_kw,
    prix_eur: cand.prix_eur, url: cand.url, marche: marketOf(cand.source),
    // Modèle tel que rangé par le site, en secours si le titre ne permet pas de le reconnaître.
    modele_site: cand.modele || null,
  };
}

/** Annonce complétée par l'estimation du marché (annonces comparables). */
export function mergeMarket(c: Candidate, d: MarketValue | null | undefined): Candidate {
  if (!d || !d.estimate) return c;
  const ecart = d.ecart_pct ?? null;
  const risks = [...(c.risks || [])];
  if (ecart !== null && ecart <= -40 && !risks.some((r) => /anormalement bas/i.test(r))) {
    risks.push("Prix anormalement bas : risque d'arnaque ou de vice caché");
  }
  return {
    ...c, risks, ecart_marche_pct: ecart, prix_marche_estime_eur: d.estimate,
    prix_marche_bas_eur: d.low ?? null, prix_marche_haut_eur: d.high ?? null,
    prix_marche_n: d.n, prix_marche_confiance: d.confidence ?? null,
  };
}
