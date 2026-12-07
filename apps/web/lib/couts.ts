// Coût d'achat réel en France : carte grise (calcul officiel 2026) + frais d'import pour une
// annonce étrangère, donné en fourchette basse / haute.
//
// Sources (consultées le 07/12/2026) :
// - Tarif du cheval fiscal par région 2026 : calcul-carte-grise.fr, service-public.gouv.fr (A18021).
// - Taxes fixes Y4 = 11 € et Y5 = 2,76 € ; réduction de 50 % de la taxe régionale à partir de 10 ans.
// - Puissance fiscale : formule NEDC CO2/45 + (kW/40)^1,6 ; formule WLTP (arrêté du 27/11/2019)
//   1,34 + 1,8 × (kW/100)² + 3,87 × (kW/100), arrondies à l'entier le plus proche.
// - Malus CO2 et malus masse : CIBS art. L421-62 (grille WLTP 2026), justice.fr (barèmes masse
//   2022 à 2026, décote forfaitaire des occasions importées, nul avant le 1er janvier 2015).
import type { Candidate } from "./types";
import { isFr } from "./markets";

export interface Region { code: string; nom: string; cv: number; elec50?: boolean; dom?: boolean }

export const REGIONS: Region[] = [
  { code: "ara", nom: "Auvergne-Rhône-Alpes", cv: 43 },
  { code: "bfc", nom: "Bourgogne-Franche-Comté", cv: 60 },
  { code: "bre", nom: "Bretagne", cv: 60 },
  { code: "cvl", nom: "Centre-Val de Loire", cv: 60 },
  { code: "cor", nom: "Corse", cv: 53 },
  { code: "ges", nom: "Grand Est", cv: 60 },
  { code: "hdf", nom: "Hauts-de-France", cv: 43, elec50: true },
  { code: "idf", nom: "Île-de-France", cv: 68.95 },
  { code: "nor", nom: "Normandie", cv: 60 },
  { code: "naq", nom: "Nouvelle-Aquitaine", cv: 58 },
  { code: "occ", nom: "Occitanie", cv: 59.5 },
  { code: "pdl", nom: "Pays de la Loire", cv: 51 },
  { code: "pac", nom: "Provence-Alpes-Côte d'Azur", cv: 60 },
  { code: "gua", nom: "Guadeloupe", cv: 41, dom: true },
  { code: "mar", nom: "Martinique", cv: 53, dom: true },
  { code: "guy", nom: "Guyane", cv: 42.5, dom: true },
  { code: "reu", nom: "La Réunion", cv: 60, dom: true },
  { code: "may", nom: "Mayotte", cv: 30, dom: true },
];
const METRO = REGIONS.filter((r) => !r.dom);
const TAXES_FIXES = 11 + 2.76; // Y4 + Y5

// Grille officielle du malus CO2 WLTP 2026 (g/km -> €), 0 sous 108 g, 80 000 € au-delà de 191 g.
const GRILLE_2026: number[] = [50, 75, 100, 125, 150, 170, 190, 210, 230, 240, 260, 280, 310, 330, 360, 400,
  450, 540, 650, 740, 818, 898, 983, 1074, 1172, 1276, 1386, 1504, 1629, 1761, 1901, 2049, 2205, 2370, 2544,
  2726, 2918, 3119, 3331, 3552, 3784, 4026, 4279, 4543, 4818, 5105, 5404, 5715, 6126, 6637, 7248, 7959, 8770,
  9681, 10692, 11803, 13014, 14325, 15736, 17247, 18858, 20569, 22380, 24291, 26302, 28413, 30624, 32935,
  35346, 37857, 40468, 43179, 45990, 48901, 51912, 55023, 58134, 61245, 64356, 67467, 70578, 73689, 76800, 79911];
// Barème de l'année de 1re immatriculation : seuil de départ et plafond. Seul 2026 est repris
// gramme par gramme ; les années antérieures sont estimées en décalant la grille 2026 de leur seuil.
const MALUS_ANNEE: Record<number, { seuil: number; plafond: number }> = {
  2015: { seuil: 131, plafond: 8000 }, 2016: { seuil: 131, plafond: 10000 }, 2017: { seuil: 127, plafond: 10500 },
  2018: { seuil: 120, plafond: 10500 }, 2019: { seuil: 117, plafond: 10500 }, 2020: { seuil: 138, plafond: 20000 },
  2021: { seuil: 133, plafond: 30000 }, 2022: { seuil: 128, plafond: 40000 }, 2023: { seuil: 123, plafond: 50000 },
  2024: { seuil: 118, plafond: 60000 }, 2025: { seuil: 113, plafond: 70000 }, 2026: { seuil: 108, plafond: 80000 },
};
// Décote forfaitaire par mois d'ancienneté (occasions importées) : [mois max, %].
const DECOTE: [number, number][] = [[3, 3], [6, 6], [9, 9], [12, 12], [18, 16], [24, 20], [36, 28], [48, 33],
  [60, 38], [72, 43], [84, 48], [96, 53], [108, 58], [120, 64], [132, 70], [144, 76], [156, 82], [168, 88], [180, 94]];

export interface Fourchette { bas: number; haut: number }
export interface Ligne { label: string; montant: Fourchette | null; detail: string }
export interface Couts {
  fr: boolean;
  region: Region | null;
  cv: Fourchette | null;
  cvSource: string;
  carteGrise: Fourchette;
  lignes: Ligne[];           // détail de la carte grise
  frais: Ligne[];            // frais d'import (annonce étrangère)
  total: Fourchette;
  avertissements: string[];
}

const arrondi = (n: number) => Math.floor(n + 0.5);

function decotePct(mois: number): number {
  for (const [borne, p] of DECOTE) if (mois <= borne) return p;
  return 100;
}

function malusCo2Brut(g: number, annee: number): number {
  const b = MALUS_ANNEE[Math.min(Math.max(annee, 2015), 2026)];
  const idx = g - (b.seuil - 108);
  if (idx < 108) return 0;
  if (idx > 191) return b.plafond;
  return Math.min(GRILLE_2026[idx - 108], b.plafond);
}

function malusMasseBrut(kg: number, annee: number): number {
  const tr: [number, number][] = annee >= 2026
    ? [[1500, 10], [1700, 15], [1800, 20], [1900, 25], [2000, 30]]
    : annee >= 2024 ? [[1600, 10], [1800, 15], [1900, 20], [2000, 25], [2100, 30]]
    : annee >= 2022 ? [[1800, 10]] : [];
  let t = 0;
  tr.forEach(([from, eur], i) => {
    const to = i + 1 < tr.length ? tr[i + 1][0] : Infinity;
    if (kg > from) t += (Math.min(kg, to) - from) * eur;
  });
  return t;
}

// Mois écoulés depuis la 1re immatriculation : exact si le mois est connu, sinon fourchette sur l'année.
function moisDepuis(c: Candidate, now: Date): Fourchette {
  const base = now.getFullYear() * 12 + now.getMonth() + 1;
  if (c.mois_immat) { const m = Math.max(1, base - (c.annee * 12 + c.mois_immat)); return { bas: m, haut: m }; }
  return { bas: Math.max(1, base - (c.annee * 12 + 12)), haut: Math.max(1, base - (c.annee * 12 + 1)) };
}

function puissanceFiscale(c: Candidate): { cv: Fourchette | null; source: string } {
  if (c.cv_fiscaux) return { cv: { bas: c.cv_fiscaux, haut: c.cv_fiscaux }, source: "indiqués dans l'annonce" };
  const kw = c.puissance_kw;
  if (!kw) return { cv: null, source: "" };
  const fuel = (c.carburant || "").toLowerCase();
  const wltp = Math.max(1, arrondi(1.34 + 1.8 * (kw / 100) ** 2 + 3.87 * (kw / 100)));
  const nedc = (co2: number) => Math.max(1, arrondi(co2 / 45 + (kw / 40) ** 1.6));
  let bas: number, haut: number;
  if (/electri/.test(fuel) || c.annee >= 2021) { bas = haut = wltp; }
  else if (c.co2_gkm) { bas = haut = nedc(c.co2_gkm); if (c.annee === 2020) { bas = Math.min(bas, wltp); haut = Math.max(haut, wltp); } }
  else { bas = nedc(95); haut = nedc(160); if (c.annee === 2020) { bas = Math.min(bas, wltp); haut = Math.max(haut, wltp); } }
  // Hybride : la puissance annoncée est souvent celle du système, plus forte que celle du moteur thermique.
  if (/hybri/.test(fuel)) bas = Math.max(1, bas - 1);
  return { cv: { bas, haut }, source: "calculés d'après la puissance du moteur, à confirmer case P.6 de la carte grise" };
}

export function coutsFrance(c: Candidate, regionCode: string | null, now = new Date()): Couts {
  const fr = isFr(c.source);
  const region = REGIONS.find((r) => r.code === regionCode) || null;
  const regs = region ? [region] : METRO;
  const av: string[] = [];
  const mois = moisDepuis(c, now);
  const fuel = (c.carburant || "").toLowerCase();
  const elec = /electri/.test(fuel) && !/hybri/.test(fuel);

  // Taxe régionale Y1 : CV × tarif ; -50 % à 10 ans révolus ; -50 % électrique en Hauts-de-France (non cumulables).
  const { cv, source } = puissanceFiscale(c);
  const cvF = cv || { bas: 4, haut: 9 };
  if (!c.cv_fiscaux && c.annee < 1998) av.push("Voiture d'avant juillet 1998 : sa puissance fiscale se lit sur la carte grise (barème selon la cylindrée) ; le calcul ci-dessus est indicatif.");
  if (!cv) av.push("Puissance fiscale inconnue : la carte grise est donnée pour 4 à 9 CV. Elle figure case P.6 de la carte grise.");
  const y1 = (cvn: number, reg: Region, m: number) => {
    const reduit = m >= 120 || (elec && reg.elec50);
    return cvn * reg.cv * (reduit ? 0.5 : 1);
  };
  const y1Bas = Math.min(...regs.map((reg) => y1(cvF.bas, reg, mois.haut)));
  const y1Haut = Math.max(...regs.map((reg) => y1(cvF.haut, reg, mois.bas)));
  const dix = mois.bas >= 120 ? "Plus de 10 ans : taxe régionale réduite de moitié. " : mois.haut >= 120 ? "Environ 10 ans : selon le mois exact de 1re immatriculation, la taxe régionale peut être réduite de moitié. " : "";
  const lignes: Ligne[] = [
    {
      label: "Taxe régionale",
      montant: { bas: y1Bas, haut: y1Haut },
      detail: `${cv ? `${cv.bas === cv.haut ? cv.bas : `${cv.bas} à ${cv.haut}`} CV fiscaux, ${source}` : "Puissance fiscale inconnue"}, × ${region ? `${region.cv.toLocaleString("fr-FR")} € par CV en ${region.nom}` : "43 € à 68,95 € par CV selon la région"}. ${dix}`.trim(),
    },
    { label: "Taxes fixes", montant: { bas: TAXES_FIXES, haut: TAXES_FIXES }, detail: "Taxe de gestion (11 €) et acheminement du titre (2,76 €)." },
  ];

  // Malus : seulement à la 1re immatriculation en France, donc pour une voiture importée.
  let malusBas = 0, malusHaut = 0;
  if (!fr) {
    if (c.annee < 2015) {
      lignes.push({ label: "Malus écologique", montant: { bas: 0, haut: 0 }, detail: "Aucun malus : 1re immatriculation avant 2015." });
    } else if (elec) {
      lignes.push({ label: "Malus écologique", montant: { bas: 0, haut: 0 }, detail: "Voiture électrique : exonérée de malus CO2 et de malus au poids." });
    } else {
      // Barème de l'année de 1re immatriculation, réduit de la décote forfaitaire liée à l'âge.
      const dBas = decotePct(mois.bas), dHaut = decotePct(mois.haut);
      const approx = c.annee !== 2026;
      let co2B = 0, co2H = 0, masseB = 0, masseH = 0;
      if (c.co2_gkm) {
        const brut = malusCo2Brut(c.co2_gkm, c.annee);
        co2B = brut * (1 - dHaut / 100) * (approx ? 0.85 : 1);
        co2H = brut * (1 - dBas / 100) * (approx ? 1.15 : 1);
      } else {
        av.push("CO2 non indiqué dans l'annonce : malus CO2 non calculé. Demandez la valeur au vendeur (case V.7 de la carte grise).");
      }
      if (c.masse_kg) {
        const hyb = /hybri/.test(fuel);
        masseB = malusMasseBrut(c.masse_kg - (hyb ? 200 : 0), c.annee) * (1 - dHaut / 100);
        masseH = malusMasseBrut(c.masse_kg - (hyb ? 100 : 0), c.annee) * (1 - dBas / 100);
      } else if (c.annee >= 2022) {
        av.push("Poids non indiqué : malus au poids non calculé (case G de la carte grise).");
      }
      const plafond = MALUS_ANNEE[Math.min(c.annee, 2026)].plafond;
      malusBas = Math.min(co2B + masseB, plafond);
      malusHaut = Math.min(co2H + masseH, plafond);
      lignes.push({
        label: "Malus écologique",
        montant: c.co2_gkm || c.masse_kg ? { bas: malusBas, haut: malusHaut } : null,
        detail: `Barème de l'année de 1re immatriculation (${c.annee}), réduit de ${dBas === dHaut ? dBas : `${dBas} à ${dHaut}`} % selon l'âge${c.co2_gkm ? `, ${c.co2_gkm} g/km de CO2` : ""}${c.masse_kg ? `, ${c.masse_kg.toLocaleString("fr-FR")} kg` : ""}.${approx ? " Grille de cette année estimée à partir de la grille officielle 2026." : ""}`,
      });
    }
  }
  const carteGrise = { bas: y1Bas + TAXES_FIXES + malusBas, haut: y1Haut + TAXES_FIXES + malusHaut };

  // Frais d'import (annonce étrangère) : estimations courantes, à ajuster selon votre organisation.
  const frais: Ligne[] = [];
  if (!fr) {
    const age4 = mois.haut > 48;
    frais.push(
      { label: "Rapatriement", montant: { bas: 300, haut: 1000 }, detail: "Aller en train et retour par la route avec plaques temporaires, ou convoyage par un transporteur." },
      { label: "Certificat de conformité", montant: { bas: 0, haut: 200 }, detail: "Souvent gratuit auprès du constructeur, payant chez certaines marques." },
      { label: "Quitus fiscal", montant: { bas: 0, haut: 0 }, detail: "Gratuit, à demander au centre des impôts." },
    );
    if (age4) frais.push({ label: "Contrôle technique français", montant: { bas: 70, haut: 95 }, detail: "Obligatoire pour une voiture de plus de 4 ans, moins de 6 mois avant la demande de carte grise." });
    frais.push({ label: "Plaques d'immatriculation", montant: { bas: 30, haut: 50 }, detail: "Plaques françaises posées." });
  }
  const fraisBas = frais.reduce((s, l) => s + (l.montant?.bas || 0), 0);
  const fraisHaut = frais.reduce((s, l) => s + (l.montant?.haut || 0), 0);
  const total = { bas: c.prix_eur + carteGrise.bas + fraisBas, haut: c.prix_eur + carteGrise.haut + fraisHaut };
  const cents = (f: Fourchette): Fourchette => ({ bas: Math.round(f.bas * 100) / 100, haut: Math.round(f.haut * 100) / 100 });
  return {
    fr, region, cv, cvSource: source, carteGrise: cents(carteGrise),
    lignes: lignes.map((l) => ({ ...l, montant: l.montant && cents(l.montant) })),
    frais, total: { bas: Math.floor(total.bas / 10) * 10, haut: Math.ceil(total.haut / 10) * 10 }, avertissements: av,
  };
}
