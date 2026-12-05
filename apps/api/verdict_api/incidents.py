"""Journal des analyses ratees en production : voir les bugs avant que le client les signale.

Chaque echec (lien non reconnu, annonce illisible, autre annonce renvoyee, prix de marche impossible,
plantage du bilan dans le navigateur...) est note avec sa date, le site, le lien et le message.

Stockage : le serveur Render gratuit perd son disque et sa memoire a chaque mise en veille. Les
incidents sont donc ecrits dans un stockage cle-valeur Apify (« verdict-incidents », un
enregistrement par jour, 500 incidents au plus par jour), avec le jeton Apify deja present cote
serveur : aucun compte ni service en plus, cout negligeable (quelques ecritures par jour).
Une copie reste en memoire pour l'affichage immediat.

Consultation : GET /incidents, reserve a l'admin (en-tete X-Admin-Token = VERDICT_ADMIN_TOKEN).
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from verdict_core.config import settings

STORE_NAME = "verdict-incidents"
PER_DAY_MAX = 500
KINDS = {"lien", "lecture", "autre_annonce", "incomplete", "prix", "prix_absent", "affichage", "reseau", "autre"}

router = APIRouter()
_lock = threading.Lock()
_recent: deque[dict] = deque(maxlen=300)
_store_id: Optional[str] = None


def _enabled() -> bool:
    if os.environ.get("VERDICT_INCIDENTS", "").lower() in ("off", "0", "non"):
        return False
    if (os.environ.get("VERDICT_APIFY_MODE") or "live").lower() != "live":
        return False            # banc d'essai : on ne pollue pas le journal de production
    return bool(settings.apify_token)


def _api(method: str, path: str, body: Optional[bytes] = None, ctype: str = "application/json"):
    url = f"https://api.apify.com/v2{path}{'&' if '?' in path else '?'}token={settings.apify_token}"
    req = urllib.request.Request(url, data=body, method=method, headers={"Content-Type": ctype})
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read().decode("utf-8", "replace")
        return json.loads(raw) if raw.strip() else None


def _store() -> str:
    global _store_id
    if _store_id is None:
        # Cree le stockage s'il n'existe pas, sinon renvoie l'existant (meme nom).
        data = _api("POST", f"/key-value-stores?name={STORE_NAME}", b"{}")
        _store_id = (data or {}).get("data", {}).get("id")
    return _store_id


def _day_key(d: datetime) -> str:
    return f"incidents-{d.strftime('%Y-%m-%d')}"


def _read_day(key: str) -> list[dict]:
    try:
        data = _api("GET", f"/key-value-stores/{_store()}/records/{key}")
        return data if isinstance(data, list) else []
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return []
        raise


def _persist(inc: dict) -> None:
    try:
        with _lock:
            key = _day_key(datetime.now(timezone.utc))
            items = _read_day(key)
            if len(items) >= PER_DAY_MAX:
                return
            items.append(inc)
            _api("PUT", f"/key-value-stores/{_store()}/records/{key}",
                 json.dumps(items, ensure_ascii=False).encode("utf-8"))
    except Exception as e:  # le journal ne doit jamais casser une analyse
        print(f"INCIDENT_NON_ENREGISTRE {e}", flush=True)


def log_incident(kind: str, *, url: Optional[str] = None, source: Optional[str] = None,
                 status: Optional[int] = None, detail: str = "", origin: str = "api") -> dict:
    inc = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "kind": kind if kind in KINDS else "autre",
        "source": source, "url": (url or "")[:500], "status": status,
        "detail": (detail or "")[:600], "origin": origin,
    }
    _recent.appendleft(inc)
    if (os.environ.get("VERDICT_APIFY_MODE") or "live").lower() == "live":
        print("INCIDENT " + json.dumps(inc, ensure_ascii=False), flush=True)   # aussi dans les logs Render
    if _enabled():
        threading.Thread(target=_persist, args=(inc,), daemon=True).start()
    return inc


class IncidentIn(BaseModel):
    kind: str
    url: Optional[str] = Field(default=None, max_length=500)
    source: Optional[str] = Field(default=None, max_length=40)
    status: Optional[int] = None
    detail: str = Field(default="", max_length=600)


def _check_admin(token: Optional[str]) -> None:
    expected = os.environ.get("VERDICT_ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(503, "VERDICT_ADMIN_TOKEN absent sur le serveur")
    if not token or token != expected:
        raise HTTPException(401, "Acces reserve a l'admin")


@router.post("/incidents")
def post_incident(inc: IncidentIn, x_admin_token: Optional[str] = Header(default=None)):
    """Incident vu par le site (navigateur), transmis par la route serveur Vercel /api/incident."""
    _check_admin(x_admin_token)
    log_incident(inc.kind, url=inc.url, source=inc.source, status=inc.status, detail=inc.detail, origin="site")
    return {"ok": True}


@router.get("/incidents")
def get_incidents(days: int = 7, x_admin_token: Optional[str] = Header(default=None)):
    _check_admin(x_admin_token)
    days = max(1, min(days, 31))
    items: list[dict] = []
    source = "memoire"
    if _enabled():
        try:
            now = datetime.now(timezone.utc)
            for i in range(days):
                items.extend(_read_day(_day_key(now - timedelta(days=i))))
            source = "stockage"
        except Exception as e:
            items = list(_recent)
            source = f"memoire (stockage indisponible : {e})"
    else:
        items = list(_recent)
    seen, out = set(), []
    for it in sorted(items, key=lambda x: x.get("at", ""), reverse=True):
        k = (it.get("at"), it.get("url"), it.get("kind"))
        if k not in seen:
            seen.add(k)
            out.append(it)
    return {"count": len(out), "days": days, "lu_depuis": source, "incidents": out,
            "genere_le": time.strftime("%Y-%m-%d %H:%M:%S")}
