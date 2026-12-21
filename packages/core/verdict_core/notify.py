"""Notifications ntfy (application ntfy sur le telephone) : incidents et surveillance des sources.

Variables d'environnement :
- VERDICT_NTFY_TOPIC  : nom du sujet ntfy (obligatoire pour envoyer ; sans lui, rien n'est envoye).
                        Le sujet fait office de mot de passe sur ntfy.sh : choisir un nom long et
                        difficile a deviner.
- VERDICT_NTFY_SERVER : serveur ntfy (par defaut https://ntfy.sh).
- VERDICT_NTFY_TOKEN  : jeton d'acces, seulement si le sujet est protege.
Envoi au format JSON, pour que les accents du titre passent sans souci.
"""
from __future__ import annotations

import json
import os
import urllib.request

PRIORITES = {"min": 1, "basse": 2, "normale": 3, "haute": 4, "urgente": 5}


def enabled() -> bool:
    return bool(os.environ.get("VERDICT_NTFY_TOPIC", "").strip())


def send(title: str, message: str, *, priority: str = "normale", tags: list[str] | None = None,
         click: str | None = None) -> bool:
    """Envoie une notification. Ne leve jamais d'exception : renvoie False en cas d'echec."""
    topic = os.environ.get("VERDICT_NTFY_TOPIC", "").strip()
    if not topic:
        return False
    server = (os.environ.get("VERDICT_NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    body = {"topic": topic, "title": title[:250], "message": message[:3500],
            "priority": PRIORITES.get(priority, 3), "tags": tags or []}
    if click:
        body["click"] = click
    headers = {"Content-Type": "application/json"}
    tok = os.environ.get("VERDICT_NTFY_TOKEN", "").strip()
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(server, data=json.dumps(body).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200 <= r.status < 300
    except Exception as e:  # une notification ratee ne doit rien casser
        print(f"NTFY_NON_ENVOYE {e}", flush=True)
        return False
