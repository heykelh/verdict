"""Corpus d'annonces enregistrees : tester l'analyse sans payer Apify a chaque fois.

Trois modes, choisis par la variable d'environnement VERDICT_APIFY_MODE :
 - « live »   (par defaut, production) : Apify est appele normalement, rien n'est enregistre ;
 - « record » : une reponse deja enregistree est reutilisee, sinon Apify est appele et sa reponse
                brute est enregistree dans le corpus (on ne paie qu'une fois par annonce ou recherche) ;
 - « replay » : Apify n'est JAMAIS appele ; tout vient du corpus (zero cout, utilisable hors ligne).

Organisation du corpus (dossier VERDICT_FIXTURES_DIR, par defaut data/fixtures) :
   <site>/ads/<cle>.json        une annonce lue depuis son lien  {"url", "saved_at", "items"}
   <site>/search/<cle>.json     une recherche marque + modele    {"make", "model", "saved_at", "items"}
Les reponses sont gardees BRUTES (avant lecture des champs) : une correction de la lecture se
verifie donc sur les memes donnees, sans rien racheter.

Le corpus contient des annonces reelles (noms de vendeurs, villes) : il reste en local, hors Git.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit, urlunsplit

MODES = ("live", "record", "replay")


class NotInCorpus(RuntimeError):
    """Mode rejeu : la donnee demandee n'a jamais ete enregistree."""


def mode() -> str:
    m = (os.environ.get("VERDICT_APIFY_MODE") or "live").strip().lower()
    return m if m in MODES else "live"


def fixtures_dir() -> Path:
    return Path(os.environ.get("VERDICT_FIXTURES_DIR") or "data/fixtures")


def _slug(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "_", s).strip("_")


def clean_url(url: str) -> str:
    """Lien sans parametres de suivi ni ancre : le meme annonce donne la meme cle."""
    p = urlsplit((url or "").strip())
    host = p.netloc.lower().removeprefix("www.").removeprefix("m.")
    return urlunsplit((p.scheme.lower() or "https", host, p.path.rstrip("/"), "", ""))


def ad_key(url: str) -> str:
    return hashlib.sha1(clean_url(url).encode("utf-8")).hexdigest()[:16]


def search_key(make: str, model: str, f: dict | None = None) -> str:
    """Cle d'une recherche. Les filtres envoyes au site (annee, km, carburant...) en font partie :
    une recherche filtree (prix de marche) n'est pas confondue avec une recherche large."""
    key = f"{_slug(make)}__{_slug(model)}" or "vide"
    crit = {k: v for k, v in sorted((f or {}).items()) if v not in (None, "", [], 0) and k != "days_max"}
    if crit:
        key += "__" + hashlib.sha1(json.dumps(crit, sort_keys=True, default=str).encode()).hexdigest()[:8]
    return key


def _path(source: str, kind: str, key: str) -> Path:
    return fixtures_dir() / source / kind / f"{key}.json"


def _read(path: Path) -> list[dict] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    items = data.get("items") if isinstance(data, dict) else data
    return items if isinstance(items, list) else None


def _write(path: Path, meta: dict, items: list) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {**meta, "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "items": items}
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")


def _through(path: Path, meta: dict, live: Callable[[], list], missing: Callable[[], list]) -> list:
    m = mode()
    if m == "live":
        return live()
    cached = _read(path)
    if cached is not None:
        return cached
    if m == "replay":
        return missing()
    items = live()
    _write(path, meta, items if isinstance(items, list) else [])
    return items


def ad(source: str, url: str, live: Callable[[], list]) -> list:
    """Reponse brute de l'acteur pour UNE annonce (lien)."""
    def missing():
        raise NotInCorpus(f"annonce absente du corpus ({source}) : {clean_url(url)}")
    return _through(_path(source, "ads", ad_key(url)), {"url": url, "source": source}, live, missing)


def search(source: str, make: str, model: str, live: Callable[[], list], f: dict | None = None) -> list:
    """Reponse brute de l'acteur pour une recherche marque + modele (+ filtres). Absente en rejeu : vide."""
    return _through(_path(source, "search", search_key(make, model, f)),
                    {"make": make, "model": model, "source": source, "filtres": f or {}}, live, lambda: [])


def corpus_ads() -> list[dict]:
    """Toutes les annonces enregistrees : [{"source", "url", "path", "saved_at"}]."""
    out = []
    base = fixtures_dir()
    if not base.exists():
        return out
    for p in sorted(base.glob("*/ads/*.json")):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"source": p.parent.parent.name, "url": d.get("url"), "path": str(p),
                    "saved_at": d.get("saved_at"), "n_items": len(d.get("items") or [])})
    return out
