import json
from pathlib import Path

from fastapi.testclient import TestClient

from verdict_api import main
from verdict_api.main import app
from verdict_core.market_types import Comparable

REPO_ROOT = Path(__file__).resolve().parents[3]
EX = json.loads((REPO_ROOT / "examples" / "bmw_320d_import.json").read_text(encoding="utf-8"))
client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_evaluate_320d():
    r = client.post("/evaluate", json=EX)
    assert r.status_code == 200
    body = r.json()
    v = body["evaluation"]["verdict"]
    assert v["decision"] == "Import interessant"
    assert v["arbitrage_import"]["marge_eur"] == 1382.3
    assert body["evaluation"]["tco"]["total_pose_fr_eur"] == 20517.7


def test_get_evaluation_roundtrip():
    eid = client.post("/evaluate", json=EX).json()["id"]
    r = client.get(f"/evaluation/{eid}")
    assert r.status_code == 200
    assert r.json()["identity"]["modele"] == "320d"


def test_404():
    assert client.get("/evaluation/inexistant").status_code == 404


def test_comparables(monkeypatch):
    fake = [Comparable(source="mobile_de", prix_eur=19000, km=100000, annee=2020)]
    monkeypatch.setattr(main, "gather", lambda crit, sources=None: fake)
    r = client.post("/comparables",
                    json={"marque": "bmw", "modele": "320d", "annee": 2020, "km": 100000})
    assert r.status_code == 200
    assert r.json()["count"] == 1


def test_evaluate_from_url(monkeypatch):
    monkeypatch.setattr(main.apify_mobile, "build_full_input",
                        lambda *a, **k: EX)
    r = client.post("/evaluate-from-url",
                    json={"url": "https://suchen.mobile.de/x", "make": "BMW", "model": "320"})
    assert r.status_code == 200
    assert r.json()["evaluation"]["verdict"]["decision"]


def test_evaluate_from_url_introuvable(monkeypatch):
    monkeypatch.setattr(main.apify_mobile, "build_full_input", lambda *a, **k: None)
    r = client.post("/evaluate-from-url",
                    json={"url": "x", "make": "BMW", "model": "320"})
    assert r.status_code == 404


def test_market_value(monkeypatch):
    from verdict_core.market_types import Candidate

    def fake_search_all(make, model, f=None, max_results=40, sources=None, stats=None, max_age_days=None, **kw):
        assert (make, model) == ("BMW", "X1")
        assert f["year_min"] == 2016 and f["year_max"] == 2020
        comps = [Candidate(source="autoscout24", prix_eur=18000 - 900 * (2018 - a) - 300 * i, annee=a,
                           km=60000 + 15000 * i, carburant="diesel", url=f"u{a}{i}")
                 for a in (2016, 2017, 2018, 2019, 2020) for i in range(3)]
        return comps, {}

    monkeypatch.setattr(main, "search_all", fake_search_all)
    r = client.post("/market-value", json={"titre": "BMW X1 sDrive18d", "annee": 2018, "km": 90000,
                                           "carburant": "diesel", "prix_eur": 15000})
    assert r.status_code == 200
    body = r.json()
    assert body["marque"] == "BMW" and body["n"] == 15
    assert 15000 < body["estimate"] < 19000
    assert body["low"] <= body["estimate"] <= body["high"]
    assert body["ecart_pct"] < 0 and len(body["comparables"]) == 6


def test_market_value_modele_inconnu():
    r = client.post("/market-value", json={"titre": "Super Auto", "annee": 2018, "km": 90000})
    assert r.status_code == 422


def test_evaluate_url_leboncoin_sans_import(monkeypatch):
    lbc = {"url": "https://www.leboncoin.fr/ad/voitures/1", "title": "Renault Clio IV TCe 90",
           "price": 7490, "mileageKm": 98000, "firstRegistration": "2014", "fuelType": "Essence",
           "powerKw": 66, "make": "Renault", "model": "Clio", "publishedAt": "2026-11-20 10:00:00"}
    vus = {}

    def fake_fetch(source, url):
        vus["source"] = source
        return [lbc]

    monkeypatch.setattr(main, "fetch_ad", fake_fetch)
    r = client.post("/evaluate-url", json={"url": lbc["url"]})
    assert r.status_code == 200 and vus["source"] == "leboncoin"
    c = r.json()["candidate"]
    assert c["source"] == "leboncoin"
    assert c["cout_pose_estime_eur"] == 7490          # deja en France : ni import ni malus


def test_sources_reconnues_par_lien():
    assert main._source_from_url("https://www.lacentrale.fr/auto-occasion-annonce-1.html") == "lacentrale"
    assert main._source_from_url("https://www.autoscout24.fr/offres/x") == "autoscout24_fr"
    assert main._source_from_url("https://www.autoscout24.de/angebote/x") == "autoscout24"
    assert main._source_from_url("https://example.com/x") is None


def test_market_value_annonce_francaise_compare_en_france(monkeypatch):
    vus = {}

    def fake_search_all(make, model, f=None, max_results=40, sources=None, stats=None, max_age_days=None, **kw):
        vus["sources"] = sources
        return [], {}

    monkeypatch.setattr(main, "search_all", fake_search_all)
    r = client.post("/market-value", json={"marque": "Renault", "modele": "Clio", "annee": 2014, "km": 98000,
                                           "url": "https://www.leboncoin.fr/ad/voitures/1"})
    assert r.status_code == 200 and r.json()["marche"] == "fr"
    assert vus["sources"] == ["leboncoin", "lacentrale"]


def test_search_marche_france(monkeypatch):
    vus = {}

    def fake_search_all(make, model, f=None, max_results=40, sources=None, stats=None, max_age_days=None, **kw):
        vus["sources"] = sources
        return [], {}

    monkeypatch.setattr(main, "search_all", fake_search_all)
    r = client.post("/search", json={"make": "Renault", "model": "Clio", "market": "fr"})
    assert r.status_code == 200
    assert vus["sources"] == ["leboncoin", "lacentrale", "autoscout24_fr"]


def test_recherche_en_tache_de_fond(monkeypatch):
    import time as _t
    from verdict_core.market_types import Candidate

    def fake_search_all(make, model, f=None, max_results=40, sources=None, stats=None,
                        max_age_days=None, on_progress=None, run_timeout=None, **kw):
        assert run_timeout == main.SITE_TIMEOUT_S
        out = [Candidate(source="leboncoin", url="https://x/1", titre="Renault Clio IV", prix_eur=7000,
                         km=90000, annee=2015, carburant="essence", puissance_kw=66)]
        if on_progress:
            on_progress("leboncoin", "termine", 1)
            on_progress("lacentrale", "erreur", "site trop lent")
        return out, {"lacentrale": "site trop lent"}

    monkeypatch.setattr(main, "search_all", fake_search_all)
    r = client.post("/search/start", json={"make": "Renault", "model": "Clio", "market": "fr"})
    assert r.status_code == 200
    jid = r.json()["job_id"]
    assert r.json()["sources"] == ["leboncoin", "lacentrale", "autoscout24_fr"]
    for _ in range(50):
        st = client.get(f"/search/status/{jid}").json()
        if st["state"] == "done":
            break
        _t.sleep(0.05)
    assert st["state"] == "done"
    assert st["progress"]["leboncoin"] == {"etat": "termine", "annonces": 1}
    assert st["progress"]["lacentrale"]["etat"] == "erreur"
    assert st["progress"]["autoscout24_fr"]["etat"] == "en_cours"   # n'a rien signale
    assert st["result"]["count"] == 1 and st["result"]["errors"] == {"lacentrale": "site trop lent"}


def test_recherche_inconnue_404():
    r = client.get("/search/status/inexistante")
    assert r.status_code == 404 and "redemarre" in r.json()["detail"]


def test_autoscout24_com_vendeur_francais(monkeypatch):
    item = {"url": "https://www.autoscout24.com/offers/peugeot-3008-diesel-white-946d4a59-d9ae-40d7-b986-ba8798c9fc7d",
            "id": "946d4a59-d9ae-40d7-b986-ba8798c9fc7d", "title": "Peugeot 3008 2.0 BlueHDi 150",
            "price": 12990, "mileageKm": 129900, "firstRegistration": "06/2018", "fuelType": None, "powerKw": 111,
            "make": "Peugeot", "model": "3008", "location": {"countryCode": "FR"}, "createdAt": "2026-12-05T12:00:00Z"}
    monkeypatch.setattr(main, "fetch_ad", lambda source, url: [item])
    c = client.post("/evaluate-url", json={"url": item["url"]}).json()["candidate"]
    assert c["source"] == "autoscout24_fr" and c["cout_pose_estime_eur"] == 12990
    assert c["carburant"] == "diesel"                      # deduit de « BlueHDi » et du lien


def test_incidents_notes_et_reserves_a_l_admin(monkeypatch):
    from verdict_api import incidents
    monkeypatch.setenv("VERDICT_INCIDENTS", "off")
    monkeypatch.setenv("VERDICT_ADMIN_TOKEN", "secret")
    incidents._recent.clear()
    client.post("/evaluate-url", json={"url": "https://example.com/x"})          # lien non reconnu
    def boom(source, url):
        raise RuntimeError("le site a renvoye une autre annonce (x) que celle demandee")
    monkeypatch.setattr(main, "fetch_ad", boom)
    client.post("/evaluate-url", json={"url": "https://www.leboncoin.fr/ad/voitures/1"})
    assert client.get("/incidents").status_code == 401
    r = client.get("/incidents", headers={"X-Admin-Token": "secret"}).json()
    kinds = [i["kind"] for i in r["incidents"]]
    assert kinds[:2] == ["autre_annonce", "lien"] and r["incidents"][0]["source"] == "leboncoin"
    ok = client.post("/incidents", headers={"X-Admin-Token": "secret"},
                     json={"kind": "affichage", "url": "u", "detail": "TypeError dans le bilan"})
    assert ok.status_code == 200
    assert client.get("/incidents", headers={"X-Admin-Token": "secret"}).json()["incidents"][0]["origin"] == "site"


def test_incident_notifie_sur_ntfy_sans_inonder(monkeypatch):
    from verdict_api import incidents
    envois = []
    monkeypatch.setenv("VERDICT_INCIDENTS", "on")
    monkeypatch.setenv("VERDICT_NTFY_TOPIC", "sujet-test")
    monkeypatch.setattr(incidents, "_enabled", lambda: False)          # pas d'ecriture chez Apify
    monkeypatch.setattr(incidents.notify, "send", lambda t, m, **k: envois.append((t, m)))
    monkeypatch.setattr(incidents.threading, "Thread",
                        lambda target, args, daemon: type("T", (), {"start": lambda s: target(*args)})())
    incidents._last_notif.clear()
    incidents.log_incident("lecture", source="leboncoin", status=502, detail="bloque", url="https://x/1")
    incidents.log_incident("lecture", source="leboncoin", status=502, detail="encore", url="https://x/2")
    incidents.log_incident("lien", source=None, status=400, detail="lien inconnu")   # erreur du visiteur
    incidents.log_incident("lecture", source="lacentrale", status=502, detail="autre site")
    assert [t for t, _ in envois] == ["AutoVerdicts : incident leboncoin", "AutoVerdicts : incident lacentrale"]
    assert "annonce illisible" in envois[0][1] and "https://x/1" in envois[0][1]
