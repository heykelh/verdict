"""Corpus enregistre : record paie une fois, replay ne touche jamais Apify."""
import pytest

from verdict_core.adapters.scrapers import replay
from verdict_core.adapters.scrapers import search_sources as ss

AD = {"url": "https://www.leboncoin.fr/ad/voitures/1", "title": "Renault Clio", "price": 7490,
      "publishedAt": "2026-12-01 10:00:00",
      "vehicle": {"brand": "Renault", "model": "Clio", "mileageKm": 98000, "fuel": "Essence", "year": 2014}}


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    monkeypatch.setenv("VERDICT_FIXTURES_DIR", str(tmp_path))
    return tmp_path


def test_lien_nettoye_meme_cle():
    a = replay.ad_key("https://www.leboncoin.fr/ad/voitures/1?utm_source=app#photos")
    b = replay.ad_key("https://leboncoin.fr/ad/voitures/1/")
    assert a == b


def test_record_puis_replay_sans_apify(corpus, monkeypatch):
    appels = []

    def fake_post(actor, payload, timeout=300, run_timeout=None):
        appels.append(actor)
        return [AD]

    monkeypatch.setattr(ss, "_post", fake_post)
    monkeypatch.setenv("VERDICT_APIFY_MODE", "record")
    assert ss.fetch_ad("leboncoin", AD["url"])[0]["price"] == 7490
    assert ss.fetch_ad("leboncoin", AD["url"] + "?xtor=1")[0]["price"] == 7490   # deja enregistree
    assert len(appels) == 1
    assert (corpus / "leboncoin" / "ads").exists()

    monkeypatch.setenv("VERDICT_APIFY_MODE", "replay")
    monkeypatch.setattr(ss, "_post", lambda *a, **k: pytest.fail("Apify appele en mode replay"))
    assert ss.to_candidate(ss.fetch_ad("leboncoin", AD["url"])[0]).km == 98000
    assert [x["source"] for x in replay.corpus_ads()] == ["leboncoin"]


def test_replay_absent(corpus, monkeypatch):
    monkeypatch.setenv("VERDICT_APIFY_MODE", "replay")
    with pytest.raises(replay.NotInCorpus):
        ss.fetch_ad("lacentrale", "https://www.lacentrale.fr/auto-occasion-annonce-9.html")
    cands, errors = ss.search_all("Renault", "Clio", sources=["leboncoin"])   # recherche absente : vide
    assert cands == [] and errors == {}


def test_recherche_enregistree_puis_rejouee(corpus, monkeypatch):
    monkeypatch.setenv("VERDICT_APIFY_MODE", "record")
    monkeypatch.setattr(ss, "_post", lambda actor, payload, timeout=300, run_timeout=None: [AD])
    assert len(ss.search_all("Renault", "Clio", sources=["leboncoin"], max_age_days=None)[0]) == 1
    monkeypatch.setenv("VERDICT_APIFY_MODE", "replay")
    monkeypatch.setattr(ss, "_post", lambda *a, **k: pytest.fail("Apify appele"))
    assert len(ss.search_all("Renault", "Clio", sources=["leboncoin"], max_age_days=None)[0]) == 1


def test_production_par_defaut_n_ecrit_rien(corpus, monkeypatch):
    monkeypatch.delenv("VERDICT_APIFY_MODE", raising=False)
    monkeypatch.setattr(ss, "_post", lambda *a, **k: [AD])
    ss.fetch_ad("leboncoin", AD["url"])
    assert replay.mode() == "live" and not any(corpus.iterdir())


def test_cle_change_si_la_facon_d_interroger_change():
    a = replay.search_key("Opel", "Corsa", {"fuel_types": ["electrique"]}, {"make": "Opel", "model": "Corsa"})
    b = replay.search_key("Opel", "Corsa", {"fuel_types": ["electrique"]},
                          {"make": "Opel", "model": "Corsa", "fuelType": "electric"})
    c = replay.search_key("Opel", "Corsa", {}, {"make": "Opel", "model": "Corsa",
                                                "proxyConfiguration": {"useApifyProxy": True}})
    assert a != b and a == c and a.startswith("opel__corsa__")
