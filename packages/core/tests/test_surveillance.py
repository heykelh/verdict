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


def test_alerte_envoyee_une_fois_puis_retablie(monkeypatch, envois):
    etat = {}
    monkeypatch.setattr(sv, "lire_etat", lambda sid: etat)
    monkeypatch.setattr(sv, "ecrire_etat", lambda sid, e: etat.update(e) or [etat.pop(k) for k in list(etat) if k not in e])
    sv.publier("rapide", {"quota": "Quota a 85 %"}, ["r"], "x")
    sv.publier("rapide", {"quota": "Quota a 86 %"}, ["r"], "x")      # pas de 2e envoi avant 6 h
    assert len(envois) == 1 and "souci" in envois[0][0]
    etat["quota"]["envoi"] = time.time() - 7 * 3600                   # 7 h plus tard : rappel
    sv.publier("rapide", {"quota": "Quota a 90 %"}, ["r"], "x")
    assert len(envois) == 2 and "(toujours)" in envois[1][1]
    sv.publier("complet", {}, ["r"], "x")                             # l'autre mode ne le retablit pas
    assert "quota" in etat
    sv.publier("rapide", {}, ["r"], "x")
    assert "retabli" in envois[-1][0] and "quota" not in etat


def test_sonde_d_un_site(monkeypatch):
    bon = SimpleNamespace(url="https://www.leboncoin.fr/ad/voitures/1", prix_eur=9000)
    monkeypatch.setattr(sv.ss, "search_source", lambda *a, **k: [bon])
    monkeypatch.setattr(sv.ss, "fetch_ad", lambda src, url: [{"x": 1}])
    monkeypatch.setattr(sv.ss, "to_candidate", lambda it: SimpleNamespace(prix_eur=9000, km=1000, annee=2019))
    al = {}
    assert "OK" in sv.sonder_site("leboncoin", al) and not al
    def ko(src, url):
        raise RuntimeError("Leboncoin n'a pas laisse lire cette annonce")
    monkeypatch.setattr(sv.ss, "fetch_ad", ko)
    sv.sonder_site("leboncoin", al)
    assert "lecture:leboncoin" in al and "leboncoin.fr/ad/voitures/1" in al["lecture:leboncoin"]
    monkeypatch.setattr(sv.ss, "search_source", lambda *a, **k: [])
    al = {}
    sv.sonder_site("lacentrale", al)
    assert "recherche:lacentrale" in al
