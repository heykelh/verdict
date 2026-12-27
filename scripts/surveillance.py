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

Notifications :
- mode complet (chaque matin) : TOUJOURS un rapport, que tout aille bien ou non. Il detaille chaque
  verification ; pour chaque souci, il dit pourquoi et comment reparer.
- mode rapide (toutes les heures) : seulement en cas de souci, une fois, puis rappel toutes les
  6 heures tant qu'il dure ; un message « retabli » quand il disparait.
L'etat est garde dans le stockage Apify « verdict-incidents » (enregistrement « surveillance-etat »).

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
    return "site en ligne" + (" (protege par mot de passe)" if code == 401 else "")


def usage_apify() -> tuple[float | None, float | None]:
    d = (apify("GET", "/users/me/limits") or {}).get("data", {})
    return (d.get("current") or {}).get("monthlyUsageUsd"), (d.get("limits") or {}).get("maxMonthlyUsageUsd")


def check_quota(alertes: dict) -> str:
    used, cap = usage_apify()
    if not used or not cap:
        return "quota Apify illisible"
    pct = 100 * used / cap
    if pct >= 80:
        alertes["quota"] = (f"Quota Apify du mois utilise a {pct:.0f} % ({used:.2f} $ sur {cap:.2f} $). "
                            "Au-dela de la limite, plus aucune analyse ne fonctionne.")
    return f"quota Apify du mois : {pct:.0f} % ({used:.2f} $ sur {cap:.2f} $)"


def acteurs() -> dict[str, list[str]]:
    """Acteur Apify -> sites qui l'utilisent."""
    out: dict[str, list[str]] = {}
    for src, act in ss._ACTORS.items():
        out.setdefault(act, []).append(src)
    out.setdefault(ss.LBC_DETAILS, []).append("leboncoin (lecture d'une annonce)")
    out.setdefault(ss.MOBILE_DETAILS, []).append("mobile.de (lecture d'une annonce, secours)")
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
    return f"{len(acteurs())} acteurs Apify disponibles", ids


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
    ko = sum(v[1] for v in stats.values())
    return f"{total} passage(s) Apify ces {heures} dernieres heures, dont {ko} en echec"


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
        if not items:
            raise RuntimeError("l'acteur n'a renvoye aucune annonce pour ce lien. " + diagnostic(items, c0))
        c = ss.to_candidate(items[0])
        if not c or not (c.prix_eur and c.km is not None and c.annee):
            raise RuntimeError("annonce lue mais prix, kilometrage ou annee absents. " + diagnostic(items, c0))
    except Plafond:
        raise
    except Exception as e:
        alertes[f"lecture:{src}"] = (f"{nom} : la lecture d'une annonce par son lien echoue, donc l'analyse "
                                     f"des clients aussi ({str(e)[:700]}). Annonce testee : {c0.url}")
        return f"{nom} : lecture en echec"
    lecteur = items[0].get("_lecteur") if isinstance(items[0], dict) else None
    via = f", lue par le {lecteur}" if lecteur else ""
    if (st.get(src) or {}).get("lecteur") == "service de secours":
        via += ", recherche par le service de secours"
    return f"{nom} : OK ({len(cands)} annonces, lecture {c.prix_eur} EUR{via})"


def diagnostic(items: list, c0) -> str:
    """Ce que le site a vraiment renvoye, pour comprendre sans relancer : nombre d'annonces, champs
    presents, valeurs lues, et ce que la recherche avait trouve pour la meme annonce."""
    if not items:
        return (f"La recherche avait pourtant lu cette annonce : {c0.prix_eur} EUR, {c0.km} km, {c0.annee}."
                if c0 else "Aucune annonce renvoyee.")
    it = items[0] if isinstance(items[0], dict) else {}
    err = next((str(it[k])[:120] for k in ("error", "errorMessage", "message", "#error") if it.get(k)), None)
    vals = {k: it.get(k) for k in ("price", "mileageKm", "mileage", "firstRegistration", "year") if k in it}
    champs = ", ".join(list(it.keys())[:25])
    vu = f"La recherche avait lu : {c0.prix_eur} EUR, {c0.km} km, {c0.annee}." if c0 else ""
    return (f"{len(items)} annonce(s) renvoyee(s). " + (f"Message du site : {err}. " if err else "")
            + f"Valeurs lues : {vals or 'aucune'}. Champs presents : {champs or 'aucun'}. {vu}")


# Comment reparer, selon le type de souci (debut de la cle d'alerte).
REPARER = {
    "site": "Ouvrir Vercel > Deployments : si le dernier deploiement est en erreur, relancer le precedent "
            "(Redeploy). Verifier aussi le domaine chez OVH (DNS) s'il ne repond plus du tout.",
    "quota": "Apify > Billing > Limits : relever la limite ou passer au forfait superieur. Apify > Runs "
             "montre quel acteur consomme le plus.",
    "acteur": "L'acteur a ete retire ou abandonne par son auteur : chercher un remplacant pour ce site sur "
              "Apify Store, puis changer son nom dans search_sources.py (_ACTORS ou LBC_DETAILS).",
    "passages": "Apify > Runs, filtrer sur cet acteur, ouvrir un passage en echec et lire le Log : site qui "
                "bloque, presentation changee, ou credit epuise. Les incidents des clients sont dans "
                "/admin/incidents.",
    "serveur": "Render > Logs : chercher une erreur au demarrage, puis Manual Deploy. Verifier que le "
               "service n'est pas suspendu (Render > Dashboard).",
    "recherche": "Le site bloque l'acteur ou a change sa presentation : Apify > Runs > dernier passage de "
                 "l'acteur de ce site, onglet Output. Vide : relancer plus tard, puis chercher un autre "
                 "acteur si ca dure. Rempli mais illisible : me transmettre l'Output pour adapter la lecture.",
    "lecture": "La recherche marche mais la lecture par lien echoue, donc les analyses des clients sur ce "
               "site aussi : Apify > Runs > dernier passage de l'acteur, onglet Output. Si les champs ont "
               "change de nom, me transmettre l'Output pour adapter la lecture ; si le site bloque, "
               "reessayer plus tard.",
}


def reparer(cle: str) -> str:
    return REPARER.get(cle.split(":")[0], "Voir le journal de l'onglet Actions du depot GitHub.")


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


# --- envoi des notifications ---------------------------------------------------------------
MODE_CLE = ("serveur", "recherche:", "lecture:")      # verifiees seulement le matin (mode complet)


def mode_de(cle: str) -> str:
    return "complet" if cle.startswith(MODE_CLE) else "rapide"


def bloc_souci(cle: str, msg: str) -> str:
    return f"PROBLEME : {msg}\nCOMMENT REPARER : {reparer(cle)}"


def historiser(sid: str | None, alertes: dict) -> None:
    """Ajoute les soucis envoyes au journal des incidents (page /admin/incidents), dans le meme
    stockage que les incidents des analyses : un enregistrement par jour."""
    if not sid or not alertes:
        return
    key = f"incidents-{datetime.now(timezone.utc):%Y-%m-%d}"
    try:
        try:
            jour = apify("GET", f"/key-value-stores/{sid}/records/{key}")
        except urllib.error.HTTPError:
            jour = []
        jour = jour if isinstance(jour, list) else []
        at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for k, msg in alertes.items():
            src = k.split(":", 1)[1] if ":" in k and k.split(":", 1)[1] in NOMS else None
            jour.append({"at": at, "kind": "surveillance", "source": src, "url": "", "status": None,
                         "detail": f"{msg} | Comment reparer : {reparer(k)}"[:600], "origin": "surveillance"})
        apify("PUT", f"/key-value-stores/{sid}/records/{key}", json.dumps(jour[-500:], ensure_ascii=False).encode())
    except Exception as e:  # le journal ne doit pas empecher la notification
        print("JOURNAL_NON_ECRIT", e)


def publier(mode: str, alertes: dict, resume: list[str], sid: str | None) -> None:
    now = time.time()
    etat = lire_etat(sid) if sid else {}
    print("\n".join(resume))
    for k, m in alertes.items():
        print("ALERTE", m)
        print("  REPARER", reparer(k))

    if mode == "complet":
        # Rapport quotidien, toujours envoye.
        retablis = [e["msg"] for k, e in etat.items() if mode_de(k) == "complet" and k not in alertes]
        corps = ["Verifications faites :", *[f"- {l}" for l in resume[1:]]]
        if alertes:
            corps += ["", f"{len(alertes)} souci(s) :"] + [bloc_souci(k, m) for k, m in alertes.items()]
        if retablis:
            corps += ["", "Retabli depuis le dernier rapport :"] + [f"- {m}" for m in retablis]
        titre = (f"AutoVerdicts : {len(alertes)} souci(s) ce matin" if alertes
                 else "AutoVerdicts : tout fonctionne")
        notify.send(titre, "\n".join(corps), priority="haute" if alertes else "basse",
                    tags=["rotating_light"] if alertes else ["white_check_mark"],
                    click=f"{SITE_URL}/admin/incidents")
        historiser(sid, alertes)
        for k in [k for k in etat if mode_de(k) == "complet" and k not in alertes]:
            etat.pop(k)
        for k, m in alertes.items():
            # Le rapport vaut envoi : le mode rapide ne renvoie pas le meme souci tout de suite.
            etat[k] = {"mode": mode_de(k), "depuis": etat.get(k, {}).get("depuis", now), "envoi": now, "msg": m}
    else:
        nouvelles, retablies, envoyees = [], [], {}
        for k, msg in alertes.items():
            e = etat.get(k)
            if not e or now - e.get("envoi", 0) >= RAPPEL_H * 3600:
                nouvelles.append(("(toujours) " if e else "") + bloc_souci(k, msg))
                envoyees[k] = msg
                etat[k] = {"mode": "rapide", "depuis": (e or {}).get("depuis", now), "envoi": now, "msg": msg}
        for k in [k for k, e in etat.items() if mode_de(k) == "rapide" and k not in alertes]:
            retablies.append(etat.pop(k)["msg"])
        if nouvelles:
            urgent = any(k in ("serveur", "site") for k in alertes)
            notify.send(f"AutoVerdicts : {len(nouvelles)} souci(s) detecte(s)", "\n\n".join(nouvelles),
                        priority="urgente" if urgent else "haute", tags=["rotating_light"],
                        click=f"{SITE_URL}/admin/incidents")
        historiser(sid, envoyees)
        if retablies:
            notify.send("AutoVerdicts : retabli", "Ces soucis ont disparu :\n\n" + "\n\n".join(retablies),
                        priority="normale", tags=["white_check_mark"])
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
        avant = usage_apify()[0]
        resume.extend(check_sources(alertes, sources))
        apres = usage_apify()[0]
        if avant is not None and apres is not None and apres >= avant:
            resume.append(f"cout de la verification : environ {apres - avant:.2f} $ (chiffre Apify, parfois en retard)")
    sid = None if a.sans_etat else store_id()
    publier(a.mode, alertes, resume, sid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
