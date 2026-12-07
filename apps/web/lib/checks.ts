import type { Candidate } from "./types";
import { isFr } from "./markets";

export interface MileageFlag {
  level: "low" | "high";
  text: string;
}

// Lecture du kilométrage, sans présumer de fraude : le kilométrage dépend surtout de l'usage et
// du lieu de vie. Trajets domicile-travail en ville dense : 10 000 km par an et moins ; en région
// peu peuplée : 25 000 km par an et plus, à âge et trajets théoriques identiques. Un écart à la
// moyenne n'est donc ni un défaut ni un compteur trafiqué ; seuls les relevés le prouvent.
export function mileageFlag(c: Candidate): MileageFlag | null {
  if (!c.km || !c.annee) return null;
  const age = Math.max(new Date().getFullYear() - c.annee, 1);
  const perYear = Math.round(c.km / age);
  const fmt = perYear.toLocaleString("fr-FR");
  const preuves = isFr(c.source)
    ? "les procès-verbaux de contrôle technique et l'historique Histovec"
    : "les rapports de contrôle technique allemands (HU/TÜV) et le carnet d'entretien";

  if (age >= 4 && perYear < 5000) {
    return {
      level: "low",
      text: `Kilométrage plutôt faible (environ ${fmt} km par an sur ${age} ans). Ce n'est pas un signe de fraude en soi : usage en ville, trajets courts ou seconde voiture roulent peu. Pour le confirmer, ${preuves} notent le kilométrage à chaque passage.`,
    };
  }
  if (perYear > 30000) {
    return {
      level: "high",
      text: `Kilométrage élevé (environ ${fmt} km par an), courant en usage routier ou en région peu dense. L'usure dépend surtout de l'entretien : vérifiez les factures, la distribution et l'embrayage.`,
    };
  }
  return null;
}
