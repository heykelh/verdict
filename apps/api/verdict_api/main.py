"""API VERDICT : expose le moteur en HTTP. Ne calcule rien, delegue a verdict_core."""
from __future__ import annotations

import threading
import time
import uuid
from collections import Counter
from datetime import date
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from verdict_core.adapters.scrapers import apify_mobile
from verdict_core.adapters.scrapers.registry import gather
from verdict_core.adapters.scrapers.search_sources import (
    _ACTORS, FR_SOURCES, MARKETS, SITE_TIMEOUT_S, _payload, _post, _posted_date, fetch_ad, market_of,
    norm_fuel, refine_source, search_all, to_candidate,
)
from verdict_core.cli import run
from verdict_core.config import settings
from verdict_core.engine.malus import malus_co2, malus_poids, refaction_occasion
from verdict_core.engine.market_value import estimate_value
from verdict_core.engine.ranking import rank_candidates
from verdict_core.market_types import Candidate, SearchCriteria
from verdict_core.reference import load_malus
from verdict_core.repository import FileEvaluationRepository
from verdict_core.vehicle_names import clean_site_model, guess_make_model

from .engine_ai import router as engine_ai_router
from .incidents import log_incident
from .incidents import router as incidents_router
from .schemas import (
    CarSearchRequest, ComparablesRequest, ComparablesResponse,
    EvaluateFromUrlRequest, EvaluationRequest, EvaluationResponse,
)

app = FastAPI(title="VERDICT API", version="0.1")
# Identification IA du moteur (/engine-ai) : cle ANTHROPIC_API_KEY cote serveur uniquement.
app.include_router(engine_ai_router)
# Journal des analyses ratees (/incidents, reserve a l'admin).
app.include_router(incidents_router)

_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=_origins, allow_methods=["*"], allow_headers=["*"],
)

_repo = FileEvaluationRepository()
_IMPORT_FEES_DEFAUT = 1640.0


def _cout_pose(c) -> float:
    """Cout estime une fois pose en France : prix + malus 2026 + frais d'import.
    Annonce francaise : voiture deja immatriculee en France, ni import ni malus (prix seul ;
    la carte grise de changement de titulaire depend de la region et de la puissance fiscale)."""
    if c.source in FR_SOURCES:
        return round(c.prix_eur, 2)
    malus = load_malus(2026)
    age = max(0, date.today().year - c.annee)
    mco2 = refaction_occasion(malus_co2(c.co2_gkm, malus["co2"]).montant_eur, age, malus["occasion"])
    mpoids = refaction_occasion(malus_poids(c.masse_kg, c.carburant or "", malus["poids"]), age, malus["occasion"])
    return round(c.prix_eur + mco2 + mpoids + _IMPORT_FEES_DEFAUT, 2)


def _source_from_url(url: str) -> str | None:
    h = urlparse(url).netloc.lower()
    if "mobile.de" in h:
        return "mobile_de"
    if "autoscout24.fr" in h:
        return "autoscout24_fr"
    if "autoscout24" in h:
        return "autoscout24"
    if "kleinanzeigen" in h:
        return "kleinanzeigen"
    if "leboncoin.fr" in h:
        return "leboncoin"
    if "lacentrale.fr" in h:
        return "lacentrale"
    return None


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/evaluate", response_model=EvaluationResponse)
def evaluate(req: EvaluationRequest) -> EvaluationResponse:
    evaluation, fiche = run(req.model_dump(mode="json"))
    eid = _repo.save(evaluation)
    return EvaluationResponse(id=eid, evaluation=evaluation, fiche=fiche)


@app.post("/comparables", response_model=ComparablesResponse)
def comparables(req: ComparablesRequest) -> ComparablesResponse:
    crit = SearchCriteria(
        marque=req.marque, modele=req.modele, annee=req.annee, km=req.km,
        annee_tol=req.annee_tol, km_tol=req.km_tol,
    )
    comps = gather(crit, sources=req.sources)
    return ComparablesResponse(count=len(comps), comparables=comps)


def _search_sources(req: CarSearchRequest) -> list[str]:
    """Sites coches, sinon tous ceux du marche demande (Allemagne par defaut)."""
    return list(req.sources or MARKETS.get(req.market or "de", MARKETS["de"]))


def _run_search(req: CarSearchRequest, on_progress=None) -> dict:
    """Recherche complete : sites en parallele, classement, cout pose. Ne leve jamais :
    une erreur est renvoyee dans `errors` pour etre affichee par le site."""
    import traceback
    try:
        n = max(1, min(getattr(req, "limit", 10), 50))
        pool = min(60, max(n, 20))
        f = {
            "price_min": getattr(req, "price_min", None), "price_max": req.price_max,
            "year_min": req.year_min, "year_max": getattr(req, "year_max", None),
            "km_min": getattr(req, "km_min", None), "km_max": req.km_max,
            "fuel_types": req.fuel_types, "days_max": getattr(req, "days_max", None),
        }
        stats: dict = {}
        sources = _search_sources(req)
        kwargs = {"on_progress": on_progress} if on_progress else {}
        cands, errors = search_all(req.make, req.model, f=f, max_results=pool,
                                   sources=sources, stats=stats, run_timeout=SITE_TIMEOUT_S, **kwargs)
        counts = dict(Counter(c.source for c in cands))
        ranked, _med = rank_candidates(cands)
        # Doublons entre sites (meme voiture) retires par le classement.
        doublons = Counter(c.source for c in cands)
        doublons.subtract(Counter(c.source for c in ranked))
        ranked = ranked[:n]
        top = Counter(c.source for c in ranked)
        for s, st in stats.items():
            st["doublons"] = max(0, doublons.get(s, 0))
            st["dans_le_top"] = top.get(s, 0)
        for c in ranked:
            c.cout_pose_estime_eur = _cout_pose(c)
        return {"count": len(ranked), "candidates": [c.model_dump(exclude={"description"}) for c in ranked],
                "errors": errors, "counts": counts, "funnel": stats}
    except Exception as e:
        return {"count": 0, "candidates": [], "counts": {}, "funnel": {},
                "errors": {"erreur": str(e), "trace": traceback.format_exc()[-900:]}}


@app.post("/search")
def search_cars(req: CarSearchRequest):
    """Recherche en une seule requete (gardee pour compatibilite et pour les tests)."""
    return _run_search(req)


# --- Recherche en tache de fond -------------------------------------------------------------
# Le site lance la recherche (/search/start), recoit un numero tout de suite, puis demande
# l'avancement toutes les 3 s (/search/status/{id}). Plus de longue connexion ouverte que le
# reseau pourrait couper, et l'avancement par site est visible. Les recherches sont gardees en
# memoire : un redemarrage du serveur les efface (le site l'explique alors clairement).
_JOBS: dict[str, dict] = {}
_JOBS_LOCK = threading.Lock()
_JOB_TTL_S = 3600


def _purge_jobs() -> None:
    now = time.time()
    with _JOBS_LOCK:
        for jid in [j for j, v in _JOBS.items() if now - v["started"] > _JOB_TTL_S]:
            del _JOBS[jid]


@app.post("/search/start")
def search_start(req: CarSearchRequest):
    _purge_jobs()
    jid = uuid.uuid4().hex[:16]
    sources = _search_sources(req)
    job = {"state": "running", "started": time.time(), "finished": None,
           "progress": {s: {"etat": "en_cours"} for s in sources}, "result": None}
    with _JOBS_LOCK:
        _JOBS[jid] = job

    def progress(site: str, etat: str, detail) -> None:
        with _JOBS_LOCK:
            job["progress"][site] = ({"etat": etat, "annonces": detail} if etat == "termine"
                                     else {"etat": etat, "erreur": detail})

    def work() -> None:
        result = _run_search(req, on_progress=progress)
        with _JOBS_LOCK:
            job["result"] = result
            job["state"] = "done"
            job["finished"] = time.time()

    threading.Thread(target=work, daemon=True, name=f"search-{jid}").start()
    return {"job_id": jid, "sources": sources, "site_timeout_s": SITE_TIMEOUT_S}


@app.get("/search/status/{job_id}")
def search_status(job_id: str):
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail=(
                "Recherche introuvable : le serveur a probablement redemarre pendant la recherche."))
        end = job["finished"] or time.time()
        out = {"state": job["state"], "elapsed_s": round(end - job["started"]),
               "progress": {k: dict(v) for k, v in job["progress"].items()}}
        if job["state"] == "done":
            out["result"] = job["result"]
    return out


@app.post("/evaluate-url")
def evaluate_url(req: dict):
    """Route A : analyse d'UNE annonce a partir de son lien (modele 'apporte ton annonce')."""
    url = (req.get("url") or "").strip()
    src = _source_from_url(url)

    def echec(status: int, kind: str, detail: str):
        # Chaque echec est note dans le journal des incidents avant d'etre renvoye au site.
        log_incident(kind, url=url, source=src, status=status, detail=detail)
        return HTTPException(status_code=status, detail=detail)

    if not src:
        raise echec(400, "lien",
                    "Lien non reconnu (Leboncoin, La Centrale, AutoScout24, mobile.de ou Kleinanzeigen attendu).")
    try:
        # Une annonce, lue par l'acteur du site et ramenee au format commun.
        items = fetch_ad(src, url)
    except Exception as e:
        kind = "autre_annonce" if "autre annonce" in str(e) else "lecture"
        raise echec(502, kind, f"Recuperation impossible : {e}")
    if not items:
        raise echec(404, "lecture", "Annonce introuvable ou illisible depuis ce lien (supprimee, vendue ou page bloquee).")
    c = to_candidate(items[0])
    if c is None:
        raise echec(422, "incomplete", "Annonce incomplete (prix, km ou annee manquant).")
    # AutoScout24 (.com) : annonce francaise ou etrangere selon le pays du vendeur.
    c.source = refine_source(src, items[0])
    d = _posted_date(items[0], date.today())
    c.date_annonce = d.isoformat() if d else None
    c.cout_pose_estime_eur = _cout_pose(c)
    rank_candidates([c])                 # risques intrinseques (accident, CT, vendeur...)
    c.prix_marche_estime_eur = None      # estime ensuite par /market-value (appele par le site)
    c.ecart_marche_pct = None
    return {"candidate": c.model_dump()}


# Sites interroges pour les comparables : les deux qui filtrent marque et modele a la source
# (Kleinanzeigen demande un proxy residentiel, plus cher, pour un apport faible ici).
# Annonce francaise : comparables francais (Leboncoin, premier volume, et La Centrale).
_MARKET_SOURCES = {"de": ["autoscout24", "mobile_de"], "fr": ["leboncoin", "lacentrale"]}
_MARKET_PER_SITE = 20


@app.post("/market-value")
def market_value(req: dict):
    """Prix de marche estime d'une voiture a partir d'annonces comparables lues en direct.

    Corps : annee et km obligatoires ; marque et modele, ou a defaut le titre de l'annonce ;
    carburant, puissance_kw, prix_eur et url facultatifs (le prix sert a calculer l'ecart) ;
    marche (« fr » ou « de ») facultatif, sinon deduit du lien de l'annonce (Allemagne par defaut)."""
    try:
        annee = int(req.get("annee") or 0)
        km = int(req.get("km") or 0)
    except (TypeError, ValueError):
        annee, km = 0, 0
    if annee < 1980 or km < 0:
        raise HTTPException(status_code=422, detail="Annee et kilometrage necessaires.")
    make, model = req.get("marque") or req.get("make"), req.get("modele") or req.get("model")
    if not (make and model):
        gm, gmod = guess_make_model(req.get("titre"))
        make, model = make or gm, model or gmod
    if make and not model and req.get("modele_site"):
        # Modele tel que range par le site (Kleinanzeigen : « Weitere Golf », « 3er Reihe »).
        model = clean_site_model(req.get("modele_site"))
    if not (make and model):
        log_incident("prix", url=req.get("url"), source=_source_from_url(req.get("url") or ""), status=422,
                     detail=f"Marque ou modele non reconnus : {req.get('titre')!r}")
        raise HTTPException(status_code=422, detail="Marque ou modele non reconnus dans le titre de l'annonce.")

    f = {"year_min": annee - 2, "year_max": annee + 2, "km_max": int(km * 1.6 + 20000)}
    # Meme carburant des la recherche (filtre a la source sur La Centrale, apres lecture ailleurs).
    carbu = norm_fuel(req.get("carburant"))
    if carbu:
        f["fuel_types"] = [carbu]
    kw = int(req["puissance_kw"]) if req.get("puissance_kw") else None
    if kw and carbu not in ("hybride", "electrique"):
        # Puissance proche des la recherche (+/- 35 %) sur les sites qui la filtrent (mobile.de,
        # La Centrale) : plus de vrais comparables pour les versions rares (RS, GTI...).
        f["kw_min"], f["kw_max"] = int(kw * 0.65), int(kw * 1.35) + 1
    marche = req.get("marche")
    if marche not in _MARKET_SOURCES:
        marche = market_of(_source_from_url(req.get("url") or "") or req.get("source"))
    comps, errors = search_all(make, model, f=f, max_results=_MARKET_PER_SITE,
                               sources=_MARKET_SOURCES[marche], max_age_days=None)
    prix = float(req.get("prix_eur") or 0)
    target = Candidate(
        source="cible", url=req.get("url"), titre=req.get("titre"), prix_eur=prix or 1.0,
        km=km, annee=annee, carburant=carbu,
        puissance_kw=kw,
    )
    v = estimate_value(target, comps)
    base = {"marque": make, "modele": model, "lues": len(comps), "errors": errors, "marche": marche,
            "criteres": f"{make} {model}, {annee - 2} à {annee + 2}, jusqu'à {f['km_max']:,} km".replace(",", " ")}
    if v is None:
        log_incident("prix_absent", url=req.get("url"), source=_source_from_url(req.get("url") or ""), status=200,
                     detail=f"{base['criteres']} : {len(comps)} annonces lues, pas assez de comparables"
                            + (f" ; sites en erreur : {errors}" if errors else ""))
        return {**base, "estimate": None, "n": len({(c.annee, c.km, c.prix_eur) for c in comps}),
                "message": ("Pas assez d'annonces comparables en ligne (meme carburant, puissance proche, "
                            "annee et kilometrage voisins) pour estimer un prix fiable.")}
    ecart = round((prix - v.estimate) / v.estimate * 100, 1) if prix > 0 else None
    return {
        **base, "estimate": v.estimate, "low": v.low, "high": v.high, "n": v.n,
        "confidence": v.confidence, "method": v.method, "ecart_pct": ecart,
        "comparables": [
            {"titre": c.titre, "url": c.url, "source": c.source, "prix_eur": c.prix_eur,
             "km": c.km, "annee": c.annee, "carburant": c.carburant, "puissance_kw": c.puissance_kw}
            for c in v.comparables
        ],
    }


@app.get("/debug/raw")
def debug_raw(source: str = "kleinanzeigen", make: str = "BMW", model: str = "320"):
    """Diagnostic : renvoie les premiers items bruts d'une source, pour caler le mapping."""
    try:
        items = _post(_ACTORS[source], _payload(source, make, model, {}, 3))
        return {"count": len(items), "first_items": items[:2]}
    except Exception as e:
        return {"error": str(e)}


@app.post("/evaluate-from-url", response_model=EvaluationResponse)
def evaluate_from_url(req: EvaluateFromUrlRequest) -> EvaluationResponse:
    crit = SearchCriteria(marque=req.make, modele=req.model, annee=2020, km=0)
    ic = req.import_costs.model_dump() if req.import_costs else None
    try:
        data = apify_mobile.build_full_input(crit, target_url=req.url, import_costs=ic)
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Apify: {e}")
    if not data:
        raise HTTPException(status_code=404, detail="Annonce introuvable via Apify")
    try:
        evaluation, fiche = run(data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Moteur: {e}")
    eid = _repo.save(evaluation)
    return EvaluationResponse(id=eid, evaluation=evaluation, fiche=fiche)


@app.get("/evaluation/{evaluation_id}")
def get_evaluation(evaluation_id: str):
    ev = _repo.get(evaluation_id)
    if ev is None:
        raise HTTPException(status_code=404, detail="Evaluation introuvable")
    return ev
