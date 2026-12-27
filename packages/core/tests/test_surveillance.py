"""Surveillance : alertes, dedoublonnage, sonde d'un site (sans reseau)."""
import importlib.util
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("surveillance", ROOT / "scripts" / "surveillance.py")
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


@pytest.fixture
def envois(monkeypatch):
    out = []
    monkeypatch.setattr(sv.notify, "send", lambda title, msg, **k: out.append((title, msg, k.get("priority"))))
    return out


def test_quota_et_passages(monkeypatch):
    rep = {
        "/users/me/limits": {"data": {"current": {"monthlyUsageUsd": 41}, "limits": {"maxMonthlyUsageUsd": 50}}},
        "/actor-runs?desc=1&limit=200": {"data": {"items": [
            {"actId": "A1", "status": "FAILED", "startedAt": sv.datetime.now(sv.timezone.utc).isoformat()},
            {"actId": "A1", "status": "FAILED", "startedAt": sv.datetime.now(sv.timezone.utc).isoformat()},
            {"actId": "A1", "status": "SUCCEEDED", "startedAt": sv.datetime.now(sv.timezone.utc).isoformat()},
            {"actId": "A2", "status": "FAILED", "startedAt": "2020-01-01T00:00:00Z"},
        ]}},
    }
    monkeypatch.setattr(sv, "apify", lambda m, p, b=None: rep[p])
    al = {}
    assert "82 %" in sv.check_quota(al) and "quota" in al
    sv.check_passages(al, {"A1": sv.ss.LBC_DETAILS, "A2": sv.ss._ACTORS["lacentrale"]})
    assert list(k for k in al if k.startswith("passages")) == [f"passages:{sv.ss.LBC_DETAILS}"]


def _etat(monkeypatch):
    etat = {}
    monkeypatch.setattr(sv, "lire_etat", lambda sid: etat)
    monkeypatch.setattr(sv, "ecrire_etat", lambda sid, e: None)       # publier modifie l'etat en place
    monkeypatch.setattr(sv, "apify", lambda m, p, b=None: [])           # journal : pas de reseau
    return etat


def test_alerte_horaire_une_fois_puis_retablie(monkeypatch, envois):
    etat = _etat(monkeypatch)
    sv.publier("rapide", {"quota": "Quota a 85 %"}, ["r"], "x")
    sv.publier("rapide", {"quota": "Quota a 86 %"}, ["r"], "x")      # pas de 2e envoi avant 6 h
    assert len(envois) == 1 and "souci" in envois[0][0]
    assert "COMMENT REPARER" in envois[0][1] and "Billing" in envois[0][1]
    etat["quota"]["envoi"] = time.time() - 7 * 3600                   # 7 h plus tard : rappel
    sv.publier("rapide", {"quota": "Quota a 90 %"}, ["r"], "x")
    assert len(envois) == 2 and "(toujours)" in envois[1][1]
    sv.publier("rapide", {}, ["r"], "x")
    assert "retabli" in envois[-1][0] and "quota" not in etat


def test_rapport_du_matin_toujours_envoye(monkeypatch, envois):
    etat = _etat(monkeypatch)
    resume = ["Surveillance complet", "site en ligne", "Leboncoin : OK (5 annonces, lecture 3900 EUR)"]
    sv.publier("complet", {}, resume, "x")
    assert envois[-1][0] == "AutoVerdicts : tout fonctionne" and "Leboncoin : OK" in envois[-1][1]
    sv.publier("complet", {"lecture:mobile_de": "mobile.de : la lecture echoue"}, resume, "x")
    t, m, prio = envois[-1]
    assert "1 souci" in t and prio == "haute" and "Output" in m and "mobile.de : la lecture echoue" in m
    # Le mode horaire ne repete pas un souci du matin, et le rapport suivant dit qu'il est retabli.
    n = len(envois)
    sv.publier("rapide", {}, ["r"], "x")
    assert len(envois) == n and "lecture:mobile_de" in etat
    sv.publier("complet", {}, resume, "x")
    assert "Retabli" in envois[-1][1] and "lecture:mobile_de" not in etat


def test_diagnostic_de_lecture():
    c0 = SimpleNamespace(prix_eur=31990, km=45000, annee=2021)
    d = sv.diagnostic([{"price": 31990, "mileageKm": None, "title": "Golf GTI"}], c0)
    assert "mileageKm" in d and "31990 EUR, 45000 km, 2021" in d
    assert "pourtant lu" in sv.diagnostic([], c0) and sv.diagnostic([], None) == "Aucune annonce renvoyee."


def test_sonde_d_un_site(monkeypatch):
    bon = SimpleNamespace(url="https://www.leboncoin.fr/ad/voitures/1", prix_eur=9000)
    monkeypatch.setattr(sv.ss, "search_source", lambda *a, **k: [bon])
    monkeypatch.setattr(sv.ss, "fetch_ad", lambda src, url: [{"x": 1}])
    monkeypatch.setattr(sv.ss, "to_candidate", lambda it: SimpleNamespace(prix_eur=9000, km=1000, annee=2019))
    al = {}
    assert "OK" in sv.sonder_site("leboncoin", al) and not al
    monkeypatch.setattr(sv.ss, "fetch_ad", lambda src, url: [{"_lecteur": "service de secours"}])
    assert "lue par le service de secours" in sv.sonder_site("mobile_de", al)
    def ko(src, url):
        raise RuntimeError("Leboncoin n'a pas laisse lire cette annonce")
    monkeypatch.setattr(sv.ss, "fetch_ad", ko)
    sv.sonder_site("leboncoin", al)
    assert "lecture:leboncoin" in al and "leboncoin.fr/ad/voitures/1" in al["lecture:leboncoin"]
    monkeypatch.setattr(sv.ss, "search_source", lambda *a, **k: [])
    al = {}
    sv.sonder_site("lacentrale", al)
    assert "recherche:lacentrale" in al


def test_soucis_historises_dans_le_journal(monkeypatch, envois):
    _etat(monkeypatch)
    ecrits = {}

    def apify(m, p, b=None):
        if m == "GET":
            return [{"kind": "lecture", "at": "x"}]
        ecrits[p] = sv.json.loads(b)
    monkeypatch.setattr(sv, "apify", apify)
    sv.publier("complet", {"lecture:mobile_de": "mobile.de : lecture en echec"}, ["r"], "S")
    (cle, jour), = [(k, v) for k, v in ecrits.items() if "incidents-" in k]
    assert len(jour) == 2 and jour[1]["kind"] == "surveillance" and jour[1]["source"] == "mobile_de"
    assert "Comment reparer" in jour[1]["detail"]
