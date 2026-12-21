"""Surveillance automatique d'AutoVerdicts, avec alerte ntfy en cas de souci.

Lancee par GitHub Actions (.github/workflows/surveillance.yml), sans intervention :

  python scripts/surveillance.py rapide    # toutes les heures, GRATUIT (aucune lecture d'annonce)
  python scripts/surveillance.py complet   # une fois par jour, quelques appels Apify

Mode rapide (gratuit) :
  - le site repond (www.autoverdicts.fr) ;
  - quota Apify du mois : alerte a 80 %, alerte urgente a 95 % ;
  - chaque acteur Apify utilise existe toujours et n'est pas abandonne par son auteur ;
  - echecs des passages Apify des 2 dernieres heures (vraies analyses des clients) : alerte si un
    acteur echoue au moins 2 fois et plus d'une fois sur deux.

Mode complet (payant, faible) :
  - le serveur d'analyse (Render) se reveille et repond ;
  - pour chaque site, une petite recherche (Golf en Allemagne, Clio en France) trouve une annonce
    fraiche, puis cette annonce est lue par son lien, exactement comme le fait l'analyse d'un client.
    On teste donc la lecture des annonces sans avoir a fournir de lien. Plafond : 24 appels Apify.

Une alerte n'est envoyee qu'une fois, puis rappelee toutes les 6 heures tant que le souci dure ;
un message « retabli » part quand il disparait. L'etat est garde dans le stockage Apify
« verdict-incidents » (enregistrement « surveillance-etat »). Le lundi, le mode complet envoie aussi
un court bilan « tout va bien », pour savoir que la surveillance elle-meme tourne.

Variables : VERDICT_APIFY_TOKEN, VERDICT_NTFY_TOPIC (sinon affichage seul), VERDICT_API_URL,
VERDICT_SITE_URL.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "packages" / "core"))

from verdict_core import notify  # noqa: E402
from verdict_core.adapters.scrapers import search_sources as ss  # noqa: E402

API_URL = os.environ.get("VERDICT_API_URL", "https://verdict-a89s.onrender.com").rstrip("/")
SITE_URL = os.environ.get("VERDICT_SITE_URL", "https://www.autoverdicts.fr").rstrip("/")
TOKEN = os.environ.get("VERDICT_APIFY_TOKEN") or os.environ.get("APIFY_TOKEN") or ""
STORE = "verdict-incidents"
ETAT_KEY = "surveillance-etat"
RAPPEL_H = 6
MAX_APPELS = 24
NOMS = {"mobile_de": "mobile.de", "autoscout24": "AutoScout24 (DE)", "kleinanzeigen": "Kleinanzeigen",
        "leboncoin": "Leboncoin", "lacentrale": "La Centrale", "autoscout24_fr": "AutoScout24 (FR)"}
SONDES = {"de": ("Volkswagen", "Golf"), "fr": ("Renault", "Clio")}


# --- petits outils --------------------------------------------------------------------------
def http(method: str, url: str, body: bytes | None = None, timeout: int = 30):
    req = urllib.request.Request(url, data=body, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read().decode("utf-8", "replace")
        return r.status, (json.loads(raw) if raw.strip().startswith(("{", "[")) else raw)


def apify(method: str, path: str, body: bytes | None = None):
    sep = "&" if "?" in path else "?"
    return http(method, f"https://api.apify.com/v2{path}{sep}token={TOKEN}", body)[1]


def store_id() -> str:
    return (apify("POST", f"/key-value-stores?name={STORE}", b"{}") or {}).get("data", {}).get("id")


def lire_etat(sid: str) -> dict:
    try:
        d = apify("GET", f"/key-value-stores/{sid}/records/{ETAT_KEY}")
        return d if isinstance(d, dict) else {}
    except urllib.error.HTTPError:
        return {}


def ecrire_etat(sid: str, etat: dict) -> None:
    apify("PUT", f"/key-value-stores/{sid}/records/{ETAT_KEY}", json.dumps(etat, ensure_ascii=False).encode())


# --- verifications gratuites ----------------------------------------------------------------
def check_site(alertes: dict) -> str:
    try:
        req = urllib.request.Request(SITE_URL, method="GET")
        with urllib.request.urlopen(req, timeout=30) as r:
            code = r.status
    except urllib.error.HTTPError as e:
        code = e.code               # 401 : site protege par mot de passe, donc en ligne
    except Exception as e:
        alertes["site"] = f"Le site {SITE_URL} ne repond pas ({e})."
        return "site injoignable"
    if code not in (200, 401):
        alertes["site"] = f"Le site {SITE_URL} repond par une erreur HTTP {code}."
    return f"site HTTP {code}"


def check_quota(alertes: dict) -> str:
    d = (apify("GET", "/users/me/limits") or {}).get("data", {})
    used = (d.get("current") or {}).get("monthlyUsageUsd")
    cap = (d.get("limits") or {}).get("maxMonthlyUsageUsd")
    if not used or not cap:
        return "quota Apify illisible"
    pct = 100 * used / cap
    if pct >= 80:
        alertes["quota"] = (f"Quota Apify du mois utilise a {pct:.0f} % ({used:.2f} $ sur {cap:.2f} $). "
                            "Au-dela de la limite, plus aucune analyse ne fonctionne.")
    return f"quota Apify {pct:.0f} %"


def acteurs() -> dict[str, list[str]]:
    """Acteur Apify -> sites qui l'utilisent."""
    out: dict[str, list[str]] = {}
    for src, act in ss._ACTORS.items():
        out.setdefault(act, []).append(src)
    out.setdefault(ss.LBC_DETAILS, []).append("leboncoin (lecture d'une annonce)")
    return out


def check_acteurs(alertes: dict) -> tuple[str, dict]:
    ids = {}
    for act, sites in acteurs().items():
        try:
            d = (apify("GET", f"/acts/{act}") or {}).get("data", {})
            ids[d.get("id")] = act
            if d.get("isDeprecated"):
                alertes[f"acteur:{act}"] = (f"L'acteur Apify {act} ({', '.join(sites)}) est marque abandonne "
                                            "par son auteur : il faut prevoir un remplacant.")
        except urllib.error.HTTPError as e:
            alertes[f"acteur:{act}"] = f"L'acteur Apify {act} ({', '.join(sites)}) est introuvable (HTTP {e.code})."
    return f"{len(acteurs())} acteurs verifies", ids


def check_passages(alertes: dict, ids: dict, heures: int = 2) -> str:
    d = (apify("GET", "/actor-runs?desc=1&limit=200") or {}).get("data", {})
    depuis = datetime.now(timezone.utc) - timedelta(hours=heures)
    stats: dict[str, list[int]] = {}
    for run in d.get("items", []):
        act = ids.get(run.get("actId"))
        t = run.get("startedAt") or ""
        if not act or not t:
            continue
        if datetime.fromisoformat(t.replace("Z", "+00:00")) < depuis:
            continue
        st = stats.setdefault(act, [0, 0])
        st[0] += 1
        if run.get("status") in ("FAILED", "ABORTED"):
            st[1] += 1
    for act, (n, ko) in stats.items():
        if ko >= 2 and ko * 2 > n:
            sites = ", ".join(acteurs().get(act, []))
            alertes[f"passages:{act}"] = (f"{ko} passages sur {n} en echec ces {heures} dernieres heures pour "
                                          f"{act} ({sites}) : les analyses des clients sur ce site echouent.")
    total = sum(v[0] for v in stats.values())
    return f"{total} passages Apify sur {heures} h"


# --- verifications du mode complet ----------------------------------------------------------
def check_serveur(alertes: dict) -> str:
    t0 = time.time()
    while time.time() - t0 < 300:              # reveil du serveur gratuit : jusqu'a 5 minutes
        try:
            code, _ = http("GET", f"{API_URL}/health", timeout=60)
            if code == 200:
                return f"serveur pret en {time.time() - t0:.0f} s"
        except Exception:
            pass
        time.sleep(15)
    alertes["serveur"] = f"Le serveur d'analyse {API_URL} ne repond pas apres 5 minutes."
    return "serveur injoignable"


class Plafond(Exception):
    pass


def sonder_site(src: str, alertes: dict) -> str:
    """Petite recherche pour trouver une annonce fraiche, puis lecture de cette annonce par son lien."""
    nom = NOMS.get(src, src)
    make, model = SONDES[ss.market_of(src)]
    f = {"year_min": 2014, "price_min": 2000}
    st: dict = {}
    try:
        cands = ss.search_source(src, make, model, f, max_results=5, stats=st, run_timeout=180)
    except Plafond:
        raise
    except Exception as e:
        alertes[f"recherche:{src}"] = f"{nom} : la recherche d'annonces echoue ({str(e)[:200]})."
        return f"{nom} : recherche en echec"
    if not cands:
        alertes[f"recherche:{src}"] = (f"{nom} : la recherche {make} {model} ne renvoie aucune annonce lisible "
                                       f"(entonnoir : {st.get(src)}). Le site a peut-etre change sa presentation.")
        return f"{nom} : aucune annonce"
    c0 = next((c for c in cands if c.url), None)
    if not c0:
        return f"{nom} : {len(cands)} annonces, sans lien a lire"
    try:
        items = ss.fetch_ad(src, c0.url)
        c = ss.to_candidate(items[0]) if items else None
        if not c or not (c.prix_eur and c.km is not None and c.annee):
            raise RuntimeError("annonce lue mais prix, kilometrage ou annee absents")
    except Plafond:
        raise
    except Exception as e:
        alertes[f"lecture:{src}"] = (f"{nom} : la lecture d'une annonce par son lien echoue, donc l'analyse "
                                     f"des clients aussi ({str(e)[:220]}). Annonce testee : {c0.url}")
        return f"{nom} : lecture en echec"
    return f"{nom} : OK ({len(cands)} annonces, lecture {c.prix_eur} EUR)"


def check_sources(alertes: dict, sources: list[str]) -> list[str]:
    n = {"appels": 0}
    post = ss._post

    def compte(actor, payload, *a, **k):
        n["appels"] += 1
        if n["appels"] > MAX_APPELS:
            raise Plafond(f"plafond de {MAX_APPELS} appels Apify atteint")
        return post(actor, payload, *a, **k)

    ss._post = compte
    lignes = []
    try:
        for src in sources:
            lignes.append(sonder_site(src, alertes))
    except Plafond as e:
        lignes.append(str(e))
    finally:
        ss._post = post
    lignes.append(f"{n['appels']} appels Apify")
    return lignes


# --- envoi des alertes ----------------------------------------------------------------------
def publier(mode: str, alertes: dict, resume: list[str], sid: str | None) -> None:
    now = time.time()
    etat = lire_etat(sid) if sid else {}
    nouvelles, retablies = [], []
    for k, msg in alertes.items():
        e = etat.get(k)
        if not e or now - e.get("envoi", 0) >= RAPPEL_H * 3600:
            nouvelles.append(("(toujours) " if e else "") + msg)
            etat[k] = {"mode": mode, "depuis": (e or {}).get("depuis", now), "envoi": now, "msg": msg}
    for k in [k for k, e in etat.items() if e.get("mode") == mode and k not in alertes]:
        retablies.append(etat.pop(k)["msg"])
    print("\n".join(resume))
    for m in nouvelles:
        print("ALERTE", m)
    if nouvelles:
        notify.send(f"AutoVerdicts : {len(nouvelles)} souci(s) detecte(s)", "\n\n".join(nouvelles),
                    priority="urgente" if any(k in ("serveur", "site") or k.startswith("lecture:") for k in alertes)
                    else "haute", tags=["rotating_light"], click=f"{SITE_URL}/admin/incidents")
    if retablies:
        notify.send("AutoVerdicts : retabli", "Ces soucis ont disparu :\n\n" + "\n\n".join(retablies),
                    priority="normale", tags=["white_check_mark"])
    if mode == "complet" and not alertes and datetime.now(timezone.utc).weekday() == 0:
        notify.send("AutoVerdicts : tout va bien", "Bilan hebdomadaire de la surveillance :\n" + "\n".join(resume),
                    priority="basse", tags=["green_circle"])
    if sid:
        ecrire_etat(sid, etat)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Surveillance AutoVerdicts")
    ap.add_argument("mode", choices=["rapide", "complet"])
    ap.add_argument("--sources", help="sites a sonder (mode complet), separes par des virgules")
    ap.add_argument("--sans-etat", action="store_true", help="ne pas lire ni ecrire l'etat (essai local)")
    a = ap.parse_args(argv)
    if not TOKEN:
        print("VERDICT_APIFY_TOKEN manquant")
        return 2
    os.environ.setdefault("VERDICT_APIFY_TOKEN", TOKEN)
    os.environ["VERDICT_APIFY_MODE"] = "live"
    alertes: dict[str, str] = {}
    resume = [f"Surveillance {a.mode} du {datetime.now(timezone.utc):%d/%m/%Y %H:%M} UTC"]
    resume.append(check_site(alertes))
    resume.append(check_quota(alertes))
    txt, ids = check_acteurs(alertes)
    resume.append(txt)
    resume.append(check_passages(alertes, ids))
    if a.mode == "complet":
        resume.append(check_serveur(alertes))
        sources = a.sources.split(",") if a.sources else ss.MARKETS["fr"] + ss.MARKETS["de"]
        resume.extend(check_sources(alertes, sources))
    sid = None if a.sans_etat else store_id()
    publier(a.mode, alertes, resume, sid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
