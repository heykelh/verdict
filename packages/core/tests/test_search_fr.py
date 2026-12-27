"""Sites francais (Leboncoin, La Centrale, AutoScout24 France) : lecture, filtres, marche."""
from datetime import date, timedelta

from verdict_core.adapters.scrapers import search_sources as ss

RECENT = (date.today() - timedelta(days=2)).isoformat()

LBC = {  # format de l'acteur blackfalcondata/leboncoin-car-scraper
    "listingId": "3221718473", "url": "https://www.leboncoin.fr/ad/voitures/3221718473",
    "title": "Renault Clio IV 0.9 TCe 90 Zen", "price": 7490, "publishedAt": f"{RECENT} 15:53:45",
    "sellerType": "private", "imageUrls": ["https://img.leboncoin.fr/a.jpg"],
    "description": "Distribution par chaine, entretien Renault.",
    "vehicle": {"brand": "Renault", "model": "Clio", "version": "Clio IV 0.9 TCe 90", "mileageKm": 98000,
                "fuel": "Essence", "gearbox": "Manuelle", "year": 2014, "firstRegistrationDate": "08/2014",
                "dinPower": 90},
}
LC = {  # format de l'acteur memo23/lacentrale-scraper, mode carte
    "classifiedId": "87103513329", "url": "https://www.lacentrale.fr/auto-occasion-annonce-87103513329.html",
    "make": "RENAULT", "model": "CLIO", "version": "IV 1.5 DCI 90 BUSINESS EDC EURO6", "year": 2015,
    "mileage": 125000, "price": 9990, "gearbox": "MANUAL", "energy": "DIESEL",
    "goodDealBadge": "VERY_GOOD_DEAL", "customerType": "PRO", "photoUrl": "https://pictures.lacentrale.fr/x.jpg",
    "firstOnlineDate": RECENT,
}


def test_leboncoin_lu_au_format_commun():
    c = ss.to_candidate(ss.normalize("leboncoin", LBC))
    assert c.prix_eur == 7490 and c.km == 98000 and c.annee == 2014
    assert c.carburant == "essence" and c.puissance_kw == 66      # 90 ch DIN
    assert c.marque == "Renault" and c.modele == "Clio"
    assert c.seller_type == "private" and c.image.endswith("a.jpg")
    assert c.description.startswith("Distribution")


def test_la_centrale_lu_au_format_commun():
    c = ss.to_candidate(ss.normalize("lacentrale", LC))
    assert c.prix_eur == 9990 and c.km == 125000 and c.annee == 2015
    assert c.carburant == "diesel" and c.puissance_kw == 66      # « DCI 90 » lu dans la version
    assert c.seller_type == "dealer" and c.price_rating == "VERY_GOOD_PRICE"
    assert c.titre == "RENAULT CLIO IV 1.5 DCI 90 BUSINESS EDC EURO6"


def test_noms_de_modeles_francais():
    assert ss.fr_model("BMW", "320") == "Série 3"
    assert ss.fr_model("Mercedes-Benz", "A 180") == "Classe A"
    assert ss.fr_model("Mercedes-Benz", "GLC") == "GLC"
    assert ss.fr_model("Renault", "Clio") == "Clio"


def test_payloads_francais():
    lbc = ss._payload("leboncoin", "BMW", "320", {"price_max": 20000, "km_max": 150000}, 20)
    assert lbc["model"] == "BMW_Série 3" and lbc["priceMax"] == 20000 and lbc["mileageMax"] == 150000
    lc = ss._payload("lacentrale", "Mercedes-Benz", "A 180", {"fuel_types": ["diesel", "hybride"]}, 20)
    assert lc["make"] == "MERCEDES" and lc["model"] == "CLASSE A"
    assert lc["energies"] == ["DIESEL", "HYBRID", "PLUGIN_HYBRID"]
    as24 = ss._payload("autoscout24_fr", "Renault", "Clio", {}, 20)
    assert as24["countries"] == ["F"]
    assert ss._payload("autoscout24", "BMW", "320", {}, 20)["countries"] == ["D"]


def test_marches_et_recherche_par_defaut(monkeypatch):
    assert ss.market_of("leboncoin") == "fr" and ss.market_of("mobile_de") == "de"
    vus = []

    def fake_post(actor, payload, timeout=300):
        vus.append(actor)
        return []

    monkeypatch.setattr(ss, "_post", fake_post)
    ss.search_all("BMW", "320")                       # sans sites precises : Allemagne
    assert "blackfalcondata~leboncoin-car-scraper" not in vus


def test_recherche_france_filtre_le_modele(monkeypatch):
    autre = {**LBC, "url": "u2", "title": "Renault Captur", "vehicle": {**LBC["vehicle"], "model": "Captur"}}
    monkeypatch.setattr(ss, "_post", lambda actor, payload, timeout=300: [LBC, autre])
    stats: dict = {}
    cands, errors = ss.search_all("Renault", "Clio", sources=["leboncoin"], stats=stats)
    assert [c.url for c in cands] == [LBC["url"]] and errors == {}
    assert cands[0].source == "leboncoin" and cands[0].date_annonce == RECENT
    assert stats["leboncoin"]["hors_criteres"] == 1


def test_lecture_d_une_annonce_francaise(monkeypatch):
    sent = {}

    def fake_post(actor, payload, timeout=300):
        sent.update(actor=actor, payload=payload)
        return [LC]

    monkeypatch.setattr(ss, "_post", fake_post)
    items = ss.fetch_ad("lacentrale", LC["url"])
    assert sent["payload"]["scrapeDetailPages"] is True
    assert ss.to_candidate(items[0]).prix_eur == 9990


def test_avancement_et_delai_par_site(monkeypatch):
    vus, etapes = {}, []

    def fake_post(actor, payload, timeout=300, run_timeout=None):
        vus[actor] = run_timeout
        if "lacentrale" in actor:
            raise RuntimeError("site trop lent : pas de reponse en 200 s")
        return [LBC]

    monkeypatch.setattr(ss, "_post", fake_post)
    cands, errors = ss.search_all("Renault", "Clio", sources=["leboncoin", "lacentrale"],
                                  on_progress=lambda s, e, d: etapes.append((s, e)), run_timeout=180)
    assert len(cands) == 1 and "trop lent" in errors["lacentrale"]
    assert sorted(etapes) == [("lacentrale", "erreur"), ("leboncoin", "termine")]
    assert set(vus.values()) == {180}


def test_delai_transmis_a_apify(monkeypatch):
    vu = {}

    class FakeResp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"[]"

    def fake_urlopen(req, timeout=None):
        vu["url"], vu["timeout"] = req.full_url, timeout
        return FakeResp()

    monkeypatch.setattr(ss.settings, "apify_token", "t")
    monkeypatch.setattr(ss, "urlopen", fake_urlopen)
    assert ss._post("a~b", {}, run_timeout=180) == []
    assert vu["url"].endswith("&timeout=180") and vu["timeout"] == 200


def test_lecture_annonce_leboncoin_acteur_de_detail_puis_secours(monkeypatch):
    autre = {**LBC, "url": "https://www.leboncoin.fr/ad/voitures/3308547368", "listingId": "3308547368",
             "title": "Audi TT 3.2 V6"}
    detail = {"id": 3221718473, "url": LBC["url"], "subject": "Renault Clio IV 0.9 TCe 90", "price": [7490],
              "ownerType": "pro", "firstPublicationDate": RECENT + "T10:00:00Z",
              "attributes": [{"key": "brand", "value": "Renault"}, {"key": "model", "value": "Clio"},
                             {"key": "regdate", "value": "2014"}, {"key": "mileage", "value": "98000"},
                             {"key": "fuel", "value": "1", "value_label": "Essence"},
                             {"key": "horse_power_din", "value": "90"}]}
    appels = []

    def run(reponses):
        appels.clear()

        def fake_post(actor, payload, timeout=300):
            appels.append((actor, payload))
            return reponses[actor]
        monkeypatch.setattr(ss, "_post", fake_post)
        return ss.fetch_ad("leboncoin", LBC["url"])

    # 1. L'acteur de detail renvoie la bonne annonce : elle est lue (format detail).
    c = ss.to_candidate(run({ss.LBC_DETAILS: [detail]})[0])
    assert (c.prix_eur, c.km, c.annee, c.carburant, c.puissance_kw) == (7490, 98000, 2014, "essence", 66)
    assert appels[0] == (ss.LBC_DETAILS, {"urls": [LBC["url"]], "maxItems": 1})
    # 2. Il renvoie une autre annonce : secours par l'acteur de recherche, liens en texte simple.
    items = run({ss.LBC_DETAILS: [autre], ss._ACTORS["leboncoin"]: [LBC]})
    assert appels[1][1]["startUrls"] == [LBC["url"]] and ss.to_candidate(items[0]).prix_eur == 7490
    # 3. Les deux renvoient une autre annonce : erreur claire, jamais la mauvaise voiture.
    import pytest
    with pytest.raises(RuntimeError, match="autre annonce"):
        run({ss.LBC_DETAILS: [autre], ss._ACTORS["leboncoin"]: [autre]})
    # Trois essais (detail, recherche, detail), chacun decrit dans l'erreur.
    assert [x[0] for x in appels] == [ss.LBC_DETAILS, ss._ACTORS["leboncoin"], ss.LBC_DETAILS]
    # 4. Le detail echoue une fois puis lit la bonne annonce au 3e essai.
    etapes = iter([[], [], [detail]])
    monkeypatch.setattr(ss, "_post", lambda actor, payload, timeout=300: next(etapes))
    assert ss.to_candidate(ss.fetch_ad("leboncoin", LBC["url"])[0]).prix_eur == 7490
    # 5. Rien n'est renvoye : erreur claire, sans parler d'annonce retiree.
    monkeypatch.setattr(ss, "_post", lambda actor, payload, timeout=300: [])
    with pytest.raises(RuntimeError, match="n'a pas laisse lire"):
        ss.fetch_ad("leboncoin", LBC["url"])


def test_identifiants_d_annonce():
    assert ss.ad_id("leboncoin", "https://www.leboncoin.fr/ad/voitures/3318437914?utm=x") == "3318437914"
    assert ss.ad_id("lacentrale", "https://www.lacentrale.fr/auto-occasion-annonce-69120540343.html") == "69120540343"
    u = "https://www.autoscout24.com/offers/renault-clio-gasoline-black-975b7c76-059f-46bd-814f-4c05bd9b710f"
    assert ss.ad_id("autoscout24_fr", u) == "975b7c76-059f-46bd-814f-4c05bd9b710f"
    assert ss.ad_id("mobile_de", "https://suchen.mobile.de/fahrzeuge/details.html?id=412345678&lang=de") == "412345678"
    assert ss.ad_id("kleinanzeigen", "https://www.kleinanzeigen.de/s-anzeige/bmw-320d/3012345678-216-1234") == "3012345678"


def test_autoscout24_pays_du_vendeur():
    assert ss.refine_source("autoscout24", {"location": {"countryCode": "FR"}}) == "autoscout24_fr"
    assert ss.refine_source("autoscout24", {"location": {"countryCode": "DE"}}) == "autoscout24"
    assert ss.refine_source("autoscout24", {}) == "autoscout24"
    assert ss.refine_source("leboncoin", {"location": {"countryCode": "DE"}}) == "leboncoin"


def test_carburants_des_sites():
    for raw, attendu in [("Regular/Gasoline 91", "essence"), ("Super E10 95", "essence"), ("Electricity", "electrique"),
                         ("Electric/Gasoline", "hybride"), ("PLUGIN_HYBRID", "hybride"), ("1", "essence"),
                         ("Diesel", "diesel"), ("LPG", "gpl"), ("", None), (None, None)]:
        assert ss.norm_fuel(raw) == attendu, raw
    assert ss.fuel_from_text("Peugeot 3008 2.0 BlueHDi S&S 150") == "diesel"
    assert ss.fuel_from_text("https://www.autoscout24.com/offers/peugeot-208-hybrid-110-ch-electric-gasoline-black") == "hybride"
    assert ss.fuel_from_text("Renault Clio Phase 3 182CH", "https://x/renault-clio-182ch-gasoline-black") == "essence"


def test_la_centrale_mode_detail():
    item = {"classifiedId": "69120540343", "url": "https://www.lacentrale.fr/auto-occasion-annonce-69120540343.html",
            "title": "RENAULT CLIO IV RS phase 2", "make": "RENAULT", "model": "CLIO", "commercialModel": "CLIO 4 RS",
            "versionLabel": "IV (2) 1.6 TURBO 220 RS TROPHY EDC", "price": 18490, "mileage": 85493, "year": "2018",
            "energy": "ESSENCE", "powerDin": 220, "sellerType": "CONCESSIONNAIRE", "sellerIsPro": True,
            "displayedAgeDays": 3, "scrapedAt": "2026-12-05T14:57:01.742Z", "nbOfOwners": 3,
            "images": ["https://pictures.lacentrale.fr/a.jpg"], "co2Combined": 135, "weightKg": 1204}
    c = ss.to_candidate(ss.normalize("lacentrale", item))
    assert c.titre == "RENAULT CLIO 4 RS IV (2) 1.6 TURBO 220 RS TROPHY EDC"
    assert c.seller_type == "dealer" and c.puissance_kw == 162 and c.previous_owners == 3
    assert c.co2_gkm == 135 and c.masse_kg == 1204
    assert ss.normalize("lacentrale", item)["publishedAt"] == "2026-12-02"


def test_leboncoin_recherche_vide_reessayee(monkeypatch):
    appels = []

    def fake_post(actor, payload, timeout=300, run_timeout=None):
        appels.append(actor)
        return [] if len(appels) == 1 else [LBC]

    monkeypatch.setattr(ss, "_post", fake_post)
    cands, _ = ss.search_all("Renault", "Clio", sources=["leboncoin"], max_age_days=None)
    assert len(appels) == 2 and len(cands) == 1


def test_filtres_carburant_et_puissance_a_la_source():
    f = {"fuel_types": ["electrique"], "kw_min": 65, "kw_max": 136}
    assert ss._payload("autoscout24", "Opel", "Corsa", f, 20)["fuelType"] == "electric"
    assert ss._payload("mobile_de", "BMW", "320", f, 20)["searchParams"] == "pw=65:136&ft=ELECTRICITY"
    assert ss._payload("mobile_de", "BMW", "320", {"fuel_types": ["hybride"]}, 20)["searchParams"] == "ft=HYBRID&ft=HYBRID_DIESEL"
    lc = ss._payload("lacentrale", "Renault", "Clio", {"fuel_types": ["gpl"], "kw_min": 65, "kw_max": 136}, 20)
    assert "energies" not in lc and lc["powerDINMin"] == 88 and lc["powerDINMax"] == 185
    assert ss.norm_fuel("BIO_ESSENCE_GPL") == "gpl" and ss.fuel_from_text("Dacia Sandero 1.0 ECO-G 100") == "gpl"


def test_modele_du_site_nettoye():
    from verdict_core.vehicle_names import clean_site_model
    assert clean_site_model("Weitere Golf") == "Golf"
    assert clean_site_model("Weitere A-Klasse") == "A-Klasse"
    assert clean_site_model("3er Reihe") == "3er"
    assert clean_site_model(None) is None


def test_carte_grise_puissance_fiscale_et_mois_immat():
    # Leboncoin donne la puissance fiscale et le mois de 1re immatriculation ; La Centrale la puissance fiscale.
    lbc = {**LBC, "vehicle": {**LBC["vehicle"], "fiscalPower": 5}}
    c = ss.to_candidate(ss.normalize("leboncoin", lbc))
    assert c.cv_fiscaux == 5 and c.mois_immat == 8
    c = ss.to_candidate(ss.normalize("lacentrale", {**LC, "fiscalHorsePower": 4}))
    assert c.cv_fiscaux == 4 and c.mois_immat is None
    # Format mobile.de / AutoScout24 : « 2011-07-01 » ou « 06/2025 ».
    assert ss._month("2011-07-01") == 7 and ss._month("06/2025") == 6 and ss._month("2015") is None
    assert ss._cv("120") is None      # valeur aberrante ignoree


def test_mobile_de_acteur_de_secours_pour_un_lien(monkeypatch):
    url = "https://suchen.mobile.de/auto-inserat/volkswagen-golf-7-castrop-rauxel/62747315408256.html"
    secours = {"listingId": "82921153c4e6eaef495", "listingKey": "62747315408256", "canonicalUrl": url,
               "price": 9990, "mileageKm": 120000, "firstRegistration": "03/2016", "fuelType": "PETROL",
               "powerKw": 81, "imageUrls": ["https://img/1.jpg"]}
    appels = []

    def fake_post(actor, payload, timeout=300):
        appels.append(actor)
        return [] if actor == ss._ACTORS["mobile_de"] else [secours]
    monkeypatch.setattr(ss, "_post", fake_post)
    items = ss.fetch_ad("mobile_de", url)
    c = ss.to_candidate(items[0])
    assert (c.prix_eur, c.km, c.annee, c.puissance_kw) == (9990, 120000, 2016, 81)
    assert appels == [ss._ACTORS["mobile_de"], ss.MOBILE_DETAILS]
    assert items[0]["_lecteur"] == "service de secours"
    # L'acteur habituel suffit : un seul appel.
    appels.clear()
    monkeypatch.setattr(ss, "_post", lambda actor, payload, timeout=300: appels.append(actor) or [
        {"listingId": "62747315408256", "url": url, "price": 1, "mileageKm": 1, "firstRegistration": "2016"}])
    ss.fetch_ad("mobile_de", url)
    assert appels == [ss._ACTORS["mobile_de"]]


def test_mobile_de_secours_si_l_acteur_habituel_echoue(monkeypatch):
    url = "https://suchen.mobile.de/auto-inserat/vw-golf/62747315408256.html"
    secours = {"listingKey": "62747315408256", "canonicalUrl": url, "price": 9990, "mileageKm": 120000,
               "firstRegistration": "03/2016", "make": "Volkswagen", "model": "Golf"}
    appels = []

    def fake_post(actor, payload, timeout=300, run_timeout=None):
        appels.append(actor)
        if actor == ss._ACTORS["mobile_de"]:
            raise RuntimeError("topapi~mobile-de-listings-scraper HTTP 400 : run-failed")
        return [secours]
    monkeypatch.setattr(ss, "_post", fake_post)
    monkeypatch.setattr(ss.replay, "search", lambda source, make, model, live, f, payload: live())
    # Lecture d'une annonce : l'echec de l'acteur habituel n'arrete plus l'analyse.
    assert ss.to_candidate(ss.fetch_ad("mobile_de", url)[0]).prix_eur == 9990
    # Recherche : secours avec marque et modele, et l'entonnoir dit qui a cherche.
    st = {}
    out = ss.search_source("mobile_de", "Volkswagen", "Golf", {}, max_results=5, stats=st, max_age_days=None)
    assert len(out) == 1 and st["mobile_de"]["lecteur"] == "service de secours"
    assert appels.count(ss.MOBILE_DETAILS) == 2
