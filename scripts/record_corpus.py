"""Enregistre un corpus d'annonces reelles pour le banc d'essai de l'analyse de liens.

On paie Apify UNE fois ici ; ensuite scripts/bench.py rejoue tout gratuitement, autant de fois
qu'on veut (mode « replay »). Ce qui est deja dans le corpus n'est jamais rachete : relancer le
script reprend la ou il s'est arrete.

Deroulement :
  1. pour chaque site et chaque modele de la liste, une recherche (annonces recentes ou non) ;
  2. dans les resultats, un echantillon varie d'annonces par site (modeles et carburants differents) ;
  3. pour chacune, le parcours exact du site : lecture du lien (/evaluate-url) puis prix de marche
     (/market-value), ce qui enregistre aussi les annonces comparables.
  4. en option, vos propres liens (--liens fichier.txt, un lien par ligne) : liens de clients, cas
     qui ont pose probleme...

A lancer depuis la racine du repo, avec VERDICT_APIFY_TOKEN dans l'environnement ou dans .env :
  python scripts/record_corpus.py --dry-run                 # plan et estimation, rien n'est depense
  python scripts/record_corpus.py --marche fr --annonces-par-site 5
  python scripts/record_corpus.py                           # France + Allemagne, valeurs par defaut
  python scripts/record_corpus.py --liens liens.txt --sans-recherche

Le corpus (data/fixtures) contient des annonces reelles : il reste en local (ignore par Git).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("VERDICT_FIXTURES_DIR", str(ROOT / "data" / "fixtures"))
os.environ["VERDICT_APIFY_MODE"] = "record"
os.chdir(ROOT)  # .env lu a la racine

from fastapi.testclient import TestClient  # noqa: E402

from verdict_api.main import app, _source_from_url  # noqa: E402
from verdict_core.adapters.scrapers import replay  # noqa: E402
from verdict_core.adapters.scrapers.search_sources import MARKETS, _payload, search_all  # noqa: E402
from verdict_core.config import settings  # noqa: E402

# Modeles les plus vendus d'occasion, avec des carburants varies. Noms comme dans la liste du site.
MODELES = {
    "fr": [("Renault", "Clio"), ("Peugeot", "208"), ("Peugeot", "3008"), ("Citroen", "C3"),
           ("Dacia", "Sandero"), ("Volkswagen", "Golf"), ("Toyota", "Yaris"), ("Mercedes-Benz", "A 180")],
    "de": [("Volkswagen", "Golf"), ("BMW", "320"), ("Mercedes-Benz", "A 180"), ("Audi", "A3"),
           ("Opel", "Corsa"), ("Ford", "Focus"), ("Skoda", "Octavia"), ("Toyota", "Yaris")],
}

# Ordre de grandeur (dollars) pour l'estimation, volontairement pessimiste : a verifier dans
# le panneau Conso Apify apres un premier petit passage.
COUT_ANNONCE = 0.004
COUT_PASSAGE = 0.01


def market_value_body(c: dict) -> dict:
    """Meme corps que le site (apps/web/lib/analysis.ts, marketValueBody)."""
    klein = c.get("source") == "kleinanzeigen"
    return {
        "marque": c.get("marque") or None, "modele": None if klein else (c.get("modele") or None),
        "titre": c.get("titre"), "annee": c.get("annee"), "km": c.get("km"),
        "carburant": c.get("carburant"), "puissance_kw": c.get("puissance_kw"),
        "prix_eur": c.get("prix_eur"), "url": c.get("url"),
        "marche": "fr" if c.get("source") in MARKETS["fr"] else "de",
        "modele_site": c.get("modele") or None,
    }


def deja(source: str, kind: str, key: str) -> bool:
    return (Path(os.environ["VERDICT_FIXTURES_DIR"]) / source / kind / f"{key}.json").exists()


def echantillon(cands: list, n: int, seed: int) -> list:
    """n annonces variees : on tourne entre les modeles et on privilegie les carburants absents."""
    rnd = random.Random(seed)
    par_modele = defaultdict(list)
    for c in cands:
        par_modele[c["_modele"]].append(c)
    for lst in par_modele.values():
        rnd.shuffle(lst)
    choix, carbus = [], defaultdict(int)
    while len(choix) < n and any(par_modele.values()):
        for mod in list(par_modele):
            lst = par_modele[mod]
            if not lst or len(choix) >= n:
                continue
            lst.sort(key=lambda c: carbus[c.get("carburant") or "?"])
            c = lst.pop(0)
            choix.append(c)
            carbus[c.get("carburant") or "?"] += 1
    return choix


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--marche", choices=["fr", "de", "tout"], default="tout")
    ap.add_argument("--sites", help="sites a enregistrer, separes par des virgules (ex. leboncoin,lacentrale)")
    ap.add_argument("--modeles", type=int, default=6, help="nombre de modeles par marche (defaut 6)")
    ap.add_argument("--par-modele", type=int, default=12, help="annonces lues par recherche (defaut 12)")
    ap.add_argument("--annonces-par-site", type=int, default=8, help="annonces analysees par site (defaut 8)")
    ap.add_argument("--liens", help="fichier texte : un lien d'annonce par ligne, a enregistrer aussi")
    ap.add_argument("--sans-recherche", action="store_true", help="seulement les liens du fichier --liens")
    ap.add_argument("--dry-run", action="store_true", help="affiche le plan et l'estimation, sans rien depenser")
    ap.add_argument("--oui", action="store_true", help="ne pas demander de confirmation")
    ap.add_argument("--max-appels", type=int, default=40,
                    help="arret automatique apres ce nombre d'appels payants a Apify (defaut 40)")
    a = ap.parse_args()

    if not settings.apify_token and not a.dry_run:
        print("VERDICT_APIFY_TOKEN introuvable (environnement ou fichier .env a la racine).")
        return 1

    marches = ["fr", "de"] if a.marche == "tout" else [a.marche]
    sites = {m: list(MARKETS[m]) for m in marches}
    if a.sites:
        voulus = {s.strip() for s in a.sites.split(",") if s.strip()}
        sites = {m: [s for s in lst if s in voulus] for m, lst in sites.items()}
    liens = []
    if a.liens:
        liens = [l.strip() for l in Path(a.liens).read_text(encoding="utf-8").splitlines()
                 if l.strip().startswith("http")]

    # Plan et estimation.
    recherches = [] if a.sans_recherche else [
        (m, s, mk, md) for m in marches for s in sites[m] for mk, md in MODELES[m][: a.modeles]]
    nouvelles = [r for r in recherches if not deja(r[1], "search", replay.search_key(
        r[2], r[3], {}, _payload(r[1], r[2], r[3], {}, a.par_modele)))]
    n_ads = (0 if a.sans_recherche else sum(len(sites[m]) for m in marches) * a.annonces_par_site) + len(liens)
    # Par annonce : la lecture + environ une recherche de comparables nouvelle sur deux sites.
    annonces = len(nouvelles) * a.par_modele + n_ads * (1 + 20)
    passages = len(nouvelles) + n_ads * 3
    cout = annonces * COUT_ANNONCE + passages * COUT_PASSAGE
    print(f"Corpus : {os.environ['VERDICT_FIXTURES_DIR']}")
    print(f"Sites : {', '.join(s for m in marches for s in sites[m]) or '(aucun)'}")
    print(f"Recherches : {len(recherches)} dont {len(nouvelles)} a enregistrer ({a.par_modele} annonces chacune)")
    print(f"Annonces a analyser : {n_ads} (dont {len(liens)} de votre fichier)")
    print(f"Estimation haute : environ {cout:.2f} $ d'Apify ({annonces} annonces lues, {passages} passages).")
    print("Ce qui est deja enregistre n'est pas rachete.")
    if a.dry_run:
        return 0
    if not a.oui and input("Lancer l'enregistrement ? (oui/non) ").strip().lower() not in ("oui", "o", "yes", "y"):
        print("Annule.")
        return 0

    # Plafond de depense : chaque vrai appel a Apify est compte ; au-dela de --max-appels, le script
    # s'arrete proprement (ce qui est deja enregistre reste acquis).
    import verdict_core.adapters.scrapers.search_sources as ss
    vrai_post = ss._post
    compteur = {"n": 0}

    class PlafondAtteint(Exception):
        pass

    def post_compte(*args, **kwargs):
        if compteur["n"] >= a.max_appels:
            raise PlafondAtteint(f"plafond de {a.max_appels} appels Apify atteint")
        compteur["n"] += 1
        print(f"    (appel Apify n°{compteur['n']}/{a.max_appels})")
        return vrai_post(*args, **kwargs)

    ss._post = post_compte
    client = TestClient(app)
    journal = []
    t0 = time.time()

    # 1. Recherches et echantillon par site.
    a_analyser: list[tuple[str, str]] = []
    for m in marches:
        for s in sites[m]:
            cands = []
            for mk, md in MODELES[m][: a.modeles]:
                print(f"[recherche] {s} : {mk} {md}")
                try:
                    found, errors = search_all(mk, md, f={}, max_results=a.par_modele,
                                               sources=[s], max_age_days=None)
                except Exception as e:  # noqa: BLE001
                    found, errors = [], {s: str(e)}
                if errors:
                    print(f"    probleme : {errors.get(s, errors)}")
                    journal.append({"etape": "recherche", "site": s, "modele": f"{mk} {md}", "erreur": str(errors)})
                for c in found:
                    d = c.model_dump()
                    d["_modele"] = f"{mk} {md}"
                    if d.get("url"):
                        cands.append(d)
            if a.sans_recherche:
                continue
            for c in echantillon(cands, a.annonces_par_site, seed=sum(map(ord, s))):
                a_analyser.append((s, c["url"]))
    for l in liens:
        src = _source_from_url(l)
        if not src:
            print(f"[ignore] lien non reconnu : {l}")
            continue
        a_analyser.append((src, l))

    # 2. Parcours du site pour chaque annonce : lecture puis prix de marche.
    for i, (s, url) in enumerate(a_analyser, 1):
        print(f"[annonce {i}/{len(a_analyser)}] {s} : {url}")
        r = client.post("/evaluate-url", json={"url": url})
        if r.status_code != 200:
            print(f"    lecture : HTTP {r.status_code} {r.text[:200]}")
            journal.append({"etape": "lecture", "site": s, "url": url, "erreur": f"HTTP {r.status_code} {r.text[:300]}"})
            continue
        c = r.json()["candidate"]
        mv = client.post("/market-value", json=market_value_body(c))
        if mv.status_code != 200:
            journal.append({"etape": "prix", "site": s, "url": url, "erreur": f"HTTP {mv.status_code} {mv.text[:300]}"})
        else:
            print(f"    prix de marche : {mv.json().get('estimate')} ({mv.json().get('n')} comparables)")

    if compteur["n"] >= a.max_appels:
        print(f"\nArret : plafond de {a.max_appels} appels Apify atteint. Relancez avec --max-appels pour continuer.")
    out = Path(os.environ["VERDICT_FIXTURES_DIR"]) / "journal_enregistrement.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(journal, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nTermine en {round(time.time() - t0)} s. Annonces dans le corpus : {len(replay.corpus_ads())}.")
    print(f"Problemes rencontres : {len(journal)} (voir {out}).")
    print("Etape suivante : python scripts/bench.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
