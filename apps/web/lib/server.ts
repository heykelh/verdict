// Réveil et disponibilité de l'API (Render, offre gratuite).
//
// Render met le serveur en veille après 15 minutes sans requête. Le relancer prend en pratique
// 1 à 3 minutes (parfois plus) : c'est le démarrage de la machine chez Render, pas notre code,
// qui démarre en moins d'une seconde. Pendant ce réveil, Render renvoie au navigateur une page d'attente que le site ne peut
// pas lire : un appel direct échoue alors en quelques secondes (« Failed to fetch »).
// On interroge donc /health toutes les 3 secondes jusqu'à ce que le serveur réponde, avant de
// lancer une recherche ou une analyse. Pas besoin de « redémarrer » : chaque appel le réveille.
import { useCallback, useEffect, useRef, useState } from "react";

export const API = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export type ServerState = "verif" | "reveil" | "pret" | "injoignable";

export const SERVER_LABEL: Record<ServerState, string> = {
  verif: "Vérification du serveur…",
  reveil: "Réveil du serveur (1 à 3 minutes après une pause)…",
  pret: "Serveur prêt",
  injoignable: "Serveur injoignable",
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Une interrogation de /health, abandonnée au bout de `ms`. */
export async function pingHealth(ms = 6000): Promise<boolean> {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), ms);
  try {
    const r = await fetch(`${API}/health`, { cache: "no-store", signal: ctrl.signal });
    return r.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(t);
  }
}

/** Attend que le serveur réponde (5 minutes au plus). `onState` suit l'avancement. */
export async function waitServer(onState?: (s: ServerState) => void, maxMs = 300000): Promise<boolean> {
  onState?.("verif");
  if (await pingHealth()) { onState?.("pret"); return true; }
  onState?.("reveil");
  const end = Date.now() + maxMs;
  while (Date.now() < end) {
    await sleep(3000);
    if (await pingHealth()) { onState?.("pret"); return true; }
  }
  onState?.("injoignable");
  return false;
}

// Dernier « serveur prêt » connu, partagé par les composants de la page : inutile de revérifier
// pendant 5 minutes (Render ne s'endort qu'après 15 minutes sans requête).
let lastOk = 0;
const FRESH_MS = 5 * 60 * 1000;

/** Avant un appel : instantané si le serveur a répondu récemment, sinon attente du réveil. */
export async function ensureServer(onState?: (s: ServerState) => void): Promise<boolean> {
  if (Date.now() - lastOk < FRESH_MS) { onState?.("pret"); return true; }
  const ok = await waitServer(onState);
  if (ok) lastOk = Date.now();
  return ok;
}

export const markServerOk = () => { lastOk = Date.now(); };

/** État du serveur pour un voyant : vérifié à l'ouverture de la page et au retour sur l'onglet. */
export function useServerStatus(): [ServerState, () => void, (s: ServerState) => void] {
  const [state, setState] = useState<ServerState>("verif");
  const busy = useRef(false);
  const check = useCallback(() => {
    if (busy.current) return;
    busy.current = true;
    lastOk = 0;
    void ensureServer(setState).finally(() => { busy.current = false; });
  }, []);
  useEffect(() => {
    if (!busy.current) {
      busy.current = true;
      void ensureServer(setState).finally(() => { busy.current = false; });
    }
    const onVis = () => {
      if (document.visibilityState === "visible" && Date.now() - lastOk > FRESH_MS && !busy.current) {
        busy.current = true;
        void ensureServer(setState).finally(() => { busy.current = false; });
      }
    };
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);
  return [state, check, setState];
}
