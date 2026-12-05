import type { Candidate } from "./types";
import { isFr } from "./markets";

export interface MileageFlag {
  level: "warn" | "info";
  text: string;
}

// Compteur suspect / usure, sans source externe.
// Un km/an tres bas pour l'age est le signal classique d'un compteur modifie.
export function mileageFlag(c: Candidate): MileageFlag | null {
  if (!c.km || !c.annee) return null;
  const age = Math.max(new Date().getFullYear() - c.annee, 1);
  const perYear = Math.round(c.km / age);
  const fmt = perYear.toLocaleString("fr-FR");

  // Seuil selon l'âge : une voiture de plus de 15 ans roule souvent peu (seconde voiture,
  // collection), 4 000 km par an n'y est pas suspect.
  const seuil = age >= 15 ? 3500 : 7000;
  if (age >= 4 && perYear < seuil) {
    const preuves = isFr(c.source)
      ? "demandez les procès-verbaux de contrôle technique, qui notent le kilométrage à chaque passage, et l'historique Histovec"
      : "demandez les rapports de contrôle technique allemands (HU/TÜV), qui notent le kilométrage à chaque passage, et le carnet d'entretien";
    return {
      level: "warn",
      text: `Kilométrage très bas pour l'âge (environ ${fmt} km par an sur ${age} ans). Faites vérifier le compteur : ${preuves}.`,
    };
  }
  if (perYear > 30000) {
    return {
      level: "info",
      text: `Kilométrage élevé (environ ${fmt} km par an). Usure importante probable : vérifiez l'entretien, la distribution et l'embrayage.`,
    };
  }
  return null;
}
