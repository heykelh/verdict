"""Recherche multi-sites via Apify, en parallele, sur deux marches :
 - Allemagne : mobile.de, AutoScout24 (.de), Kleinanzeigen ;
 - France (depuis le 23/11/2026) : Leboncoin, La Centrale, AutoScout24 (.fr).
Filtres min/max (prix, annee, km), fraicheur, carburants. Mapping commun gerant le
camelCase (mobile.de, AutoScout24), le snake_case (Kleinanzeigen) et les formats
francais (Leboncoin : objet `vehicle`, La Centrale : `energy`, `customerType`...)."""
from __future__ import annotations

import json
import re
import socket
import unicodedata

from . import replay
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ...config import settings
from ...market_types import Candidate

# Acteur officiel Apify « Cheerio Scraper » : lit les pages Kleinanzeigen avec notre propre extraction.
_CHEERIO = "apify~cheerio-scraper"

_ACTORS = {
    "mobile_de": "topapi~mobile-de-listings-scraper",
    "autoscout24": "crawloop~autoscout24-scraper",
    # L'acteur tiers « benthepythondev~kleinanzeigen-autos-scraper » plantait a chaque recherche
    # (« The main function of the Actor threw an exception ») : remplace le 05/11/2026.
    "kleinanzeigen": _CHEERIO,
    # France. Choix du 23/11/2026 : Leboncoin (premier site d'annonces auto en France, particuliers
    # et pros), La Centrale (reference des professionnels), AutoScout24 France (meme acteur que l'Allemagne).
    "leboncoin": "blackfalcondata~leboncoin-car-scraper",          # recherches
    "lacentrale": "memo23~lacentrale-scraper",
    "autoscout24_fr": "crawloop~autoscout24-scraper",
}

# Sites par marche. Sans precision, une recherche porte sur l'Allemagne (comportement historique).
MARKETS = {
    "de": ["mobile_de", "autoscout24", "kleinanzeigen"],
    "fr": ["leboncoin", "lacentrale", "autoscout24_fr"],
}
FR_SOURCES = frozenset(MARKETS["fr"])

# Lecture d'UNE annonce Leboncoin depuis son lien : acteur dedie (l'acteur de recherche renvoyait
# une autre annonce que celle demandee, constate le 05/12/2026 sur le corpus du banc d'essai).
LBC_DETAILS = "silentflow~leboncoin-details-scraper-ppr"

# Lecture d'UNE annonce mobile.de en secours : l'acteur de recherche (topapi) ne renvoie plus rien
# pour un lien d'annonce depuis le 21/12/2026 (constate par la surveillance). Celui-ci accepte
# explicitement un lien d'annonce (« details.html?id=… » ou « /auto-inserat/… »).
MOBILE_DETAILS = "blackfalcondata~mobile-de-scraper"


# --- Identifiant d'annonce dans un lien : verifier que l'annonce lue est bien celle demandee ---
_AD_ID = {
    "leboncoin": r"/(\d{6,})(?:\.htm)?/?(?:[?#]|$)",
    "lacentrale": r"annonce-(\d{6,})",
    "autoscout24": r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})",
    "mobile_de": r"(?:[?&]id=|/)(\d{6,})(?:\.html|[&#]|$)",
    "kleinanzeigen": r"/(\d{6,})-\d+-\d+",
}


def ad_id(source: str, url: str | None) -> str | None:
    """Identifiant de l'annonce dans son lien (None si introuvable)."""
    if not url:
        return None
    pat = _AD_ID.get("autoscout24" if source.startswith("autoscout24") else source)
    m = re.search(pat, str(url), re.I) if pat else None
    return m.group(1).lower() if m else None


def _item_ids(source: str, item: dict) -> set[str]:
    ids = {str(item.get(k)).lower() for k in ("listingId", "classifiedId", "id", "list_id", "adId")
           if item.get(k) not in (None, "")}
    for k in ("url", "inputUrl", "link"):
        i = ad_id(source, item.get(k))
        if i:
            ids.add(i)
    return ids


def same_ad(source: str, url: str, items: list) -> list:
    """Garde les annonces dont l'identifiant correspond au lien demande. Une annonce sans
    identifiant lisible est gardee (on ne peut pas verifier) ; une annonce DIFFERENTE est ecartee."""
    want = ad_id(source, url)
    if not want:
        return items
    out = []
    for it in items:
        if not isinstance(it, dict):
            continue
        ids = _item_ids(source, it)
        if not ids or want in ids:
            out.append(it)
    return out


def refine_source(source: str, item: dict) -> str:
    """AutoScout24 sert les annonces de tous les pays sur autoscout24.com : le pays du vendeur
    decide si l'annonce est francaise (pas d'import) ou etrangere (import)."""
    if not source.startswith("autoscout24") or not isinstance(item, dict):
        return source
    loc = item.get("location") if isinstance(item.get("location"), dict) else {}
    cc = str(loc.get("countryCode") or item.get("countryCode") or item.get("country") or "").upper()
    if cc in ("FR", "F", "FRA", "FRANCE"):
        return "autoscout24_fr"
    if cc:
        return "autoscout24"
    return source


def market_of(source: str | None) -> str:
    """Marche d'une source : « fr » pour les sites francais, « de » sinon."""
    return "fr" if source in FR_SOURCES else "de"

# Au-dela, une annonce est ecartee : une bonne affaire ne reste pas en ligne un mois.
MAX_AGE_DAYS = 30
# Kleinanzeigen : certaines annonces sont ecartees apres coup (modele absent du titre,
# champs manquants) ; on lui demande un peu plus d'annonces pour compenser.
KLEIN_BOOST = 1.2
_KLEIN_BASE = "https://www.kleinanzeigen.de"
# Kleinanzeigen bloque les adresses de centres de donnees : proxy residentiel allemand obligatoire.
_PROXY_DE = {"useApifyProxy": True, "apifyProxyGroups": ["RESIDENTIAL"], "apifyProxyCountry": "DE"}
# Kleinanzeigen : une seule fonction de page pour les deux cas.
#  - page de RESULTATS de recherche (userData.type = "search") : on met en file les annonces trouvees ;
#  - page d'ANNONCE : on extrait prix, km, annee, carburant, puissance, CT, etat, date, vendeur.
# Structure de la page verifiee le 05/11/2026 : <li>Libelle<span>Valeur</span></li> dans #viewad-details.
_KLEIN_PAGE_FUNCTION = r"""
async function pageFunction(context) {
  const { $, request, enqueueRequest } = context;
  const clean = (t) => (t || '').replace(/\s+/g, ' ').trim();
  const txt = (sel) => clean($(sel).first().text());
  const ud = request.userData || {};

  if (ud.type === 'search') {
    const links = [];
    $('[data-adid]').each((i, el) => {
      const h = $(el).attr('data-href') || $(el).find('a[href*="/s-anzeige/"]').first().attr('href');
      if (h && h.includes('/s-anzeige/')) links.push(h.split('?')[0]);
    });
    const uniq = [...new Set(links)].slice(0, ud.max || 25);
    for (const h of uniq) {
      await enqueueRequest({ url: new URL(h, 'https://www.kleinanzeigen.de').href, userData: { type: 'ad' } });
    }
    return { page: 'search', url: request.url, found: uniq.length };
  }

  const attributes = {};
  $('#viewad-details li').each((i, li) => {
    const v = clean($(li).find('span').last().text());
    const full = clean($(li).text());
    const k = clean(v && full.endsWith(v) ? full.slice(0, full.length - v.length) : $(li).children().first().text());
    if (k && k !== v) attributes[k] = v;
  });
  const contact = clean($('#viewad-contact').text() + ' ' + $('#viewad-profile-box').text());
  const leistungKey = Object.keys(attributes).find((k) => /^leistung/i.test(k));
  const ps = parseInt(((leistungKey && attributes[leistungKey]) || '').replace(/[^0-9]/g, ''), 10);
  return {
    url: request.loadedUrl || request.url,
    title: txt('#viewad-title'),
    price: txt('#viewad-price'),
    posted_date: (txt('#viewad-extra-info').match(/\d{2}\.\d{2}\.\d{4}/) || [])[0] || txt('#viewad-extra-info'),
    location: txt('#viewad-locality'),
    image_url: $('meta[property="og:image"]').attr('content') || $('#viewad-image').attr('src') || null,
    seller_type: /gewerblich|händler|haendler/i.test(contact) ? 'dealer' : (/privat/i.test(contact) ? 'private' : null),
    seller_active_since: (contact.match(/Aktiv seit\s*([0-9.]+)/i) || [])[1] || null,
    powerKw: isNaN(ps) ? null : Math.round(ps * 0.7355),
    attributes,
    description: txt('#viewad-description-text').slice(0, 2000),
  };
}
"""
_KLEIN_PER_PAGE = 25        # annonces par page de resultats Kleinanzeigen (27 avec les annonces mises en avant)


def _cheerio_payload(start_urls: list[dict], max_requests: int) -> dict:
    return {
        "startUrls": start_urls,
        "pageFunction": _KLEIN_PAGE_FUNCTION,
        "proxyConfiguration": _PROXY_DE,
        "maxRequestsPerCrawl": max_requests,
        "maxRequestRetries": 2,
        "maxConcurrency": 5,
    }


_FUEL = {"diesel": "diesel", "benzin": "essence", "petrol": "essence", "gasoline": "essence",
         "essence": "essence", "super": "essence",
         "elektro": "electrique", "electric": "electrique", "electrique": "electrique",
         "électrique": "electrique",
         "hybrid": "hybride", "hybride": "hybride", "plugin_hybrid": "hybride",
         "hybride rechargeable": "hybride", "lpg": "gpl", "gpl": "gpl"}

def norm_fuel(raw) -> str | None:
    """Carburant ramene a : essence, diesel, hybride, electrique, gpl, gnv (ou None).
    Tolere les libelles des sites : « Regular/Gasoline 91 », « Super E10 95 », « Electric/Gasoline »,
    « PLUGIN_HYBRID », codes Leboncoin (1 essence, 2 diesel, 3 GPL, 4 electrique, 6 hybride)."""
    if raw is None:
        return None
    t = str(raw).strip().lower()
    if not t:
        return None
    if t in _FUEL:
        return _FUEL[t]
    codes = {"1": "essence", "2": "diesel", "3": "gpl", "4": "electrique", "6": "hybride"}
    if t in codes:
        return codes[t]
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    elec = any(w in t for w in ("electric", "elektro", "electri", "strom"))
    therm = any(w in t for w in ("gasoline", "benzin", "petrol", "essence", "super", "diesel", "regular"))
    if "hybri" in t or (elec and therm):
        return "hybride"
    if "diesel" in t or "gazole" in t:
        return "diesel"
    if elec:
        return "electrique"
    if any(w in t for w in ("lpg", "gpl", "autogas")):
        return "gpl"
    if any(w in t for w in ("cng", "gnv", "erdgas", "natural gas")):
        return "gnv"
    if therm or "sp9" in t or "e10" in t:
        return "essence"
    return None


# Indices de carburant dans un titre ou un lien d'annonce, quand le site ne le donne pas.
_FUEL_HINTS = [
    ("gpl", r"\b(?:eco-?g|gpl|lpg|autogas|bifuel|bi-fuel)\b"),
    ("hybride", r"\b(?:hybrid|hybride|e-tech|hev|phev|mhev|plug-in)\b|electric-gasoline|electric-diesel"),
    ("electrique", r"\b(?:electrique|elektro|electric|ev|e-208|e-2008|e-3008|e-c4|zoe|kwh)\b"),
    ("diesel", r"\b(?:diesel|dci|blue ?dci|hdi|bluehdi|e-hdi|tdi|cdi|crdi|multijet|jtd|tdci|ecoblue|d4d|\d{3}d)\b"),
    ("essence", r"\b(?:essence|gasoline|benzin|tce|sce|puretech|vti|thp|tsi|tfsi|mpi|ecoboost|gdi|t-gdi)\b"),
]


def fuel_from_text(*texts) -> str | None:
    t = " ".join(str(x) for x in texts if x).lower()
    t = unicodedata.normalize("NFD", t)
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    for fuel, pat in _FUEL_HINTS:
        if re.search(pat, t):
            return fuel
    return None


# Puissance en chevaux dans un libelle de version francais : « 1.5 DCI 90 », « PURETECH 130 », « 110 ch ».
_CH_RE = re.compile(
    r"\b(?:tce|dci|blue ?dci|puretech|bluehdi|e-?hdi|hdi|tdi|tsi|tfsi|vti|thp|ecoblue|ecoboost|"
    r"crdi|multijet|cdi|sce|gdi|t-?gdi|dig-?t|mpi|kw)\s*(\d{2,3})\b|\b(\d{2,3})\s*(?:ch|cv|hp)\b",
    re.I)


def _ch_from_text(*texts) -> int | None:
    for t in texts:
        if not t:
            continue
        m = _CH_RE.search(str(t))
        if m:
            n = int(m.group(1) or m.group(2))
            if 40 <= n <= 700:
                return n
    return None


def _cv(v) -> int | None:
    """Puissance fiscale plausible (1 a 80 CV), sinon rien."""
    n = _num(v)
    return n if n and 1 <= n <= 80 else None


def _kw(ch) -> int | None:
    return round(ch * 0.7355) if ch else None


def _norm_leboncoin(item: dict) -> dict:
    """Annonce Leboncoin (acteur blackfalcondata) -> champs compris par to_candidate."""
    v = item.get("vehicle") if isinstance(item.get("vehicle"), dict) else {}
    imgs = item.get("imageUrls") or item.get("largeUrls") or []
    ch = _num(v.get("dinPower")) or _ch_from_text(v.get("version"), item.get("title"))
    st = str(item.get("sellerType") or "").lower()
    return {
        "url": item.get("url"), "title": item.get("title"),
        "price": item.get("price"), "mileageKm": v.get("mileageKm"),
        "firstRegistration": v.get("firstRegistrationDate") or v.get("year"),
        "fuelType": v.get("fuel"), "powerKw": _kw(ch),
        "fiscalPower": v.get("fiscalPower"),
        "make": v.get("brand"), "model": v.get("model"),
        "sellerType": "dealer" if st in ("pro", "professional", "dealer") else ("private" if st else None),
        "image": imgs[0] if isinstance(imgs, list) and imgs else None,
        "publishedAt": item.get("publishedAt") or item.get("indexDate"),
        "description": item.get("description"),
    }


_LC_BADGE = {  # badge prix La Centrale -> echelle commune (affiche pour information seulement)
    "VERY_GOOD_DEAL": "VERY_GOOD_PRICE", "GOOD_DEAL": "GOOD_PRICE", "FAIR_DEAL": "FAIR_PRICE",
    "EQUITABLE_DEAL": "FAIR_PRICE", "BAD_DEAL": "HIGH_PRICE", "VERY_BAD_DEAL": "VERY_HIGH_PRICE",
}


def _norm_lacentrale(item: dict) -> dict:
    """Annonce La Centrale (acteur memo23, mode carte ou detail) -> champs compris par to_candidate."""
    # Titre complet (marque, modele commercial, version) : le titre seul du mode detail
    # (« PEUGEOT E-3008 III ») ne dit rien de la motorisation.
    version = item.get("versionLabel") or item.get("version")
    modele_com = item.get("commercialModel") or item.get("commercialName") or item.get("model")
    titre = " ".join(str(x) for x in (item.get("make"), modele_com, version) if x) or item.get("title")
    ch = _num(item.get("powerDin")) or _ch_from_text(version, item.get("motorization"), titre)
    ct = str(item.get("customerType") or item.get("sellerType") or "").upper()
    if item.get("sellerIsPro") is True or ct.startswith(("PRO", "CONCESSION", "CENTRE", "AGENT", "GARAGE", "MANDATAIRE")):
        vendeur = "dealer"
    elif item.get("sellerIsPro") is False or ct.startswith(("PART", "PRIV")):
        vendeur = "private"
    else:
        vendeur = None
    # Date de mise en ligne : donnee en mode carte ; en mode detail, deduite de l'age affiche.
    publie = item.get("firstOnlineDate")
    if not publie and item.get("displayedAgeDays") is not None:
        try:
            base = date.fromisoformat(str(item.get("scrapedAt") or date.today().isoformat())[:10])
            publie = (base - timedelta(days=int(item["displayedAgeDays"]))).isoformat()
        except (TypeError, ValueError):
            publie = None
    imgs = item.get("images")
    img = item.get("photoUrl") or (imgs[0] if isinstance(imgs, list) and imgs and isinstance(imgs[0], str) else None)
    owners = item.get("nbOfOwners")
    return {
        "url": item.get("url"), "title": titre, "price": item.get("priceCurrent") or item.get("price"),
        "mileageKm": item.get("mileage"), "firstRegistration": item.get("year"),
        "fuelType": item.get("energy"), "powerKw": _kw(ch),
        "make": item.get("make"), "model": item.get("model"),
        "sellerType": vendeur,
        "image": img, "publishedAt": publie,
        "co2": item.get("co2Combined"), "weightKg": item.get("weightKg"),
        "fiscalPower": item.get("fiscalHorsePower") or item.get("fiscalPower"),
        "firstRegistrationDate": item.get("firstRegistrationDate") or item.get("releaseDate"),
        "priceRating": _LC_BADGE.get(str(item.get("goodDealBadge") or "").upper()),
        "previousOwners": owners if owners not in (None, "") else (1 if item.get("firstHand") is True else None),
        "description": item.get("description"),
    }


def _norm_leboncoin_details(item: dict) -> dict:
    """Annonce Leboncoin lue par l'acteur de detail (attributs natifs du site, en liste ou en dict)."""
    raw = item.get("attributes")
    attrs: dict = {}
    if isinstance(raw, dict):
        attrs = {str(k): v for k, v in raw.items()}
    elif isinstance(raw, list):
        for a in raw:
            if isinstance(a, dict) and a.get("key"):
                attrs[str(a["key"])] = a.get("value_label") or a.get("valueLabel") or a.get("value")

    def at(*keys):
        for k in keys:
            v = attrs.get(k)
            if v not in (None, ""):
                return v
        return None

    prix = item.get("price")
    if isinstance(prix, list):
        prix = prix[0] if prix else None
    imgs = item.get("images") or item.get("imageUrls") or []
    if isinstance(imgs, dict):
        imgs = imgs.get("urls_large") or imgs.get("urls") or []
    img = imgs[0] if isinstance(imgs, list) and imgs else None
    if isinstance(img, dict):
        img = img.get("url") or img.get("large")
    ch = _num(at("horse_power_din", "horsepower_din")) or _ch_from_text(at("u_car_version"), item.get("title"))
    owner = str(item.get("ownerType") or item.get("owner_type") or (item.get("owner") or {}).get("type") or "").lower()
    return {
        "url": item.get("url"), "title": item.get("title") or item.get("subject"),
        "price": prix, "mileageKm": at("mileage"),
        "firstRegistration": at("issuance_date", "regdate"),
        "fuelType": at("fuel"), "powerKw": _kw(ch),
        "fiscalPower": at("horsepower"),
        "make": at("brand", "u_car_brand"), "model": at("model", "u_car_model"),
        "version": at("u_car_version"),
        "sellerType": "dealer" if owner in ("pro", "professional", "dealer") else ("private" if owner else None),
        "image": img,
        "publishedAt": item.get("firstPublicationDate") or item.get("first_publication_date") or item.get("indexDate"),
        "description": item.get("description") or item.get("body"),
        "id": item.get("id") or item.get("list_id"),
    }


def normalize(source: str, item: dict) -> dict:
    """Ramene une annonce brute au format commun. Sans effet pour les sites allemands."""
    if not isinstance(item, dict):
        return item
    if source == "leboncoin":
        if "vehicle" not in item and ("attributes" in item or "subject" in item):
            return _norm_leboncoin_details(item)
        return _norm_leboncoin(item)
    if source == "lacentrale":
        return _norm_lacentrale(item)
    return item

# Date de publication de l'annonce : noms de champs connus, du plus fiable au plus vague.
_DATE_KEYS = ("createdAt", "created_at", "creationDate", "creation_date", "createdDate",
              "createdTimestamp", "creationTime", "publishedAt", "published_at",
              "publicationDate", "publishDate", "datePublished", "postedAt", "posted_at",
              "postedDate", "posted_date", "postedOn", "datePosted", "onlineSince",
              "online_since", "listedAt", "listingDate", "listing_date", "insertedAt",
              "insertionDate", "adCreationDate", "startDate", "firstSeen", "firstSeenAt",
              "date")
# Mots qui signalent une date de publication dans un nom de champ inconnu...
_DATE_HINTS = ("creat", "publi", "posted", "online", "listed", "inserted", "firstseen")
# ...et ceux qui signalent une autre date (immatriculation, contrôle technique, mise à jour).
_DATE_EXCLUDE = ("registration", "erstzulassung", "zulassung", "hu", "tuv", "tüv",
                 "inspection", "valid", "update", "modif", "change", "build", "production",
                 "expire", "end")
# Champs imbriqués où certains acteurs rangent la date.
_NESTED = ("meta", "metadata", "listing", "ad", "details", "data")


def _num(v):
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return int(v)
    d = re.sub(r"[^\d]", "", str(v))
    return int(d) if d else None


def _month(v):
    """Mois de 1re immatriculation : « 03/2023 », « 2023-03 », « 2011-07-01 »."""
    if v is None:
        return None
    s = str(v)
    m = re.match(r"^\s*(\d{1,2})[/.-]((?:19|20)\d{2})", s) or None
    if m:
        mo = int(m.group(1))
    else:
        m = re.match(r"^\s*(?:19|20)\d{2}[-/](\d{1,2})", s)
        mo = int(m.group(1)) if m else None
    return mo if mo and 1 <= mo <= 12 else None


def _year(v):
    if v is None:
        return None
    m = re.search(r"(19|20)\d{2}", str(v))
    return int(m.group(0)) if m else None


def _first(item: dict, *keys):
    for k in keys:
        if k in item and item[k] not in (None, ""):
            return item[k]
    return None


def _text(v) -> str | None:
    """Texte simple, ou le nom d'un objet {"name": ...} ; None sinon."""
    if isinstance(v, dict):
        v = v.get("name") or v.get("label") or v.get("value")
    if isinstance(v, str) and v.strip():
        return v.strip()
    return None


def _image(item: dict) -> str | None:
    one = _first(item, "image", "imageUrl", "image_url", "mainImageUrl", "mainImage",
                 "thumbnailUrl", "thumbnail", "imageLink", "coverImage")
    if one:
        return one if isinstance(one, str) else (one.get("url") if isinstance(one, dict) else None)
    arr = _first(item, "images", "imageUrls", "photos", "pictures", "imageList")
    if isinstance(arr, list) and arr:
        first = arr[0]
        return first if isinstance(first, str) else (first.get("url") if isinstance(first, dict) else None)
    return None


def _parse_date(v, today: date) -> date | None:
    # Horodatage Unix en secondes ou en millisecondes.
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        ts = float(v)
        if ts > 1e12:
            ts /= 1000
        if 1e9 < ts < 1e10:
            return datetime.fromtimestamp(ts, tz=timezone.utc).date()
        return None
    s = str(v).strip().lower()
    if re.fullmatch(r"\d{10}|\d{13}", s):
        return _parse_date(int(s), today)
    if "heute" in s or "today" in s:
        return today
    if "gestern" in s or "yesterday" in s:
        return today - timedelta(days=1)
    m = re.search(r"vor\s+(\d+)\s+(minute|stunde|tag|woche|monat)", s) or \
        re.search(r"(\d+)\s+(minute|hour|day|week|month)s?\s+ago", s)
    if m:
        n, unit = int(m[1]), m[2]
        if unit.startswith(("minute", "stunde", "hour")):
            return today
        if unit.startswith(("tag", "day")):
            return today - timedelta(days=n)
        if unit.startswith(("woche", "week")):
            return today - timedelta(weeks=n)
        return today - timedelta(days=30 * n)
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        try:
            return date(int(m[1]), int(m[2]), int(m[3]))
        except ValueError:
            return None
    m = re.search(r"(\d{2})[./](\d{2})[./](\d{4})", s)
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    return None


def _plausible(d: date | None, today: date) -> date | None:
    # Une annonce en ligne a été publiée il y a moins de 3 ans, et pas dans le futur.
    if d and today - timedelta(days=3 * 365) <= d <= today + timedelta(days=1):
        return d
    return None


def _date_in(item: dict, today: date) -> date | None:
    for k in _DATE_KEYS:
        if item.get(k) not in (None, ""):
            d = _plausible(_parse_date(item[k], today), today)
            if d:
                return d
    # Champ au nom inconnu mais explicite (ex. "adCreatedOn"), hors dates d'immatriculation ou de CT.
    for k, v in item.items():
        kl = str(k).lower()
        if v in (None, "") or isinstance(v, (dict, list)):
            continue
        if any(h in kl for h in _DATE_HINTS) and not any(x in kl for x in _DATE_EXCLUDE):
            d = _plausible(_parse_date(v, today), today)
            if d:
                return d
    return None


def _posted_date(item: dict, today: date) -> date | None:
    d = _date_in(item, today)
    if d:
        return d
    for k in _NESTED:
        sub = item.get(k)
        if isinstance(sub, dict):
            d = _date_in(sub, today)
            if d:
                return d
    return None


def _posted_within(item: dict, days_max: int, today: date):
    d = _posted_date(item, today)
    return (today - d).days <= days_max if d else None


def to_candidate(item: dict) -> Candidate | None:
    attrs = item.get("attributes") if isinstance(item.get("attributes"), dict) else {}

    prix = _num(_first(item, "price", "price_eur", "priceEur", "grossPrice", "preis"))
    km = _num(_first(item, "mileageKm", "mileage_km", "mileage", "km", "kilometer")
              or attrs.get("Kilometerstand"))
    immat = (_first(item, "firstRegistration", "firstRegistrationDate", "year",
                    "first_registration", "registration", "erstzulassung")
             or attrs.get("Erstzulassung"))
    an = _year(immat)
    mois = _month(_first(item, "firstRegistrationDate", "firstRegistration") or attrs.get("Erstzulassung"))
    if not prix or not km or not an:
        return None

    hu = str(_first(item, "huStatus", "hu", "tuv", "huValidUntil")
             or attrs.get("HU bis") or "").strip().lower()
    hu_ok = None
    if hu:
        if any(w in hu for w in ("fällig", "faellig", "due", "expired", "abgelaufen")):
            hu_ok = False
        elif (any(w in hu for w in ("new", "neu", "gültig", "gueltig", "valid"))
              or re.search(r"\d{4}", hu)):
            hu_ok = True

    seller = _first(item, "sellerType", "seller_type", "sellerKind")
    if seller is None:
        s = item.get("seller")
        if isinstance(s, dict):
            seller = s.get("type") or s.get("kind")

    hd = _first(item, "hasDamage", "isDamageCase", "accident")
    if not isinstance(hd, bool):
        cond = str(_first(item, "condition") or attrs.get("Fahrzeugzustand") or "").lower()
        # « unbeschädigt » contient « beschädigt » et « unfallfrei » contient « unfall » :
        # on teste d'abord les formes saines, sinon une voiture intacte passe pour accidentee.
        if any(w in cond for w in ("unbeschädigt", "unbeschaedigt", "unfallfrei", "keine schäden")):
            hd = False
        elif any(w in cond for w in ("beschädigt", "beschaedigt", "unfall", "defekt")):
            hd = True
        else:
            hd = None

    marque = _text(_first(item, "make", "makeName", "brand", "marke") or attrs.get("Marke"))
    modele = _text(_first(item, "model", "modelName", "modell") or attrs.get("Modell"))

    fuel = (norm_fuel(_first(item, "fuelType", "fuel", "kraftstoff") or attrs.get("Kraftstoffart"))
            or fuel_from_text(_first(item, "title", "titre", "name"), item.get("version"), item.get("url")))
    return Candidate(
        source="?", url=_first(item, "url", "link"),
        titre=_first(item, "title", "titre", "name"),
        image=_image(item),
        prix_eur=float(prix), km=km, annee=an,
        carburant=fuel,
        puissance_kw=_num(_first(item, "powerKw", "powerKW", "leistung")),
        price_rating=_first(item, "priceRating"),
        has_damage=hd if isinstance(hd, bool) else None, hu_ok=hu_ok,
        seller_type=(str(seller).lower() if seller else None),
        previous_owners=_num(_first(item, "previousOwners", "numberOfPreviousOwners",
                                    "owners", "vorbesitzer")),
        co2_gkm=_num(_first(item, "co2Emissions", "co2")),
        masse_kg=_num(_first(item, "weightKg", "weight")),
        cv_fiscaux=_cv(_first(item, "fiscalPower", "fiscalHorsePower", "puissanceFiscale")),
        mois_immat=mois,
        marque=marque, modele=modele,
        description=(_text(item.get("description")) or None) and str(item["description"])[:2000],
    )


def _payload(source, make, model, f: dict, max_results):
    base = {"proxyConfiguration": {"useApifyProxy": True}}
    if source == "mobile_de":
        # Les plus recentes d'abord : les annonces de plus de 30 jours sont ecartees de toute facon.
        p = {**base, "make": make, "model": model, "maxResults": max_results, "sort": "newest"}
        if f.get("price_min"): p["priceMin"] = f["price_min"]
        if f.get("price_max"): p["priceMax"] = f["price_max"]
        if f.get("year_min"): p["yearMin"] = f["year_min"]
        if f.get("year_max"): p["yearMax"] = f["year_max"]
        if f.get("km_max"): p["mileageMax"] = f["km_max"]
        if f.get("days_max"):
            p["postedWithinDays"] = f["days_max"]
        # Filtres passes en parametres de recherche mobile.de : puissance en kW (« pw=min:max ») et
        # carburant (« ft=... ») ; sans eux, mobile.de renvoie tous les carburants et il reste peu de
        # comparables pour un diesel, un hybride ou une electrique.
        params = []
        if f.get("kw_min") or f.get("kw_max"):
            params.append(f"pw={f.get('kw_min') or ''}:{f.get('kw_max') or ''}")
        mob_ft = {"essence": ["PETROL"], "diesel": ["DIESEL"], "electrique": ["ELECTRICITY"],
                  "hybride": ["HYBRID", "HYBRID_DIESEL"], "gpl": ["LPG"], "gnv": ["CNG"]}
        for ft in f.get("fuel_types") or []:
            params += [f"ft={v}" for v in mob_ft.get(ft, [])]
        if params:
            p["searchParams"] = "&".join(params)
        return p
    if source in ("autoscout24", "autoscout24_fr"):
        # AutoScout24 : Allemagne (D) ou France (F), occasions, les plus recentes d'abord
        # (sinon surtout des annonces anciennes).
        pays = "F" if source == "autoscout24_fr" else "D"
        p = {**base, "make": make, "model": model, "maxItems": max_results,
             "countries": [pays], "condition": "used", "sortBy": "newest"}
        if f.get("price_min"): p["minPrice"] = f["price_min"]
        if f.get("price_max"): p["maxPrice"] = f["price_max"]
        if f.get("year_min"): p["minYear"] = f["year_min"]
        if f.get("year_max"): p["maxYear"] = f["year_max"]
        if f.get("km_max"): p["maxMileage"] = f["km_max"]
        fts = f.get("fuel_types") or []
        as24_fuel = {"essence": "gasoline", "diesel": "diesel", "electrique": "electric",
                     "hybride": "hybrid", "gpl": "lpg", "gnv": "cng"}
        if len(fts) == 1 and fts[0] in as24_fuel:
            p["fuelType"] = as24_fuel[fts[0]]
        return p
    if source == "leboncoin":
        # Leboncoin : marque en majuscules, modele au format « MARQUE_Modele » ; toute la France,
        # particuliers et pros, les plus recentes d'abord. Proxy residentiel francais par defaut.
        p = {"make": make.upper(), "model": f"{make.upper()}_{fr_model(make, model)}", "maxResults": max_results,
             "sort": "time", "ownerType": "all", "excludeEmptyFields": True}
        if f.get("price_min"): p["priceMin"] = f["price_min"]
        if f.get("price_max"): p["priceMax"] = f["price_max"]
        if f.get("year_min"): p["yearMin"] = f["year_min"]
        if f.get("year_max"): p["yearMax"] = f["year_max"]
        if f.get("km_min"): p["mileageMin"] = f["km_min"]
        if f.get("km_max"): p["mileageMax"] = f["km_max"]
        return p
    if source == "lacentrale":
        # La Centrale : mode « carte » (rapide, ~0,80 $ les 1 000), les plus recentes d'abord.
        p = {"make": _ascii(make).upper().replace("-BENZ", ""), "model": _ascii(fr_model(make, model)).upper(),
             "maxItems": max_results,
             "sortPreset": "newestListings", "scrapeDetailPages": False}
        if f.get("price_min"): p["priceMin"] = f["price_min"]
        if f.get("price_max"): p["priceMax"] = f["price_max"]
        if f.get("year_min"): p["yearMin"] = f["year_min"]
        if f.get("year_max"): p["yearMax"] = f["year_max"]
        if f.get("km_min"): p["mileageMin"] = f["km_min"]
        if f.get("km_max"): p["mileageMax"] = f["km_max"]
        # GPL : pas de valeur sure pour le filtre du site, le tri se fait apres lecture.
        en = {"diesel": ["DIESEL"], "essence": ["ESSENCE"], "electrique": ["ELECTRIC"],
              "hybride": ["HYBRID", "PLUGIN_HYBRID"]}
        if f.get("fuel_types") and all(ft in en for ft in f["fuel_types"]):
            p["energies"] = [e for ft in f["fuel_types"] for e in en[ft]]
        if f.get("kw_min"):
            p["powerDINMin"] = int(f["kw_min"] / 0.7355)
        if f.get("kw_max"):
            p["powerDINMax"] = int(f["kw_max"] / 0.7355) + 1
        return p
    # Kleinanzeigen : on ouvre la page de resultats filtree du site (marque, modele, prix, annee, km),
    # puis chaque annonce trouvee, avec notre propre extraction (Cheerio Scraper).
    pages = max(1, -(-max_results // _KLEIN_PER_PAGE))
    start = [{"url": klein_search_url(make, model, f, page=n),
              "userData": {"type": "search", "max": min(_KLEIN_PER_PAGE, max_results - (n - 1) * _KLEIN_PER_PAGE)}}
             for n in range(1, pages + 1)]
    return _cheerio_payload(start, pages + max_results + 2)


def _slug(s: str) -> str:
    s = (s or "").strip().lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ë", "e"), ("é", "e"), ("š", "s"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def _klein_model_slug(make: str, model: str) -> str:
    """Nom du modele tel que Kleinanzeigen l'attend dans ses filtres (ex. Mercedes « C 220 » -> c_klasse)."""
    if _slug(make) in ("mercedes_benz", "mercedes"):
        m = re.match(r"\s*([a-zA-Z]+)", model or "")
        if m:
            return f"{m.group(1).lower()}_klasse"
    return _slug(model)


def klein_search_url(make: str, model: str, f: dict, page: int = 1) -> str:
    """Lien de recherche Kleinanzeigen avec les filtres du site (verifie le 05/11/2026) :
    /s-autos/<marque>/preis:<min>:<max>/c216+autos.ez_i:<annee min>,<annee max>
    +autos.km_i:<km min>,<km max>+autos.marke_s:<marque>+autos.model_s:<modele>"""
    mk = _slug(make)
    if mk == "mercedes":
        mk = "mercedes_benz"
    path = f"/s-autos/{mk}"
    if f.get("price_min") or f.get("price_max"):
        path += f"/preis:{f.get('price_min') or ''}:{f.get('price_max') or ''}"
    if page > 1:
        path += f"/seite:{page}"
    facets = ["c216"]
    if f.get("year_min") or f.get("year_max"):
        facets.append(f"autos.ez_i:{f.get('year_min') or ''}%2C{f.get('year_max') or ''}")
    if f.get("km_min") or f.get("km_max"):
        facets.append(f"autos.km_i:{f.get('km_min') or ''}%2C{f.get('km_max') or ''}")
    facets.append(f"autos.marke_s:{mk}")
    if model:
        facets.append(f"autos.model_s:{_klein_model_slug(make, model)}")
    return f"{_KLEIN_BASE}{path}/{'+'.join(facets)}"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]", "", s)


def fr_model(make: str, model: str) -> str:
    """Nom du modele tel que les sites francais le rangent : BMW « 320 » -> « Série 3 »,
    Mercedes « A 180 » -> « Classe A ». Les autres modeles gardent leur nom."""
    mk = _slug(make)
    m = (model or "").strip()
    if mk == "bmw":
        g = re.fullmatch(r"([1-8])\d{2}[a-z]*", m.lower())
        if g:
            return f"Série {g.group(1)}"
    if mk in ("mercedes_benz", "mercedes"):
        g = re.fullmatch(r"([A-Za-z])\s?-?\d{2,3}[a-z]*", m)
        if g:
            return f"Classe {g.group(1).upper()}"
        if m.upper() in ("V", "C", "E", "S", "A", "B", "G"):
            return f"Classe {m.upper()}"
    return m


def _ascii(s: str) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def model_in_title(make: str, model: str, title: str | None) -> bool:
    """Le modele demande apparait-il dans le titre ? (« X1 » dans « BMW X1 sDrive18d »)."""
    t = _norm(title or "")
    if not t or not model:
        return True
    if _norm(model) in t:
        return True
    if _slug(make) in ("mercedes_benz", "mercedes"):
        # « C 220 » accepte « C 220 d », « C220 », « C-Klasse », « C Klasse 200 ».
        m = re.match(r"\s*([a-zA-Z]+)", model)
        if not m:
            return False
        cls = m.group(1).lower()
        toks = re.findall(r"[a-z0-9]+", (title or "").lower())
        for i, tok in enumerate(toks):
            if tok == f"{cls}klasse" or re.fullmatch(rf"{cls}\d+[a-z]*", tok):
                return True
            if tok == cls and i + 1 < len(toks) and (toks[i + 1] == "klasse" or toks[i + 1][0].isdigit()):
                return True
    return False


def fetch_ad(source: str, url: str) -> list[dict]:
    """Lit UNE annonce a partir de son lien, deja ramenee au format commun.
    En mode « record » ou « replay » (VERDICT_APIFY_MODE), passe par le corpus enregistre."""
    items = replay.ad(source, url, lambda: _fetch_ad_raw(source, url))
    if source == "kleinanzeigen":
        items = [it for it in items if isinstance(it, dict) and it.get("title")]
    else:
        items = [normalize(source, it) for it in items if isinstance(it, dict)]
    ok = same_ad(source, url, items)
    if items and not ok:
        autre = items[0].get("url") or "?"
        raise RuntimeError(f"le site a renvoye une autre annonce ({autre}) que celle demandee ; "
                           "lecture bloquee par le site ou annonce retiree. Analyse arretee pour ne pas "
                           "noter la mauvaise voiture")
    return ok


def _fetch_ad_raw(source: str, url: str) -> list[dict]:
    """Reponse brute de l'acteur du site pour une annonce."""
    if source == "kleinanzeigen":
        return fetch_kleinanzeigen_ad(url)
    if source == "leboncoin":
        return _fetch_leboncoin_ad(url)
    if source == "mobile_de":
        return _fetch_mobile_de_ad(url)
    elif source == "lacentrale":
        # Mode detail : description, puissance, proprietaires, historique de prix.
        payload = {"startUrls": [{"url": url}], "scrapeDetailPages": True, "maxItems": 1}
    else:
        payload = {"proxyConfiguration": {"useApifyProxy": True}, "startUrls": [{"url": url}]}
    return _post(_ACTORS[source], payload)


def _fetch_leboncoin_ad(url: str) -> list[dict]:
    """Une annonce Leboncoin. Leboncoin bloque parfois la lecture (protection anti-robots) : l'acteur
    renvoie alors rien, une erreur ou une AUTRE annonce. Ordre : acteur de detail, acteur de
    recherche en secours, puis un second essai de l'acteur de detail. Seul un essai qui renvoie bien
    l'annonce demandee est retenu ; sinon l'erreur dit ce que chaque essai a renvoye."""
    essais = [(LBC_DETAILS, {"urls": [url], "maxItems": 1}),
              (_ACTORS["leboncoin"], {"startUrls": [url], "maxResults": 1}),
              (LBC_DETAILS, {"urls": [url], "maxItems": 1})]
    lecteurs = ["service de lecture", "service de recherche (secours)", "service de lecture (2e essai)"]
    constats: list[str] = []
    autre = None
    for n, (actor, payload) in enumerate(essais):
        try:
            items = [i for i in _post(actor, payload) if isinstance(i, dict)]
        except RuntimeError as e:
            constats.append(f"erreur ({str(e)[:80]})")
            continue
        norm = [normalize("leboncoin", i) for i in items]
        if norm and same_ad("leboncoin", url, norm):
            return [{**i, "_lecteur": lecteurs[n]} for i in items]
        if norm:
            autre = autre or norm[0].get("url")
        constats.append(f"autre annonce ({norm[0].get('url') or '?'})" if norm else "aucune annonce")
    detail = " ; ".join(f"essai {i + 1} : {t}" for i, t in enumerate(constats))
    if autre:
        raise RuntimeError(f"le site a renvoye une autre annonce que celle demandee ({detail}) ; lecture "
                           "bloquee par Leboncoin ou annonce retiree. Analyse arretee pour ne pas noter "
                           "la mauvaise voiture")
    raise RuntimeError(f"Leboncoin n'a pas laisse lire cette annonce ({detail})")


def _search_mobile_de(call, make, model, max_results) -> list[dict]:
    """Recherche mobile.de : acteur habituel ; s'il echoue (passage en echec constate le 27/12/2026)
    ou ne renvoie rien, acteur de secours avec la marque et le modele. Le secours ne recoit pas tous
    les filtres : prix, annees et kilometrage sont de toute facon reverifies ensuite (_passes)."""
    try:
        got = [it for it in call() if isinstance(it, dict)]
        if got:
            return [{**it, "_lecteur": "service habituel"} for it in got]
    except RuntimeError as e:
        print(f"MOBILE_DE_SECOURS recherche : {str(e)[:160]}", flush=True)
    items = _post(MOBILE_DETAILS, {"make": make, "model": model, "maxResults": max_results,
                                   "proxyConfiguration": {"useApifyProxy": True}})
    return [{**_norm_mobile_details(it), "_lecteur": "service de secours"} for it in items if isinstance(it, dict)]


def _fetch_mobile_de_ad(url: str) -> list[dict]:
    """Une annonce mobile.de : acteur habituel d'abord ; s'il echoue ou ne renvoie rien (cas
    constates les 21 et 27/12/2026), acteur de secours qui lit les liens d'annonce."""
    try:
        items = _post(_ACTORS["mobile_de"], {"proxyConfiguration": {"useApifyProxy": True},
                                            "startUrls": [{"url": url}], "maxResults": 3})
    except RuntimeError as e:
        print(f"MOBILE_DE_SECOURS lecture : {str(e)[:160]}", flush=True)
        items = []
    items = [it for it in items if isinstance(it, dict)]
    if items:
        return [{**it, "_lecteur": "service habituel"} for it in items]
    items = _post(MOBILE_DETAILS, {"startUrls": [url], "maxResults": 1,
                                   "proxyConfiguration": {"useApifyProxy": True}})
    return [{**_norm_mobile_details(it), "_lecteur": "service de secours"} for it in items if isinstance(it, dict)]


def _norm_mobile_details(it: dict) -> dict:
    """Acteur de secours : son identifiant « listingId » est un code interne ; le numero d'annonce
    mobile.de est dans « listingKey » et le lien dans « canonicalUrl ». Le reste (price, mileageKm,
    firstRegistration, fuelType, powerKw) a deja les noms attendus."""
    out = dict(it)
    out["listingId"] = it.get("listingKey") or it.get("listingId")
    out["url"] = it.get("canonicalUrl") or it.get("url") or it.get("sourceUrl")
    if not out.get("images") and isinstance(it.get("imageUrls"), list):
        out["images"] = it["imageUrls"]
    return out


def fetch_kleinanzeigen_ad(url: str) -> list[dict]:
    """Lit une seule annonce Kleinanzeigen a partir de son lien."""
    items = _post(_CHEERIO, _cheerio_payload([{"url": url, "userData": {"type": "ad"}}], 1))
    return [it for it in items if isinstance(it, dict) and it.get("title")]


# Duree maximale d'un site pendant une recherche (secondes). Au-dela, le passage Apify est arrete
# (il ne coute plus rien) et le site apparait dans « Sites indisponibles » ; les autres sites
# donnent quand meme leurs annonces.
SITE_TIMEOUT_S = 180


def _post(actor: str, payload: dict, timeout: int = 300, run_timeout: int | None = None) -> list[dict]:
    """Lance un acteur Apify et attend ses annonces. `run_timeout` (secondes) arrete aussi le
    passage cote Apify, pour qu'un site trop lent ne bloque ni ne coute au-dela."""
    token = settings.apify_token
    if not token:
        raise ValueError("VERDICT_APIFY_TOKEN manquant dans .env")
    url = (f"https://api.apify.com/v2/acts/{actor}"
           f"/run-sync-get-dataset-items?token={token}")
    if run_timeout:
        url += f"&timeout={int(run_timeout)}"
        timeout = int(run_timeout) + 20
    req = Request(url, data=json.dumps(payload).encode("utf-8"),
                  headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", errors="ignore"))
    except HTTPError as e:
        body = e.read().decode("utf-8", errors="ignore")[:300]
        raise RuntimeError(f"{actor} HTTP {e.code} : {body}") from None
    except (TimeoutError, socket.timeout):
        raise RuntimeError(f"site trop lent : pas de reponse en {timeout} s") from None


def _passes(c: Candidate, f: dict) -> bool:
    if f.get("price_min") and c.prix_eur < f["price_min"]:
        return False
    if f.get("price_max") and c.prix_eur > f["price_max"]:
        return False
    if f.get("year_min") and c.annee < f["year_min"]:
        return False
    if f.get("year_max") and c.annee > f["year_max"]:
        return False
    if f.get("km_min") and c.km < f["km_min"]:
        return False
    if f.get("km_max") and c.km > f["km_max"]:
        return False
    ft = f.get("fuel_types")
    if ft and c.carburant not in ft:
        return False
    return True


def search_source(source, make, model, f: dict | None = None,
                  max_results: int = 40, stats: dict | None = None,
                  max_age_days: int | None = MAX_AGE_DAYS,
                  run_timeout: int | None = None) -> list[Candidate]:
    """Lit un site et renvoie les annonces exploitables. `stats` (facultatif) recoit
    l'entonnoir : recues, illisibles, hors criteres, trop anciennes, retenues."""
    f = f or {}
    if source == "kleinanzeigen":
        max_results = int(max_results * KLEIN_BOOST)
    payload = _payload(source, make, model, f, max_results)

    def live():
        call = (lambda: _post(_ACTORS[source], payload, run_timeout=run_timeout)) if run_timeout \
            else (lambda: _post(_ACTORS[source], payload))
        if source == "mobile_de":
            return _search_mobile_de(call, make, model, max_results)
        got = call()
        # Leboncoin renvoie parfois 0 annonce sur une recherche qui en a (blocage passager du site,
        # constate sur le corpus) : un second essai, qui ne coute rien s'il ne renvoie rien.
        if source == "leboncoin" and not got:
            got = call()
        return got

    items = replay.search(source, make, model, live, f, payload)
    lecteur = next((it.get("_lecteur") for it in items if isinstance(it, dict) and it.get("_lecteur")), None)
    items = [normalize(source, it) for it in items]
    if source == "kleinanzeigen":
        # On ne garde que les pages d'annonce (pas les pages de resultats), dans la limite demandee.
        items = [it for it in items if isinstance(it, dict) and it.get("title")][:max_results]
    today = date.today()
    limits = [x for x in (f.get("days_max"), max_age_days) if x]
    dm = min(limits) if limits else None
    st = {"recues": len(items), "illisibles": 0, "hors_criteres": 0,
          "trop_anciennes": 0, "sans_date": 0, "retenues": 0}
    out: list[Candidate] = []
    for it in items:
        d = _posted_date(it, today)
        if dm and d and (today - d).days > dm:
            st["trop_anciennes"] += 1
            continue
        c = to_candidate(it)
        if c is None:
            st["illisibles"] += 1
            continue
        if not _passes(c, f):
            st["hors_criteres"] += 1
            continue
        # Modele verifie dans le titre : Kleinanzeigen et Leboncoin (recherche large), et les sites
        # francais quand le modele demande est plus precis que leur classement (« 320 » dans « Série 3 »).
        check = source in ("kleinanzeigen", "leboncoin") or (
            source in FR_SOURCES and fr_model(make, model) != model)
        if check and not model_in_title(make, model, f"{c.modele or ''} {c.titre or ''}"):
            st["hors_criteres"] += 1                 # autre modele de la meme marque
            continue
        c.source = source
        c.date_annonce = d.isoformat() if d else None
        if not d:
            st["sans_date"] += 1
        st["retenues"] += 1
        out.append(c)
    if lecteur:
        st["lecteur"] = lecteur
    if stats is not None:
        stats[source] = st
    return out


def search_all(make, model, f: dict | None = None, max_results: int = 40,
               sources=None, stats: dict | None = None,
               max_age_days: int | None = MAX_AGE_DAYS,
               on_progress=None, run_timeout: int | None = None) -> tuple[list[Candidate], dict]:
    """Interroge les sites en parallele. `on_progress(site, etat, detail)` (facultatif) est appele
    quand un site a fini : etat « termine » (detail = nombre d'annonces retenues) ou « erreur »."""
    f = f or {}
    sources = sources or MARKETS["de"]
    allc: list[Candidate] = []
    errors: dict = {}
    with ThreadPoolExecutor(max_workers=max(1, len(sources))) as ex:
        futs = {ex.submit(search_source, s, make, model, f, max_results, stats, max_age_days,
                          run_timeout): s
                for s in sources}
        for fut in as_completed(futs):
            s = futs[fut]
            try:
                found = fut.result()
                allc.extend(found)
                if on_progress:
                    on_progress(s, "termine", len(found))
            except Exception as e:
                errors[s] = str(e)
                if on_progress:
                    on_progress(s, "erreur", str(e)[:200])
    return allc, errors
