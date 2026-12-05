"""Banc d'essai de l'analyse de liens : rejoue tout le corpus, sans aucun appel Apify.

  python scripts/bench.py                      # tout le corpus
  python scripts/bench.py --site leboncoin     # un seul site
  python scripts/bench.py --limite 20          # les 20 premieres annonces

Demarre l'API en mode « replay », fait passer chaque annonce par le parcours exact du site
(apps/web/scripts/bench.ts), puis ecrit data/bench/rapport.html : par site, ce qui est bien lu,
le moteur identifie, le prix de marche, les notes, et la liste des problemes a corriger.
Code de sortie 1 s'il reste au moins une erreur bloquante (utile en integration continue).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "apps" / "web"
FIXTURES = Path(os.environ.get("VERDICT_FIXTURES_DIR") or ROOT / "data" / "fixtures")
OUTDIR = ROOT / "data" / "bench"
os.environ["VERDICT_FIXTURES_DIR"] = str(FIXTURES)
os.environ["VERDICT_APIFY_MODE"] = "replay"

from verdict_core.adapters.scrapers import replay  # noqa: E402

NOMS = {"mobile_de": "mobile.de", "autoscout24": "AutoScout24 (DE)", "kleinanzeigen": "Kleinanzeigen",
        "leboncoin": "Leboncoin", "lacentrale": "La Centrale", "autoscout24_fr": "AutoScout24 France"}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_health(url: str, seconds: int = 40) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except OSError:
            time.sleep(0.4)
    return False


def pct(n: int, d: int) -> str:
    return f"{round(100 * n / d)} %" if d else "-"


def rapport(res: list[dict], duree: float) -> str:
    par_site = defaultdict(list)
    for r in res:
        par_site[r["source"]].append(r)
    grav = Counter(c["gravite"] for r in res for c in r["constats"])
    lignes = []
    for s, lst in sorted(par_site.items()):
        lus = [r for r in lst if r.get("lecture")]
        n = len(lst)
        def ok(f):
            return sum(1 for r in lus if f(r))
        lignes.append(
            "<tr>" + "".join(f"<td>{v}</td>" for v in [
                html.escape(NOMS.get(s, s)), n, pct(len(lus), n),
                pct(ok(lambda r: r["lecture"]["carburant"]), len(lus)),
                pct(ok(lambda r: r["lecture"]["kw"]), len(lus)),
                pct(ok(lambda r: r["lecture"]["date"]), len(lus)),
                pct(ok(lambda r: (r.get("bilan") or {}).get("moteur")), len(lus)),
                pct(ok(lambda r: (r.get("marche") or {}).get("estimate")), len(lus)),
                pct(ok(lambda r: (r.get("bilan") or {}).get("globale") is not None), len(lus)),
                sum(1 for r in lst for c in r["constats"] if c["gravite"] == "erreur"),
            ]) + "</tr>")
    # Problemes regroupes (meme etape + debut de message) : on voit d'abord ce qui revient le plus.
    groupes = Counter((c["gravite"], c["etape"], c["message"].split(":")[0]) for r in res for c in r["constats"])
    ordre = {"erreur": 0, "alerte": 1, "info": 2}
    top = sorted(groupes.items(), key=lambda kv: (ordre[kv[0][0]], -kv[1]))
    lignes_pb = "".join(
        f"<tr class='{g}'><td>{g}</td><td>{html.escape(e)}</td><td>{html.escape(m)}</td><td>{n}</td></tr>"
        for (g, e, m), n in top)
    fiches = []
    for r in sorted(res, key=lambda r: (min([ordre[c["gravite"]] for c in r["constats"]] or [3]), r["source"])):
        b = r.get("bilan") or {}
        l = r.get("lecture") or {}
        mk = r.get("marche") or {}
        cons = "".join(f"<li class='{c['gravite']}'><b>{c['gravite']}</b> · {html.escape(c['etape'])} : "
                       f"{html.escape(c['message'])}</li>" for c in r["constats"]) or "<li class='ok'>Aucun probleme</li>"
        resume = (f"{l.get('prix', '?')} € · {l.get('km', '?')} km · {l.get('annee', '?')} · {l.get('carburant') or '?'} · "
                  f"{l.get('kw') or '?'} kW · moteur : {b.get('moteur') or 'non identifie'}"
                  f"{' (' + b['confiance'] + ')' if b.get('confiance') else ''} · marche : {mk.get('estimate') or '-'} € "
                  f"({mk.get('n', 0)} comp.) · note : {b.get('globale') if b.get('globale') is not None else '-'}/20") if l else ""
        fiches.append(
            f"<details><summary><span class='src'>{html.escape(NOMS.get(r['source'], r['source']))}</span> "
            f"{html.escape(r.get('titre') or r['url'])} "
            f"<span class='cnt'>{' '.join(c['gravite'][0].upper() for c in r['constats'])}</span></summary>"
            f"<p><a href='{html.escape(r['url'])}' target='_blank' rel='noopener'>{html.escape(r['url'])}</a></p>"
            f"<p>{html.escape(resume)}</p><ul>{cons}</ul></details>")
    date = datetime.now().strftime("%d/%m/%Y %H:%M")
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Banc d'essai AutoVerdict</title>
<style>
:root{{--bg:#fbfaf7;--ink:#1d1b16;--fog:#6b665c;--line:#e4dfd4;--err:#b2321f;--warn:#9c6b00;--info:#3d6a9c;--ok:#3e7d34}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:24px 16px 60px}} h1{{font-size:24px;margin:0 0 4px}}
.sub{{color:var(--fog);margin:0 0 20px}} .kpi{{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 24px}}
.kpi div{{border:1px solid var(--line);border-radius:10px;padding:10px 14px;background:#fff;min-width:120px}}
.kpi b{{display:block;font-size:22px}} table{{width:100%;border-collapse:collapse;margin:8px 0 28px;background:#fff}}
th,td{{text-align:left;padding:7px 9px;border-bottom:1px solid var(--line);font-size:14px}} th{{color:var(--fog);font-weight:600}}
.tw{{overflow-x:auto}} tr.erreur td:first-child,li.erreur b{{color:var(--err)}} tr.alerte td:first-child,li.alerte b{{color:var(--warn)}}
tr.info td:first-child,li.info b{{color:var(--info)}} li.ok{{color:var(--ok)}}
details{{border:1px solid var(--line);border-radius:8px;background:#fff;margin:6px 0;padding:8px 12px}}
summary{{cursor:pointer}} .src{{font-size:12px;color:var(--fog);margin-right:6px}} .cnt{{float:right;color:var(--fog);font-size:12px}}
h2{{font-size:18px;margin:26px 0 6px}} a{{color:var(--info);word-break:break-all}}
</style></head><body><main>
<h1>Banc d'essai de l'analyse de liens</h1>
<p class="sub">{date} · {len(res)} annonces rejouees depuis le corpus, sans appel Apify · {round(duree)} s</p>
<div class="kpi"><div><b>{len(res)}</b>annonces</div><div><b style="color:var(--err)">{grav.get('erreur', 0)}</b>erreurs</div>
<div><b style="color:var(--warn)">{grav.get('alerte', 0)}</b>alertes</div><div><b style="color:var(--info)">{grav.get('info', 0)}</b>infos</div></div>
<h2>Par site</h2><div class="tw"><table><tr><th>Site</th><th>Annonces</th><th>Lues</th><th>Carburant</th><th>Puissance</th>
<th>Date</th><th>Moteur identifie</th><th>Prix de marche</th><th>Note globale</th><th>Erreurs</th></tr>{''.join(lignes)}</table></div>
<h2>Problemes, du plus grave au plus frequent</h2><div class="tw"><table><tr><th>Gravite</th><th>Etape</th><th>Probleme</th><th>Annonces</th></tr>
{lignes_pb or "<tr><td colspan=4>Aucun</td></tr>"}</table></div>
<h2>Annonce par annonce</h2>{''.join(fiches)}
</main></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--site")
    ap.add_argument("--limite", type=int)
    a = ap.parse_args()

    ads = [{"source": x["source"], "url": x["url"]} for x in replay.corpus_ads() if x.get("url")]
    if a.site:
        ads = [x for x in ads if x["source"] == a.site]
    if a.limite:
        ads = ads[: a.limite]
    if not ads:
        print(f"Corpus vide ({FIXTURES}). Enregistrez d'abord des annonces : python scripts/record_corpus.py")
        return 1

    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / "annonces.json").write_text(json.dumps(ads), encoding="utf-8")
    port = free_port()
    api = f"http://127.0.0.1:{port}"
    env = {**os.environ, "VERDICT_CORS_ORIGINS": "*"}
    print(f"API en mode rejeu sur {api}, {len(ads)} annonces...")
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "verdict_api.main:app", "--port", str(port),
                            "--log-level", "warning"], cwd=ROOT, env=env)
    t0 = time.time()
    try:
        if not wait_health(api):
            print("L'API n'a pas demarre.")
            return 1
        npx = shutil.which("npx") or shutil.which("npx.cmd")
        if not npx:
            print("npx introuvable : installez Node.js.")
            return 1
        out = OUTDIR / "resultats.json"
        cmd = [npx, "--yes", "tsx", "--tsconfig", "scripts/tsconfig.bench.json", "scripts/bench.ts",
               "--api", api, "--ads", str(OUTDIR / "annonces.json"), "--out", str(out)]
        code = subprocess.call(cmd, cwd=WEB)
        if code != 0 or not out.exists():
            print("Le banc (scripts/bench.ts) a echoue.")
            return 1
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=10)
        except subprocess.TimeoutExpired:
            srv.kill()

    res = json.loads(out.read_text(encoding="utf-8"))
    page = OUTDIR / "rapport.html"
    page.write_text(rapport(res, time.time() - t0), encoding="utf-8")
    grav = Counter(c["gravite"] for r in res for c in r["constats"])
    print(f"\n{len(res)} annonces : {grav.get('erreur', 0)} erreurs, {grav.get('alerte', 0)} alertes, "
          f"{grav.get('info', 0)} infos.")
    print(f"Rapport : {page}")
    return 1 if grav.get("erreur") else 0


if __name__ == "__main__":
    sys.exit(main())
