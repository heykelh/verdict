# CHRONOLOGIE DU PROJET — AutoVerdicts (ex-AutoVerdict, ex-VERDICT / DJOHN MARA GAMOS)

> Journal complet du projet, depuis le premier commit. À chaque session, on ajoute une entrée datée
> (section 4) : ce qui a été fait, les décisions, les difficultés, ce qui reste. Chaque problème va
> aussi dans le **Journal des difficultés** (section 6). Les numéros de commit permettent de retrouver
> le code exact de chaque étape (`git show <numéro>`).
> Le fichier `docs/CHANGELOG.md` est l'ancien journal des débuts (22-23/10) : son contenu est repris ici.

---

## 1. Objectif

Aider à décider avant d'acheter une voiture d'occasion en Allemagne (import) ou en France, pour la
rouler ou la revendre en France. Deux produits dans le même repo :

| | **AutoVerdict** (public, à commercialiser) | **DJOHN MARA GAMOS** (outil interne) |
|---|---|---|
| Adresse | Accueil `/` | `/admin` (protégé par mot de passe) |
| Rôle | Analyser UNE annonce depuis son lien (sites allemands et, depuis le 23/11, français) : bilan noté sur 20 | Scanner les sites allemands (`/admin`) ou français (`/admin/france`) avec filtres et classement |
| Public | Clients du SaaS (particuliers, puis pros) | L'équipe uniquement |

Principe directeur : **déterminisme d'abord**. Tous les calculs (notes, malus, prix de marché,
risques) sont faits en code explicable. L'IA ne calcule aucune note : depuis le 23/11, elle sert à
**identifier et expliquer** la motorisation (recherche sur des fiches techniques, sources citées).
Pas de donnée inventée : on affiche « données insuffisantes » ou « non communiqué ».

---

## 2. Noms successifs

| Période | Nom | Contexte |
|---|---|---|
| 22/10/2026 | **VERDICT** | Nom de code : évaluation d'un véhicule importé (moteur + CLI) |
| 25/10/2026 | **DJOHN MARA GAMOS** | Nom public de l'outil de recherche multi-sites (thème GTA San Andreas) |
| 27/10/2026 | **AutoVerdict** | Nom public du produit d'analyse de lien. DJOHN MARA GAMOS reste le nom de l'outil admin |
| 01/11/2026 | Domaine | autoverdict.com déjà pris ; .com libres vérifiés : leverdictauto.com, getautoverdict.com, monverdictauto.com, verdictvo.com, verdictoccasion.com, autolucide.com, voituresur20.com |
| 02/11/2026 | **autoverdicts.com** + **autoverdicts.fr** | Achetés chez OVH. Branchement sur Vercel en cours |
| 05/12/2026 | **AutoVerdicts** | Nom du site aligné sur le domaine (www.autoverdicts.fr) ; le nom de code reste VERDICT |

---

## 3. Architecture actuelle (05/12/2026)

Monorepo `verdict` (GitHub `heykelh/verdict`) :
- `packages/core` — moteur Python : contrats Pydantic, malus 2026, mapping des annonces des 6 sites
  (`adapters/scrapers/search_sources.py`, marchés `de` et `fr`), note « bon plan » sur 100 (`engine/ranking.py`), prix de marché
  estimé à partir de comparables (`engine/market_value.py`), marque et modèle lus dans un titre (`vehicle_names.py`).
- `apps/api` — FastAPI : `/health`, `/search`, `/search/start` + `/search/status/{id}` (recherche en tâche de fond),
  `/evaluate-url`, `/market-value`, `/engine-ai`, `/evaluate`,
  `/evaluate-from-url`, `/evaluation/{id}`, `/comparables`, `/debug/raw`. `verdict_api/engine_ai.py` : analyse IA
  du moteur (Claude + recherche web limitée aux sites de fiches techniques, cache 30 jours).
- `apps/web` — Next.js 15 / TypeScript :
  - `app/page.tsx` : accueil AutoVerdict (analyse de lien, bilan, prix de marché, boîte d'erreur détaillée) ;
  - `components/MarketSearch.tsx` : outil DJOHN MARA GAMOS, partagé par `app/admin/page.tsx` (Allemagne) et
    `app/admin/france/page.tsx` (France), onglets entre les deux ; `lib/markets.ts` : sites et marchés ;
  - `components/PlaqueTool.tsx` + `app/admin/api/conso/plaque/route.ts` : analyse par plaque ;
  - `app/admin/layout.tsx` + `components/ConsoApify.tsx` + `app/admin/api/conso/route.ts` : bouton « Conso Apify » (jour et mois) ;
  - `components/Report.tsx` : bilan et rapport PDF ; `components/EngineAI.tsx` : analyse IA du moteur dans le bilan ;
    `lib/scoring.ts` : notes sur 20 ; `lib/reference.ts` : base de prix ;
  - `lib/server.ts` + `components/ServerStatus.tsx` : réveil du serveur Render et voyant (admin et accueil) ;
  - `lib/powertrain.ts` : déduction du moteur (code, titre, puis règles marque + modèle + année + carburant + puissance) ;
  - `lib/engines.ts` (30 moteurs, problèmes sourcés par année), `lib/critair.ts`, `lib/checks.ts`, `lib/types.ts` ;
  - `middleware.ts` : identifiant et mot de passe sur tout le site.
- `scripts/build_reference.py` + `.github/workflows/reference.yml` : base de prix de référence (lancement manuel).
- Banc d'essai de l'analyse de liens : `scripts/record_corpus.py` (enregistre un corpus d'annonces réelles,
  payé une fois), `scripts/bench.py` + `apps/web/scripts/bench.ts` (rejoue le corpus sans Apify et écrit
  `data/bench/rapport.html`) ; `verdict_core/adapters/scrapers/replay.py` (modes live / record / replay) ;
  `apps/web/lib/analysis.ts` (étapes de l'analyse partagées par le site et le banc).
- `docs/` : CHRONOLOGIE (ce fichier), PLAN-ANALYSE, STRATEGIE, STRATEGIE-SAAS, CHANGELOG (historique).
- Dossier client (cadrage, cahier des charges V1/V2/V3, modélisation) : document Claude partagé, hors repo.

Hébergement et services :

| Service | Rôle | Offre | Remarque |
|---|---|---|---|
| Vercel | Site (Next.js) | Hobby (gratuit) | Redéploie **tout seul** à chaque push. **Passer en Pro (20 $/mois) avant toute vente ou pub** : l'offre gratuite interdit l'usage commercial |
| Render | API (FastAPI) | Gratuit | Se met en veille ; **ne redéploie pas tout seul** : Manual Deploy après chaque changement de l'API ou du core |
| Apify | Lecture des annonces (5 acteurs, 6 sites) | **Starter, 19 $/mois avec 19 $ d'usage inclus** (depuis le 02/11/2026) | Plafond de dépense à régler dans Billing > Limits |
| GitHub | Code + automatisations | Gratuit | Repo passé en privé, repassé en public le 23/11 pour la session (à refermer) |
| Anthropic (API Claude) | Analyse IA du moteur (`/engine-ai`) | À l'usage | Environ 1 centime par recherche web + texte traité ; résultat gardé en cache 30 jours |
| Google Play Console | Future appli Android | Compte développeur payé (25 $, paiement unique) | Compte personnel récent : 12 testeurs pendant 14 jours avant publication |

Acteurs Apify utilisés :
- mobile.de : `topapi~mobile-de-listings-scraper`
- AutoScout24 : `crawloop~autoscout24-scraper`
- Kleinanzeigen : `apify~cheerio-scraper` avec notre extraction et un proxy résidentiel allemand
  (depuis le 05/11 ; avant : `benthepythondev~kleinanzeigen-autos-scraper`, en panne)
- Leboncoin (depuis le 23/11) : `blackfalcondata~leboncoin-car-scraper` (environ 0,59 $ les 1 000 annonces,
  proxy résidentiel français inclus, accepte un lien d'annonce)
- La Centrale (depuis le 23/11) : `memo23~lacentrale-scraper` (environ 0,80 $ les 1 000 en mode carte ;
  mode détail pour l'analyse d'un lien)
- AutoScout24 France (depuis le 23/11) : même acteur que l'Allemagne, pays `F`

Variables d'environnement :
- Render : `VERDICT_APIFY_TOKEN`, `VERDICT_CORS_ORIGINS`, `ANTHROPIC_API_KEY` (serveur uniquement, analyse IA du moteur),
  `ANTHROPIC_MODEL` (facultatif, `claude-sonnet-5-5` par défaut).
- Vercel : `NEXT_PUBLIC_API_BASE`, `BASIC_AUTH_USER`, `BASIC_AUTH_PASS`, `APIFY_TOKEN` (serveur uniquement, pour le bouton Conso),
  `PLAQUE_API_TOKEN` (serveur uniquement, pour l'outil plaque).
- GitHub (secrets Actions) : `VERDICT_APIFY_TOKEN`.

---

## 4. Journal daté

### 22/10/2026 — Fondations : le moteur qui calcule (VERDICT)
- Étude de marché : La Centrale, Argus, Autobiz (cote) ; Caradisiac (fiabilité) ; Histovec,
  carVertical (historique). Constat : trois silos, personne ne répond à « dois-je acheter CET
  exemplaire, à CE prix ». Positionnement : import Allemagne vers France, coût total posé en France.
- Scaffold du monorepo : contrats Pydantic, configuration par variables d'environnement, stockage
  abstrait, moteur de signaux d'alerte, CLI (`92c1338`).
- Module malus 2026 : barème CO2 et poids en JSON versionné, réfaction occasion 10 %/an, plafond,
  cumul ; coût total posé (prix + malus + frais d'import + remise en état) (`d15e86a`).
- Cote marché : médiane, quartiles, filtrage année/km, retrait des aberrants par IQR ; premiers
  scrapers mobile.de et AutoScout24 (`8c413f1`).
- Valeur de l'exemplaire : base marché + options − état + ajustement km (`38ec95e`).
- CLI de bout en bout + fiche de traçabilité ; cas de référence BMW 320d importée : marché FR
  22 000 €, marché DE 19 250 €, coût posé 20 426 €, marge +1 474 € (`9fcbca9`).
- Dates compatibles fuseau horaire + API FastAPI (`/evaluate`, `/evaluation/{id}`, `/health`) (`97e9465`).
- Difficultés : fichiers `init.py` au lieu de `__init__.py` ; `datetime.utcnow()` déprécié ;
  `total_pose_fr_eur` non sérialisé.

### 23/10/2026 — Récupération des annonces et premier front
- Mise à jour du site, README et chronologie de départ (`7b36a4e`, `a219771`).
- Scraping : Playwright direct sur mobile.de bloqué (« Zugriff verweigert ») ; HTML au format React
  Server Components analysé (24 annonces, médiane 22 997 €) mais pas d'appariement fiable ;
  mur de consentement contourné sans succès ; ScraperAPI gratuit refusé (403, proxys premium requis).
- **Bascule sur Apify** (`topapi/mobile-de-listings-scraper`) : 30 annonces mappées, médiane 21 820 €,
  champs riches disponibles (CO2, poids, contrôle technique, propriétaires, dommages, note de prix).
- Évaluation depuis un lien mobile.de (`0497dbf`).
- **Pivot produit** : recherche multi-sites avec score « bon plan », risques et coût posé estimé (`1812a6a`).

### 24/10/2026 — Mise en ligne
- Choix du nombre d'annonces (top N toutes sources) avec avertissement de durée (`823cf62`).
- Déploiement : `render.yaml`, Python 3.12 épinglé pour Render (`2680249`, `473ac7e`).
- Next.js mis à jour vers une version 15.x corrigée, sinon Vercel refusait le build (`7e74894`).
- API sur Render, site sur Vercel, CORS piloté par variable d'environnement, appel direct à l'API
  (le proxy Next coupait les requêtes longues).

### 25/10/2026 — DJOHN MARA GAMOS : produit et Kleinanzeigen
- Fiches « choix de la semaine » (GLA, Tiguan, X1), multi-carburant, affichage mobile, filtre de
  fraîcheur corrigé (`db8aad0`).
- Correctif : `days_max` ajouté au schéma de recherche, puis recherche résistante à un décalage
  schéma / code (`a7366ae`, `20ac3aa`).
- **Choix de la semaine dynamiques** : automatisation GitHub hebdomadaire qui produit `weekly.json`
  (`892e730`), passée à toutes les 72 h (`9fb10e0`), renommée « Bons plans en ce moment ».
- Kleinanzeigen (3e source, annonces de particuliers via Apify) renvoyait 0 annonce car ses champs sont en snake_case :
  diagnostic avec `/debug/raw`, mapping corrigé (`mileage_km`, `image_url`, `posted_date`) et
  détection d'accident par l'état déclaré (`43a0aab`).
- Thème GTA San Andreas, critères min/max, choix des sources, photos, tri, loader animé.

### 26/10/2026 — Enrichissement des fiches
- Signal compteur suspect (km/an anormal pour l'âge) + conseil d'exiger les rapports TÜV (`9dae93d`).
- Base moteurs élargie : essence BMW, THP, TDCi, CRDi, MultiJet (`4c713fb`).
- Favicon GTA (caisse dorée sur vert olive) (`a6f08b2`).
- « Points forts » au lieu d'« avantages » ; défaut et vigilance dissociés ; prix clarifié ;
  badge **MAX VALUE** violet à 35 % sous le marché (`142e240`).

### 27/10/2026 — Prix de marché, stratégie, naissance d'AutoVerdict
- **Prix du marché estimé par voiture** : régression prix = b0 + b1 × âge + b2 × km/10 000 sur le lot
  de la recherche, bornée entre 50 % et 180 % de la médiane (avant : la même médiane partout).
  « Voir plus » cumulatif, détail du coût posé (`7ef1463`).
- Docs : chronologie + stratégie go-to-market B2B (étude concurrentielle, 3 packs, prospection,
  disclaimer) (`24e0e2c`).
- Constat juridique : la lecture automatisée commerciale des sites d'annonces pose problème (CGU).
  **Décision : modèle « apporte ton annonce »** pour le public ; le scan multi-sites reste interne.
- Date de publication des annonces (tri) + mot de passe sur `/admin` par middleware (`0ef8d15`).
- **AutoVerdict** : l'accueil devient l'analyse d'un lien (`/evaluate-url`) ; l'outil de scan est
  déplacé à l'identique sur `/admin` (`8c60c73`).
- Bilan noté sur 20 : note globale + 7 critères en jauges, barres, points forts, points de vigilance,
  Crit'Air et ZFE, questions au vendeur par moteur, checklist, méthode affichée. Design refait en
  s'inspirant de LocalCan (Cascadia Mono + Inter, bleu nuit, photos de Porsche Taycan) (`235f0d9`).
- Build Vercel cassé par les types React 19 sur les refs, corrigé (`81324ba`).
- **Premier test réel** : Audi Q3 quattro 2.0 TDI (Kleinanzeigen, 2015, 183 000 km, 11 990 €) :
  12/20 « Un dossier moyen, à creuser ». Notes Annonce et Historique jugées trop généreuses et
  corrigées ; métadonnées AutoVerdict ; docs mises à jour (`28ea0d0`).
- **Base de prix de référence** par modèle : 28 modèles, environ 60 annonces chacun (mobile.de +
  AutoScout24), une cote tous carburants et une par carburant, fichier `prix-reference.json`
  régénéré par GitHub Actions et lu par le site. **Boîte d'erreur détaillée** sur l'accueil : cause
  en clair + message brut complet copiable (`a2f23d4`).
- Crédit Apify gratuit (5 $) épuisé : `Monthly usage hard limit exceeded` sur toutes les recherches.

### 27/10 → 01/11/2026 — Cadrage (sans code)
- **Cote de prix** : la base de 28 modèles est jugée insuffisante (pas de motorisation, trous pour
  les autres modèles). Cible retenue : un modèle d'estimation unique (marque, modèle, année, km,
  puissance, carburant) avec repli marque puis catégorie, qui donne toujours une estimation avec
  une fourchette et un niveau de fiabilité. Données : enregistrer chaque annonce lue + jeux publics
  (licence à vérifier). Pas encore construit.
- **Second compte Apify gratuit écarté** : interdit par les conditions d'Apify (section 4.3,
  comptes multiples), risque de suspension.
- **Alternatives à Apify** étudiées : lecture directe (gratuite, souvent bloquée par mobile.de et
  AutoScout24), acteurs facturés à l'annonce, extension Chrome pour les pros, services type
  ScraperAPI (pas plus avantageux à notre échelle), API officielles mobile.de (pros, sous contrat).
- Nom de domaine : recherche des .com libres (voir section 2).

### 01/11/2026 — Stratégie SaaS
- Décision : payer Apify (Starter 19 $/mois) ; DJOHN MARA GAMOS reste interne ; AutoVerdict devient
  un SaaS avec comptes, 2 analyses offertes, packs d'analyses payants et abonnement pro.
- `docs/STRATEGIE-SAAS.md` : offre et prix indicatifs, architecture cible (Vercel, Render payant,
  Neon, Auth.js, Stripe, Upstash, Cloudflare, Sentry), sécurité, maîtrise des coûts API, SEO,
  juridique, feuille de route en 5 phases.
- Faille identifiée : le navigateur appelle directement l'API Render (adresse publique) ; n'importe
  qui peut lancer des analyses et vider le crédit Apify. À corriger avant toute vente (phase 0).

### 02/11/2026 — Apify payé, bouton Conso, nettoyage de l'admin
- **Apify Starter souscrit** (19 $/mois, 19 $ d'usage inclus).
- **Bouton « Conso Apify »** en bas à droite de `/admin` : dépensé du mois, plafond, dépense par jour,
  projection de fin de cycle, conseil (réduire / garder / augmenter), dépense jour par jour, acteurs
  les plus coûteux. Lecture côté serveur avec `APIFY_TOKEN` (Vercel), jamais exposé au navigateur (`dc05ce9`).
- **Retrait des « Bons plans en ce moment »** de l'admin, suppression de `weekly.yml` et `weekly.json`
  (trop coûteux en crédit Apify) (`609e4cb`).
- **Date de publication** affichée sur chaque annonce de l'admin (« Publiée le … (il y a N jours) »,
  ou « non communiquée par le site ») ; lecture de la date élargie côté serveur : nombreux noms de
  champs, horodatages, « vor 3 Tagen », « Heute », champs imbriqués, exclusion des dates
  d'immatriculation et de contrôle technique (`609e4cb`).
- **« Voir 10 annonces de plus »** : la liste reste affichée pendant le chargement, les nouvelles
  annonces s'ajoutent à la suite avec un message, une erreur n'efface plus rien (`609e4cb`).
- **Base de prix** : `reference.yml` passe en **lancement manuel uniquement** (`609e4cb`).
- Décisions : passer le repo en privé ; passer Vercel en Pro avant de vendre ; appli Android plus tard
  (React Native / Expo), monétisation par crédits (paiement Google Play obligatoire dans l'appli) et
  vidéos récompensées plutôt que bannières.
- Analyse du classement de la recherche : le score part de 50, retire 0,8 point par % au-dessus du
  prix de marché estimé (et en ajoute autant en dessous), ajoute la note de prix du site (jusqu'à
  +15, fournie surtout par mobile.de), puis applique les risques. Kleinanzeigen est désavantagé :
  pas de note de prix du site, vendeurs souvent particuliers (−4), filtres année / prix / km non
  transmis à son acteur (beaucoup d'annonces écartées après coup), recherche par simples mots-clés,
  moins précise que les filtres marque / modèle des deux autres sites. Piste : classement équitable + entonnoir par site (backlog).
- Reste à faire : redéployer Render (le fichier Python a changé) ; vérifier sur une vraie recherche
  quels sites fournissent la date de publication.

### 03/11/2026 — Nouvelle note « bon plan » sur 100, équitable entre les sites
- Domaine **autoverdicts.com** (et **autoverdicts.fr**) acheté chez OVH ; serveurs DNS OVH actifs
  (`dns103.ovh.net`, `ns103.ovh.net`). Branchement sur Vercel en attente (zone DNS en cours d'activation).
- **Bug majeur trouvé** dans la lecture de Kleinanzeigen : « Unbeschädigtes Fahrzeug » contient
  « beschädigt » et « unfallfrei » contient « unfall ». Des voitures intactes étaient donc marquées
  **accidentées** (−30 points) : très probablement la principale raison de l'absence de Kleinanzeigen
  dans les résultats. Corrigé : les formes saines sont testées en premier.
- **Nouvelle note sur 100** (`engine/ranking.py`), pensée comme un chasseur de bonnes affaires
  professionnel : Prix 40, État 25, Usage 15, Fraîcheur 10, Transparence 5, Vendeur 5, avec le détail
  par critère renvoyé pour chaque annonce (`score_details`). Plafonds : accidentée 40/100 max,
  prix 40 % sous le marché 35/100 max.
- **La note de prix du site ne compte plus** (seuls mobile.de et AutoScout24 la fournissent) ; elle
  est affichée pour information. Le vendeur particulier ne coûte plus que 2 points face à un pro.
- **Annonces de plus de 30 jours écartées** (date connue). Annonces sans date gardées, fraîcheur
  notée 5/10. Le filtre de fraîcheur « Toutes » devient « 30 derniers jours ».
- **Doublons entre sites** retirés (même année, km et prix), on garde l'annonce la plus complète.
- Prix de marché estimé sur les seules annonces **non accidentées** du lot.
- Kleinanzeigen reçoit **50 % d'annonces demandées en plus**, ses filtres étant appliqués après coup.
- **Entonnoir par site** renvoyé par `/search` et affiché dans l'admin : reçues, plus de 30 jours,
  illisibles, hors critères, doublons, retenues, sans date, dans le top.
- Page admin : encadré « Comment les annonces sont choisies et notées » (méthode complète), note
  sur 100 et détail par critère sur chaque fiche, nouveaux seuils de badges (Bon plan ≥ 70,
  Correct 55-69), MAX VALUE limité à 35-40 % sous le marché.
- Tests mis à jour et ajoutés (note sur 100, doublons, fraîcheur, bug « unbeschädigt », entonnoir).
- Suppression de `scripts/build_weekly.py` (inutile depuis le retrait des bons plans hebdo) (`03a3303`).
- Incident : le `main.py` livré avait perdu deux routes (`/evaluate-from-url`, `/evaluation/{id}`) ;
  2 tests en échec, mais le push est parti car tests et envoi étaient lancés d'un seul bloc.
  Sans effet sur le site (routes non utilisées par l'accueil ni l'admin).

### 04/11/2026 — Correctif de l'API
- `main.py` complet rétabli avec les deux routes manquantes ; 56 tests au vert (`8d864c6`).
- Nouvelle règle : lancer les tests **seuls**, puis commit et push uniquement s'ils sont tous verts.
- Reste à faire : Manual Deploy sur Render (active la note sur 100 côté serveur), puis une vraie
  recherche pour vérifier l'entonnoir de Kleinanzeigen ; brancher autoverdicts.com sur Vercel.

### 05/11/2026 — Kleinanzeigen réparé (lecture et recherche)
- L'acteur tiers `benthepythondev~kleinanzeigen-autos-scraper` plantait à chaque recherche (statut
  FAILED, ville par défaut Berlin, recherche par mot-clé) et n'acceptait pas les liens d'annonce.
- Remplacé par l'acteur officiel `apify~cheerio-scraper` avec notre propre extraction et un proxy
  résidentiel allemand : la recherche ouvre la page de résultats filtrée du site (marque, modèle,
  prix, année, km), puis chaque annonce (prix, km, année, carburant, puissance, CT, état, date, vendeur).
- AutoScout24 trié par annonces les plus récentes (il renvoyait surtout des annonces de plus de 30 jours).
- Panneau Conso Apify détaillé (reste du mois, dépense par jour, par poste et par acteur).
- Script de test local `scripts/test_kleinanzeigen.py` (recherche ou annonce seule, données brutes
  dans `data/debug/`). Tests réels : Touran lu correctement, BMW X1 ≥ 2012 : 10 annonces sur 10 retenues.
- Commits `496190f`, `b730451`.

### 05/11/2026 — Rapport PDF, fiabilité des moteurs sourcée, estimation de prix, outil plaque
- **Rapport PDF** (accueil) : bouton « Télécharger le rapport (PDF) » ; le bilan est recopié dans une
  fenêtre au fond blanc mise en page pour l'A4, puis « Enregistrer au format PDF » (ordinateur et mobile).
  Les liens des sources sont imprimés en clair.
- **Fiabilité des moteurs** (`apps/web/lib/engines.ts`) : 22 moteurs ; chaque problème n'est retenu que
  s'il a au moins une source publique cliquable, avec son niveau de preuve (reconnu officiellement :
  rappel, garantie ou indemnisation du constructeur, décision de justice ; enquête presse ; retours
  d'usage), sa gravité (majeur / connu) et les années concernées. Un problème ne pénalise que les
  années concernées (un PureTech de 2023 n'est pas pénalisé pour la courroie 2013-2022). Codes moteur
  ajoutés pour l'identification par carte grise. Sources vérifiées le 05/11 : extension PureTech
  10 ans / 175 000 km, chaîne 1.5 BlueHDi (garantie 7 ans / 180 000 km), indemnisation AdBlue
  Stellantis, rappel 1.0 EcoBoost (NHTSA), chaînes EA111 1.2/1.4 TSI (Auto Bild), à-coups 1.5 TSI evo,
  accord judiciaire EA888 2e génération, rappel EA189 (KBA), 1.2 TCe H5Ft (UFC-Que Choisir),
  N47, accord judiciaire N20/N26, injecteurs OM651, 1.6 HDi, 1.5 dCi, 1.6 THP, MultiJet.
- Note Mécanique (/20) : problème majeur reconnu officiellement −4, majeur −3, connu −1,5, plafonné à −8.
  Les problèmes de moteur restent affichés sans compter dans la note bon plan /100 de l'admin.
- **Estimation du prix de marché** (`packages/core/verdict_core/engine/market_value.py`) :
  comparables du même modèle, sans accidentées, doublons ni prix aberrants, même carburant et
  puissance ±20 % quand il en reste assez ; régression sur le logarithme du prix (âge, km), pentes
  bornées, constante par la médiane, deuxième passe sans les annonces trop éloignées ; fourchette du
  quart le moins cher au quart le plus cher ; confiance élevée / moyenne / faible ; de 3 à 7
  comparables : médiane ramenée à l'âge et au km (décote standard 9 %/an, 2 %/10 000 km) ; moins de 3 :
  pas de chiffre. Utilisée par la note bon plan de l'admin (chaque annonce comparée aux autres du lot).
- **Nouvelle route API `/market-value`** : lit en direct jusqu'à 20 annonces comparables sur
  AutoScout24 et 20 sur mobile.de (années ±2, km jusqu'à 1,6× + 20 000), puis estime. L'accueil
  l'appelle juste après l'analyse : la valeur de marché, la fourchette et les 6 annonces les plus
  proches s'affichent dans le bilan (fini « non disponible pour une annonce seule »).
- Marque et modèle lus dans les données de l'annonce, sinon dans le titre
  (`verdict_core/vehicle_names.py`, gère aussi les libellés de carte grise « CLASSE C », « SERIE 3 »).
- **Outil plaque d'immatriculation** dans `/admin` : plaque → marque, modèle, version, code moteur,
  puissance, 1re immatriculation (fournisseur API Plaque Immatriculation, données SIV), puis fiabilité
  du moteur sourcée et prix du marché allemand si le kilométrage est saisi. Route serveur
  `/admin/api/plaque` protégée par le mot de passe admin ; jeton dans `PLAQUE_API_TOKEN` (Vercel).
- 73 tests au vert (11 nouveaux).
- Reste à faire : Manual Deploy Render ; ajouter `PLAQUE_API_TOKEN` dans Vercel (jeton de démo
  `TokenDemo2026B` pour essayer, puis forfait payant) ; vérifier le coût Apify d'une estimation de prix
  dans le panneau Conso.

### 06/11/2026 — Note bon plan en couleur, mot de passe sur tout le site, dossier client
- **Note bon plan sous la photo** (admin) : grand bloc « 72/100 » + badge et jauge, en couleur selon le
  seuil : vert Bon plan (≥ 70), ocre Correct (55-69), orange Moyen (< 55), rouge À éviter (accident ou
  prix suspect). Case « Pas de photo » quand l'annonce n'en a pas. Méthode de l'admin mise à jour.
- **Tout le site sous identifiant et mot de passe** (`middleware.ts`) : accueil, `/admin`, routes
  `/admin/api/*` et fichiers publics ; seuls les fichiers techniques de Next.js et l'icône restent libres.
  En ligne, si `BASIC_AUTH_USER` ou `BASIC_AUTH_PASS` manque, le site est fermé (503) au lieu d'être
  ouvert. Mot de passe pouvant contenir « : », comparaison en temps constant, pages non indexées
  (`X-Robots-Tag: noindex`). Vérifié en local : 401 sans identifiants ou avec un mauvais mot de passe.
- **Dossier client** rédigé du point de vue du client (document Claude, hors repo) : lettre de demande,
  compte rendu des 5 ateliers de cadrage (22/10 → 05/11), cahier des charges en 3 versions (V1 base,
  V2 SaaS, V3 évoluée) avec exigences numérotées, modélisation des données métier (schéma des
  entités) et règles de calcul en Python, critères de recette, planning, budget, validation.
- Reste à faire : vérifier que `BASIC_AUTH_USER` et `BASIC_AUTH_PASS` sont bien définis dans Vercel
  pour Production **avant** de pousser (sinon le site affiche « Site fermé »).

### 23/11/2026 — Marché français, moteur déduit, analyse IA de la motorisation, conso du jour
- **Rattrapage du lot du 06/11 jamais appliqué** : le dépôt s'arrêtait à `a820c6a` ; la conso du jour et
  la déduction du moteur (`powertrain.ts`) sont refaites et livrées dans ce lot.
- **Trois sources françaises** choisies : **Leboncoin** (premier site d'annonces auto en France,
  particuliers et pros), **La Centrale** (référence des professionnels, badge « bonne affaire »),
  **AutoScout24 France** (même acteur que l'Allemagne, pays `F`, aucun nouveau mapping). Écartés :
  ParuVendu et Autosphere (moins de volume, pas d'acteur Apify fiable).
- **Core** (`search_sources.py`) : marchés `MARKETS = {"de": [...], "fr": [...]}` ; lecture des formats
  Leboncoin (objet `vehicle`, puissance DIN en ch convertie en kW) et La Centrale (`energy`,
  `customerType`, puissance lue dans la version « 1.5 DCI 90 ») ; noms de modèles français
  (BMW « 320 » → « Série 3 », Mercedes « A 180 » → « Classe A ») avec contrôle du modèle dans l'annonce ;
  `fetch_ad()` lit une annonce de n'importe quel site ; recherche sans site précisé = Allemagne (inchangé).
  Nouveau champ `description` (tronqué à 2 000 caractères, non renvoyé par `/search`).
- **API** : `/search` accepte `market` ; `/evaluate-url` reconnaît leboncoin.fr, lacentrale.fr et
  autoscout24.fr ; coût posé d'une annonce française = prix seul (déjà immatriculée : ni import ni
  malus) ; `/market-value` compare une annonce française à des annonces françaises (Leboncoin + La Centrale).
- **Admin** : `components/MarketSearch.tsx` partagé ; `/admin` = Allemagne, `/admin/france` = France,
  onglets entre les deux ; même note bon plan sur 100 ; méthode et coût affiché adaptés au marché ;
  ligne « Moteur : … (confiance …) » sur chaque annonce. Outil plaque : prix comparé aux annonces
  françaises pour une plaque française.
- **Moteur déduit** (`lib/powertrain.ts`), couche 1 sans IA : code moteur → mots-clés précis du titre →
  règles marque + modèle + année + carburant + puissance (puissance lue dans le titre si absente).
  Exemples vérifiés : Clio 4 essence 90 ch 2013 → 0.9 TCe H4Bt (certaine) ; 508 RXH → 2.0 DW10 (seule
  motorisation) ; A 180 essence 2016 → 1.6 M270 ; A 180 essence 2020 → 1.33 M282 ; A 180 d → 1.5 OM607/608
  (base K9K) ; 3008 BlueHDi 130 de 2019 → 1.5 BlueHDi DV5. Niveaux de confiance : certaine, élevée, probable.
  `engines.ts` : 8 moteurs ajoutés (0.9 TCe, 1.0 TCe, M270, OM654, 2.0 DW10, 1.6 dCi R9M, 1.0 TSI, hybride
  Toyota), sans « problème » faute de source publique (points de vigilance seulement) ; mot-clé « tce 90 »
  retiré du 1.3 TCe (c'était le 0.9) ; « 180 cdi » et « cdi » retirés de l'OM651 ; un mot-clé générique
  (« dci ») s'efface devant un plus précis (« 1.6 dci »).
- **Bilan** (`scoring.ts`, `Report.tsx`) : section « Motorisation et fiabilité » avec moteur déduit, badge
  de confiance et raisonnement ; +1 en Mécanique si moteur identifié sans problème documenté ; note
  partielle si la confiance est seulement probable ; question « motorisation exacte » au vendeur si besoin ;
  textes adaptés aux annonces françaises (contrôle technique, Histovec, non-gage, pas d'import).
- **Analyse IA de la motorisation** (couche 2) : `/engine-ai` appelle Claude (`claude-sonnet-5-5`) avec
  l'outil de recherche web limité à auto-data.net, fiches-auto.fr, ultimatespecs, L'argus, Caradisiac,
  Auto Plus, Automobile Magazine, Wikipédia et ADAC (5 recherches au plus). Il raisonne par élimination
  (carburant → famille, puissance → moteur, année → génération du moteur), renvoie un JSON (code moteur,
  cylindrée, ch/kW, couple, distribution, génération, fiabilité de l'année, entretien, sources) et
  reçoit la déduction des règles comme piste. Cache 30 jours (mémoire + disque). Affiché dans le bilan
  (`EngineAI.tsx`) pour les vraies analyses seulement, pas pour l'exemple de l'accueil.
- **Conso Apify du jour** : montant du jour (heure de Paris) calculé exécution par exécution, nombre
  d'exécutions, en cours, en échec, montant de la veille, tableau « Aujourd'hui, par acteur », barre du
  jour en orange dans le graphique.
- Tests : 91 au vert (18 nouveaux : sources françaises, API France, analyse IA sans appel réseau).
  Build Next.js vérifié ; captures de `/admin/france` et du bilan avec l'analyse IA simulée.
- Reste à faire : `ANTHROPIC_API_KEY` dans Render ; Manual Deploy Render ; premier vrai lancement des
  acteurs Leboncoin et La Centrale (autoriser les acteurs dans Apify si demandé, vérifier avec
  `/debug/raw?source=leboncoin&make=Renault&model=Clio`) ; repasser le repo en privé.
- Suite (fin novembre) : lot poussé (`fcf4dbe`) et Render redéployé. Pas de clé Anthropic : décision de
  ne jamais l'activer (voir 05/12).

### 05/12/2026 — « Failed to fetch » en recherche France : réveil du serveur, recherche en tâche de fond
- **Constat** : la recherche France échoue en moins de 5 secondes avec « Failed to fetch ». Vérifié :
  Render tourne bien avec la nouvelle version (`/engine-ai` et `market` présents dans `/openapi.json`)
  et `/search` attrape toutes ses erreurs : ce n'est donc pas un bug du code mais la connexion.
  Cause retenue : **serveur Render endormi** (veille après 15 min sans requête, environ 1 min pour
  repartir, page d'attente illisible pour un appel venant du site) ; l'ancien code ne réessayait
  qu'une fois après 4 s.
- **Voyant serveur** (`lib/server.ts`, `components/ServerStatus.tsx`) dans l'admin (France et Allemagne)
  et sur l'accueil (seulement s'il n'est pas prêt) : « Réveil du serveur (jusqu'à 1 minute)… »,
  « Serveur prêt », « Serveur injoignable » + Réessayer. La page interroge `/health` toutes les 3 s
  dès l'ouverture ; recherche, analyse de lien, prix de marché et outil plaque attendent le réveil
  (2 minutes au plus) au lieu d'échouer.
- **Recherche en tâche de fond** : `/search/start` lance la recherche et répond tout de suite par un
  numéro ; le site demande `/search/status/{id}` toutes les 3 s et affiche l'avancement par site
  (« Leboncoin : terminé (12 annonces) · La Centrale : en cours… »). Plus de longue connexion ouverte
  que le réseau pourrait couper. Si le serveur redémarre pendant la recherche, message clair (404).
  `/search` est gardé (compatibilité, tests), et le site y revient si `/search/start` n'existe pas.
- **3 minutes au plus par site** (`SITE_TIMEOUT_S = 180`) : le passage Apify est arrêté au-delà
  (paramètre `timeout` d'Apify, plus de coût), le site va dans « Sites indisponibles » et les autres
  donnent leurs annonces.
- **Messages d'erreur** avec le temps écoulé et la cause probable.
- **Analyse IA masquée** quand la clé Anthropic n'est pas sur le serveur (réponse 503) : plus de bloc
  « Indisponible » dans le bilan.
- Bouton « redémarrer Render » écarté (voir décisions).
- Tests : 95 au vert (4 nouveaux : recherche en tâche de fond, recherche inconnue, avancement et délai
  par site, délai transmis à Apify). Build vérifié ; captures : voyant en réveil puis prêt, avancement
  par site, site trop lent dans « Sites indisponibles ».
- Reste à faire : Manual Deploy Render ; vérifier une recherche France réelle (temps par site, coût dans
  Conso Apify).
- Retour du propriétaire : le réveil prend « largement plus d'une minute ». Notre API démarre en moins
  d'une seconde (mesuré) : le temps vient du démarrage de la machine chez Render (offre gratuite,
  0,1 CPU). Attente portée à 5 minutes (au lieu de 2), compteur de secondes dans le voyant, textes
  « 1 à 3 minutes après une pause ». Seul remède complet : instance Starter (7 $/mois, plus de veille).


### 05/12/2026 (suite) — CORS, recentrage sur l'analyse de liens, banc d'essai sans coût Apify
- **Vraie cause du « Failed to fetch »** (console du navigateur) : le site est ouvert depuis
  `https://www.autoverdicts.fr`, absent de `VERDICT_CORS_ORIGINS` sur Render ; le serveur répondait
  (200) mais le navigateur bloquait la réponse. Corrigé dans Render : les 4 adresses autoverdicts
  (.fr/.com, avec et sans www) + l'adresse Vercel. Lots poussés : `0ea52d4`, `ad268b8`.
- **Recentrage demandé par le client** : seule l'analyse de liens (AutoVerdict) sera vendue ; l'admin
  DMG (Allemagne et France) est mis de côté.
- **Corpus et rejeu** (`replay.py`) : variable `VERDICT_APIFY_MODE` = `live` (production, défaut),
  `record` (réutilise le corpus, sinon appelle Apify et enregistre la réponse brute), `replay` (jamais
  Apify). Lecture d'une annonce (`fetch_ad`) et recherches (`search_source`) passent par cette couche.
  Liens nettoyés (paramètres de suivi, `www.`, `m.`) pour qu'une même annonce ait une seule clé.
- **`scripts/record_corpus.py`** : par site et par modèle (8 modèles courants par marché), une recherche,
  puis un échantillon varié d'annonces (modèles et carburants) passé par le parcours exact du site
  (`/evaluate-url` puis `/market-value`, qui enregistre aussi les comparables). Option `--liens` pour
  ajouter des liens de clients. `--dry-run` affiche le plan et une estimation haute du coût ; rien n'est
  racheté au second passage.
- **`scripts/bench.py`** : démarre l'API en mode rejeu, fait passer chaque annonce par le parcours du site
  (`bench.ts` : lecture, prix de marché, fusion, bilan /20, rendu du bilan) et écrit un rapport HTML :
  par site, taux de lecture (carburant, puissance, date), moteur identifié, prix de marché, note ;
  problèmes classés (erreur, alerte, info) et fiche par annonce. Code de sortie 1 s'il reste une erreur.
- Contrôles du banc : champs non lus, valeurs improbables (prix, km, année, puissance), coût posé
  incohérent avec le marché (FR = prix, DE > prix), pas d'estimation de marché ou peu de comparables,
  note manquante ou hors 0-20, moteur non identifié, voiture accidentée bien notée, plantage du bilan.
- `apps/web/lib/analysis.ts` : corps de `/market-value` et fusion du prix de marché sortis de la page
  d'accueil, pour que le site et le banc fassent exactement la même chose.
- Corpus et rapports hors Git (`data/fixtures/`, `data/bench/`) : annonces réelles (vendeurs, villes).
- Tests : 100 au vert (5 nouveaux sur le rejeu). Banc vérifié de bout en bout sur un corpus simulé.
- Reste à faire : premier enregistrement réel (petit, puis complet), lecture du rapport, corrections.
- Premier enregistrement réel (France, 3 modèles, 3 annonces par site, 200 s) et premier rapport du banc
  (commit `8fa936b`). **Bug bloquant trouvé : toute analyse d'un lien Leboncoin échouait** (HTTP 400 de
  l'acteur : `startUrls` attend des liens en texte simple, on envoyait des objets `{"url": ...}`). Corrigé
  et testé. Autres pistes à vérifier sur le corpus : liens AutoScout24 France renvoyés en `autoscout24.com`
  (donc classés Allemagne : coût d'import, comparables allemands), carburant non lu sur AutoScout24,
  date non lue sur La Centrale, écarts extrêmes avec le marché sur La Centrale.
- **Analyse du corpus réel** (`d869df4` poussé, corpus de 9 annonces envoyé) — constats et corrections :
  - **Leboncoin renvoyait une AUTRE annonce** que le lien demandé (3 sur 3 : Audi TT, Kia Sportage, Mini
    au lieu des Clio, 208 et 3008 demandées). Le client aurait reçu le bilan d'une autre voiture.
    Corrections : (1) garde-fou général, pour tous les sites : l'identifiant de l'annonce lue doit être
    celui du lien, sinon l'analyse s'arrête avec un message clair ; (2) lecture d'une annonce Leboncoin
    par un acteur dédié au détail (`silentflow~leboncoin-details-scraper-ppr`, environ 0,70 $ les 1 000),
    l'acteur de recherche en secours.
  - **AutoScout24 France classé Allemagne** : les liens sont en `autoscout24.com`. Le pays du vendeur
    (`location.countryCode`) décide maintenant : FR = annonce française (coût = prix, comparables
    français), sinon étrangère.
  - **Carburant non lu** : AutoScout24 écrit « Regular/Gasoline 91 », « Super E10 95 », « Electricity »,
    et ne le donne pas du tout sur une annonce seule. Lecture tolérante (`norm_fuel`) et, à défaut,
    déduction depuis le titre et le lien (`fuel_from_text` : « BlueHDi » = diesel, « -gasoline- » = essence…).
  - **La Centrale (lecture d'une annonce)** : titre complet (modèle commercial + version), vendeur pro lu
    via `sellerIsPro` (un concessionnaire passait pour un particulier), date de mise en ligne déduite de
    l'âge affiché, CO2 et poids lus.
  - **Prix de marché faux par mélange** : une Clio RS de 182 ch était comparée à des Clio de 75 ch
    (estimation 3 250 € pour 21 990 €). Désormais : même carburant et puissance à ± 20 % (élargie à ± 35 %),
    sinon **pas d'estimation** plutôt qu'un prix faux. Le carburant est aussi filtré dès la recherche.
  - **Banc plus fidèle** : la clé d'une recherche enregistrée inclut ses filtres (année, km, carburant) ;
    la recherche filtrée du prix de marché n'est plus confondue avec la recherche large du corpus.
  - **Moteur** : voiture électrique reconnue (« Moteur électrique, 213 ch », question sur l'état de la
    batterie) ; Clio RS (2.0 F4R et 1.6 Turbo M5Mt) ; **1.2 Turbo Hybrid 100/136 de Stellantis (EB2 Gen 3,
    à chaîne depuis 2023)**, distinct du PureTech à courroie, avec ses soucis de jeunesse d'arbre à cames
    2023-2024 sourcés (L'argus, Italpassion).
  - Banc rejoué sur le corpus : moteur identifié pour les 6 annonces lisibles (contre 2 avant) ; les
    3 annonces Leboncoin enregistrées sont bien refusées (ce n'étaient pas les bonnes).
  - Tests : 109 au vert (14 nouveaux).
- **Second passage réel** (`cbcc4f2`) : 9 annonces, **0 erreur**, 100 % lues sur les 3 sites français
  (carburant, puissance, date, moteur identifié). Leboncoin lu par l'acteur de détail : chaque annonce
  lue est bien celle du lien. Prix de marché : 7 sur 9 ; les 2 sans estimation sont deux Clio RS (182 et
  220 ch) sans comparable de puissance proche, ce qui est le comportement voulu.
  - Une recherche Leboncoin filtrée a renvoyé 0 annonce (Clio essence 2016-2020) : second essai
    automatique quand Leboncoin renvoie une recherche vide.
  - Hybrides : les vendeurs annoncent tantôt la puissance cumulée, tantôt celle du seul moteur
    thermique (Clio E-Tech 145 annoncée 90 ch) ; pour un hybride ou un électrique, le même carburant
    suffit quand la puissance ne permet pas de trouver assez de comparables.
  - **Incident** : l'archive `corpus.zip` (annonces réelles avec noms et téléphones de vendeurs) a été
    créée à la racine du repo et poussée dans `cbcc4f2`, sur un repo public. Mesures : repo à repasser
    en privé, fichier retiré de l'historique (`git commit --amend` + `push --force-with-lease`),
    `/corpus*.zip` ajouté au `.gitignore`, archives à créer désormais dans Téléchargements.
- Repo repassé en public par le propriétaire (Render ne redéploie pas un repo privé sans accès donné).
- **Corpus complet** (France + Allemagne, 48 annonces, 6 sites) : 46 lues sur 48. Les 2 échecs sont
  voulus ou externes : une annonce Leboncoin dont le site renvoie une autre annonce (sans doute retirée :
  le garde-fou l'arrête) et une annonce mobile.de introuvable (404). Constats et corrections :
  - **Moteur non identifié : 18 annonces sur 48**, ramenées à 8 (voitures anciennes ou rares). Règles
    ajoutées ou corrigées : BMW diesel quand le titre dit « 320 d » (avec espace) ou seulement « 320 »
    (M47 avant 2007, N47, B47) ; 1.4 TSI jusqu'en 2019 ; Dacia/Renault ECO-G 100 (GPL d'usine, 1.0 TCe) ;
    1.4 HDi DV4 ; Opel 1.3 CDTI ; Mercedes A 250 e (hybride rechargeable) et A 180 hybride léger depuis 2023.
  - **Carburant GPL** : « ECO-G », « BIO_ESSENCE_GPL » (La Centrale) reconnus.
  - **Comparables trop peu nombreux** pour les électriques et hybrides allemands (1 ou 2 lus) : le
    carburant n'était filtré à la source que sur La Centrale. Désormais AutoScout24 filtre le carburant
    (`fuelType`), mobile.de (`searchParams` « pw=min:max ») et La Centrale (`powerDINMin/Max`) filtrent
    la puissance à ± 35 %, pour trouver de vrais comparables aux versions rares (RS, GTI…).
  - **Kleinanzeigen** : modèle rangé « Weitere Golf » / « Weitere A-Klasse » et titre sans la marque
    (« Golf. 5. TÜV Neü ») : prix de marché impossible (422). Le modèle du site, nettoyé, sert maintenant
    de secours (`modele_site`, `clean_site_model`).
  - Message plus clair quand le site renvoie une autre annonce (annonce peut-être retirée ou vendue).
  - Écarts extrêmes restants (BMW 320d de 307 000 km, E46, Golf 6, A 180 CDI) : voitures très
    kilométrées ou anciennes, prix réellement dispersés ; à surveiller sur le prochain passage.
  - Tests : 113 au vert.
  - Prix de marché à réenregistrer : les recherches de comparables ont de nouveaux filtres (carburant,
    puissance), donc de nouvelles clés dans le corpus.
- **Troisième passage, corpus complet** (`77e5e89`) : 46 lues sur 48 (mêmes 2 annonces disparues),
  **prix de marché 42 sur 46 (91 %)**, moteur non identifié 7 (contre 18). Le filtre de puissance de
  mobile.de (`pw=min:max`) est vérifié : les comparables reçus sont tous dans la plage demandée.
  - **AutoScout24 et mobile.de renvoyaient encore tous les carburants** pour un hybride ou une électrique
    (Corsa-e : 2 comparables ; A 180 hybride : 1). mobile.de : carburant ajouté en paramètre de recherche
    (`ft=DIESEL`, `ft=ELECTRICITY`, `ft=HYBRID`…). AutoScout24 : le filtre `fuelType` était bien envoyé
    mais le banc rejouait une recherche enregistrée avant son ajout (même clé).
  - **Clé de recherche du corpus = ce qui est réellement envoyé au site** (et non plus les seuls filtres) :
    quand la façon d'interroger un site change, la recherche est refaite au lieu de rejouer une réponse
    périmée. Les recherches Leboncoin, La Centrale et Kleinanzeigen déjà enregistrées restent reprises
    (leur interrogation n'a pas changé) ; celles d'AutoScout24 et de mobile.de sont à racheter une fois.
  - Moteurs : VW 1.4 16V 75/80 ch, 1.6 MPI 102 ch, 1.6 FSI 115 ch.
  - Écarts extrêmes restants : BMW 320d de 307 000 km (+80 %), Golf 7 1.4 TSI de 2013 (+68 %), BMW E30
    de 1989 (-52 %, voiture de collection), Golf 6, E46, Corsa CDTI de 340 000 km : voitures très
    kilométrées ou anciennes, prix réellement dispersés ; pas de correction, écart affiché tel quel.
  - Tests : 114 au vert.
- **Quatrième passage** (`f4d8203`) : le filtre de carburant de mobile.de est vérifié (20 diesels sur 20,
  20 électriques sur 20, 20 hybrides sur 20). Mais le changement de clé a fait racheter les recherches de
  départ allemandes et tirer 8 nouvelles annonces par site allemand : **dépense Apify bien au-delà de
  l'estimation**. Décision : plus d'enregistrement ; tout se vérifie désormais par le banc, gratuit.
  Corpus final : 78 annonces sur 6 sites.

### 05/12/2026 (soir) — Journal des incidents, relecture du bilan, AutoVerdicts
- **Journal des incidents** (`verdict_api/incidents.py`) : chaque analyse ratée est notée (lien non
  reconnu, annonce illisible, autre annonce renvoyée, annonce incomplète, prix de marché impossible ou
  sans comparables, serveur injoignable ou plantage du bilan vus par le navigateur). Stockage persistant
  dans un stockage clé-valeur Apify (`verdict-incidents`, un enregistrement par jour, 500 au plus), car
  le disque et la mémoire de Render gratuit sont effacés à chaque mise en veille ; copie en mémoire et
  ligne `INCIDENT` dans les logs Render. Jamais d'écriture depuis les tests, le banc ou l'enregistrement.
- Côté site : `lib/incident.ts` + route serveur `/api/incident` (même origine, transmet à l'API avec le
  jeton admin, trace aussi dans les logs Vercel) ; `components/ReportBoundary.tsx` affiche un message
  clair au lieu d'une page blanche si le bilan plante, et le signale. Page **`/admin/incidents`** :
  liste filtrable par type, comptes par site, lien vers l'annonce.
- Variables : `VERDICT_ADMIN_TOKEN` (Render) et `ADMIN_API_TOKEN` (Vercel), même valeur secrète.
- **Plafond de dépense dans `record_corpus.py`** : `--max-appels` (40 par défaut), compteur affiché,
  arrêt propre au-delà.
- **Relecture du bilan avec les yeux du client** (bilans générés en rejeu sur le corpus) — corrigé :
  - photo d'annonce indisponible : plus de texte de remplacement affiché dans un cadre vide ;
  - prix très inférieur au marché (≤ -40 %) : affiché en rouge « prix anormalement bas, méfiance », note
    Prix qualifiée « Prix suspect » (et non plus « Dans le marché ») ;
  - kilométrage « très bas » sur une voiture de 29 ans à 6 900 km/an : seuil abaissé à 3 500 km/an
    au-delà de 15 ans ; preuves à demander adaptées à la France (PV de contrôle technique, Histovec) ;
  - annonce retirée (le site renvoie une autre annonce) : message « Annonce introuvable ou retirée »
    au lieu de « Récupération impossible » ;
  - critères du prix de marché accentués (« de 2016 à 2020, jusqu'à … km ») ;
  - **BMW 320i de 2018 annoncée « N20 (2011-2017) »** : un mot-clé du titre ne l'emporte plus sur
    l'année ; hors production du moteur, la déduction année + puissance décide (B38/B48).
- **Renommage AutoVerdicts** (domaine autoverdicts.fr) : titre, métadonnées, accueil, rapport PDF, FAQ ;
  description du site mise à jour (sites français et allemands).
- Tests : 115 au vert ; banc rejoué sur les 78 annonces, sans régression.

### 07/12/2026 — Recommandations du client : logo, épuration, coût en France, kilométrage
- **Logo AutoVerdicts** (`components/Logo.tsx`) : un « A » et un « V » dessinés chacun avec une voiture,
  suivis de points de suspension en feu tricolore (rouge, orange, vert). En haut de l'accueil, de l'admin,
  du bilan et du rapport PDF ; icône d'onglet refaite à partir du logo.
- **Épuration** : lien « Espace admin » retiré de l'accueil (l'admin reste à `/admin`), fausses barres de
  navigateur retirées autour du bilan, consigne PDF passée en info-bulle, ancienne page `/analyse`
  redirigée vers l'accueil.
- **Valeur de marché en Premium** : le bilan public ne cherche plus d'annonces comparables (plus d'appel
  Apify pour le prix) et affiche un encart « Offre Premium » ; la note Prix n'utilise alors que
  l'évaluation du site d'annonce. Bilan complet avec valeur de marché dans l'outil DMG :
  nouvel onglet **Analyse premium** (`/admin/premium`).
- **Carte grise au calcul officiel 2026** (`lib/couts.ts`) : puissance fiscale lue dans l'annonce
  (Leboncoin, La Centrale), sinon calculée (formule NEDC ou WLTP) ; tarif du cheval fiscal des
  18 régions ; moitié prix à 10 ans ; 13,76 € de taxes fixes ; pour une voiture importée, malus CO2 et
  malus au poids du barème de l'année de 1re immatriculation, réduits de la décote officielle par mois
  d'ancienneté, nuls avant 2015. Choix de la région dans le bilan (mémorisé), sinon fourchette nationale.
  **Coût total en fourchette basse / haute** (ex. 28 500 € en Allemagne → 29 300 à 30 480 €).
- Référence malus (`data/reference/malus/2026.json`) : grille CO2 2026 complète gramme par gramme,
  barème au poids 2026 corrigé (10 € de 1 500 à 1 699 kg…), décote officielle par mois. Les tests de
  coût d'import ont été mis à jour en conséquence.
- **Kilométrage** : un kilométrage faible n'est plus présenté comme un compteur suspect (l'usage et le
  lieu de vie font varier de 10 000 à 25 000 km par an à trajets égaux). Lecture neutre, plus de
  pénalité sur la moyenne annuelle ; l'usure est notée sur le kilométrage total.
- Tests : 116 au vert ; banc rejoué sur le corpus sans régression.

### 07/12/2026 (suite) — Nouveau logo, notes en feux tricolores, accueil explicite
- **Logo redessiné d'après les croquis du client** : un A en haut, un V en bas, une autoroute au milieu
  (les bords dépassent des lettres) et trois feux tricolores à la place des pointillés. Les dessins sont
  des **fichiers SVG modifiables par un graphiste** dans `apps/web/public/brand/` (fichier maître
  `logo-statique.svg`, variantes animées `logo.svg`, `logo-blanc.svg`, `logo-attente.svg`, mode
  d'emploi `README.md`) ; le site les affiche tels quels. Les feux s'allument au chargement ; pendant
  l'analyse, ils s'allument tour à tour. Le groupe `#autoroute` est prévu pour la future vidéo de
  présentation (voiture qui roule sur l'autoroute).
- **Visuel des notes remplacé** (les cadrans circulaires ressemblaient à d'autres sites) :
  `components/ScoreViz.tsx`. Note globale = feu tricolore (les feux défilent puis le verdict reste
  allumé), note qui monte, et route graduée de 0 à 20 sur laquelle une voiture roule jusqu'à la note.
  Critères = cartes avec les trois petits feux du logo, 20 crans qui se remplissent, verdict et
  explication (la section « Comparaison des notes », redondante, est fusionnée dedans).
  Animations au moment où le bloc apparaît ; l'état final est l'état par défaut, donc le PDF est
  toujours complet.
- **Accueil** : la grille de photos du haut de page est remplacée par un aperçu animé d'un bilan
  (feu, note, route, critères, coût en France), rejoué toutes les 9 secondes ; texte d'accroche plus
  explicite.
- Logos servis sans mot de passe (`/brand/`), logo intégré directement dans le PDF.
- **Annonce Leboncoin en ligne mais refusée** (3325519195, Peugeot 207 : l'acteur a renvoyé une Opel
  Corsa, 3253176414). Le garde-fou a bien arrêté l'analyse, mais le message disait « annonce retirée ».
  Correction : trois essais (acteur de détail, acteur de recherche, second essai de détail), seul un
  essai qui renvoie la bonne annonce est retenu ; l'erreur détaille ce que chaque essai a renvoyé, et
  le site explique que Leboncoin bloque parfois la lecture (réessayer) au lieu de parler d'annonce
  retirée.

### 07/12/2026 (soir) — Alertes ntfy et surveillance automatique
- **Incidents sur ntfy** (`verdict_core/notify.py`, `verdict_api/incidents.py`) : chaque analyse ratée
  part aussi en notification sur le téléphone (variable `VERDICT_NTFY_TOPIC` sur Render), au plus une
  fois par type et par site toutes les 30 minutes ; les liens non reconnus (erreur du visiteur) ne sont
  pas notifiés. Un clic sur la notification ouvre `/admin/incidents`.
- **Surveillance sans tester de lien à la main** (`scripts/surveillance.py`, lancée par GitHub Actions,
  `.github/workflows/surveillance.yml`, gratuit pour un dépôt public) :
  - toutes les heures, gratuit : site en ligne, quota Apify du mois (alerte à 80 %), acteurs Apify
    toujours disponibles, échecs répétés des analyses des clients sur les 2 dernières heures ;
  - chaque matin : réveil du serveur Render, puis sur chaque site une petite recherche trouve une
    annonce fraîche et la lit par son lien, comme une analyse de client (plafond de 24 appels Apify) ;
  - une alerte n'est envoyée qu'une fois puis rappelée toutes les 6 heures, un message « rétabli »
    part quand le souci disparaît ; bilan « tout va bien » le lundi ; notification aussi si la
    surveillance elle-même plante.
- Secrets GitHub : `VERDICT_APIFY_TOKEN`, `VERDICT_NTFY_TOPIC`. Tests : 120 au vert.

### 21/12/2026 — Rapport quotidien de surveillance
- Premier passage complet réel : 5 sites sur 6 OK, **mobile.de en échec à la lecture par lien**
  (« prix, kilométrage ou année absents ») alors que la recherche marche ; cause à confirmer avec
  la sortie (Output) du passage Apify.
- Le passage du matin envoie désormais **toujours un rapport** sur ntfy : chaque vérification, le coût
  approximatif en Apify, et pour chaque souci « PROBLÈME » + « COMMENT RÉPARER ». Les alertes horaires
  restent réservées aux soucis. En cas d'échec de lecture, le rapport montre ce que le site a vraiment
  renvoyé (champs, valeurs) et ce que la recherche avait lu pour la même annonce.
- **Cause mobile.de** (second passage, 14 h 40) : l'acteur `topapi~mobile-de-listings-scraper` ne
  renvoie **aucune annonce** pour un lien « auto-inserat/<nom>/<id>.html » (il le lisait le 05/12).
  Correction : second essai avec la forme classique « fahrzeuge/details.html?id=<id> », seulement si
  le premier ne renvoie rien. À confirmer par le rapport du lendemain.
- Troisième passage (14 h 53) : toujours 0 annonce avec la forme classique. **Acteur de secours pour
  lire une annonce mobile.de** : `blackfalcondata~mobile-de-scraper` (même éditeur que l'acteur de
  recherche Leboncoin), dont la page indique qu'un lien d'annonce (« details.html?id=… » ou
  « /auto-inserat/… ») renvoie cette annonce. Appelé seulement si l'acteur habituel ne renvoie rien ;
  ses champs sont ramenés au format commun (numéro d'annonce dans `listingKey`, lien dans
  `canonicalUrl`). L'essai avec la forme classique du lien est retiré.
- **Soucis de la surveillance historisés** dans le journal des incidents (type « Surveillance
  automatique », avec la marche à suivre) : la notification ouvre `/admin/incidents`, qui les montre.
- Passage de 15 h 24 : **les 6 sites OK**, mobile.de lu par l'acteur de secours. Le rapport précise
  désormais quel service a lu l'annonce (mobile.de : habituel ou secours ; Leboncoin : lecture,
  recherche en secours ou 2e essai), pour savoir quand le service habituel refonctionne.

### 27/12/2026 — mobile.de : l'acteur habituel tombe en panne
- La surveillance signale « la recherche d'annonces échoue » sur mobile.de : passage de
  `topapi~mobile-de-listings-scraper` en échec (FAILED, HTTP 400). Problème : une panne de l'acteur
  habituel arrêtait aussi la lecture d'une annonce, car le secours n'était appelé que sur un résultat
  vide, pas sur une erreur.
- Correction : en cas d'échec **ou** de résultat vide, la lecture d'une annonce et la recherche
  (prix de marché premium, outil DMG) passent par l'acteur de secours
  `blackfalcondata~mobile-de-scraper` (recherche par marque et modèle ; prix, années et kilométrage
  revérifiés ensuite). Le rapport du matin indique quand la recherche est passée par le secours.
- Page Incidents : les soucis de la surveillance sont marqués « vu par la surveillance ».
---

## 5. Registre des décisions

| Date | Décision | Pourquoi |
|---|---|---|
| 22/10 | Déterminisme d'abord, l'IA ne calcule jamais | Traçabilité, confiance, pas d'hallucination |
| 23/10 | Apify plutôt que scraping direct | mobile.de bloque les navigateurs automatisés |
| 23/10 | Pivot vers la recherche multi-sites | Plus utile que l'évaluation d'une seule annonce saisie à la main |
| 27/10 | Prix de marché par régression âge + km | La médiane unique donnait le même prix pour toutes les voitures |
| 27/10 | Modèle « apporte ton annonce » pour le public | Risque juridique du scan commercial |
| 27/10 | Fichiers livrés **complets**, jamais de morceaux | Les éditions partielles cassaient les fichiers |
| 27/10 | « Données insuffisantes » plutôt qu'un chiffre inventé | Honnêteté du bilan |
| 01/11 | Pas de second compte Apify | Interdit par les conditions d'Apify |
| 01/11 | AutoVerdict en SaaS à crédits ; DJOHN MARA GAMOS interne | Modèle économique clair, coûts maîtrisés |
| 02/11 | Apify Starter payé | Débloquer l'outil et préparer le produit |
| 02/11 | Plus aucune automatisation qui consomme Apify sans action humaine | Garder la facture sous contrôle |
| 03/11 | Note bon plan sur 100 identique pour les 3 sites, sans la note de prix du site | Kleinanzeigen était désavantagé alors qu'il a souvent les meilleures affaires |
| 03/11 | Annonces de plus de 30 jours écartées | Une vraie bonne affaire ne reste pas un mois en ligne |
| 04/11 | Tests lancés seuls avant tout commit | Un push est parti avec 2 tests en échec |
| 05/11 | Kleinanzeigen lu par Cheerio Scraper (acteur officiel) avec notre extraction | L'acteur tiers échouait à chaque recherche |
| 05/11 | Un problème moteur n'est retenu qu'avec une source publique et pour ses années | Crédibilité du bilan, pas d'affirmation invérifiable |
| 05/11 | Prix de marché calculé en direct sur annonces comparables (régression log) | Cote réaliste par âge, km, carburant et puissance, sans base figée |
| 05/11 | Comparables lus sur AutoScout24 et mobile.de seulement | Kleinanzeigen demande un proxy résidentiel plus cher |
| 05/11 | Rapport PDF par impression du navigateur | Texte sélectionnable, liens conservés, aucune librairie lourde |
| 05/11 | Outil plaque réservé à l'admin, fournisseur SIV payant à la requête | Pas de donnée plaque gratuite et légale ; coût maîtrisé |
| 06/11 | Tout le site sous mot de passe, fermé si les identifiants manquent | Prudence tant que le produit n'est pas lancé |
| 06/11 | Couleurs de la note : vert, ocre, orange, rouge | Lecture immédiate de la qualité de l'affaire |
| 23/11 | Sources françaises : Leboncoin, La Centrale, AutoScout24 France | Les deux plus gros volumes d'occasion en France + un site déjà branché (aucun nouveau mapping) |
| 23/11 | Annonce française : comparables français, coût = prix seul | Voiture déjà immatriculée en France : pas d'import ni de malus à l'achat |
| 23/11 | Un seul composant de recherche pour les deux marchés | Même méthode et même note pour l'Allemagne et la France, une seule source de vérité |
| 23/11 | Moteur déduit par règles avant toute IA (code → titre → marque/année/carburant/puissance) | Gratuit, instantané, explicable ; confiance affichée |
| 23/11 | L'IA identifie et explique le moteur, avec sources, mais ne calcule aucune note (précise la décision du 22/10) | Raisonnement de motoriste sur des fiches techniques ; les notes restent déterministes |
| 23/11 | Recherche IA limitée à des sites de fiches techniques, résultat en cache 30 jours | Fiabilité des sources et coût maîtrisé (une voiture identique n'est payée qu'une fois) |
| 23/11 | Pas d'analyse IA sur l'exemple de l'accueil | Il s'affiche à chaque visite : ce serait payer à chaque visiteur |
| fin 11 | Pas de clé Anthropic : l'analyse IA reste inactive et masquée | Choix du propriétaire ; la déduction par règles suffit |
| 05/12 | Réveil automatique du serveur + voyant, plutôt qu'un bouton « redémarrer Render » | Un serveur endormi se réveille à la première requête ; redémarrer ne va pas plus vite, coupe les recherches en cours et demanderait une clé API Render (contrôle total du compte) dans Vercel |
| 05/12 | Recherche en tâche de fond avec avancement par site | Plus de longue connexion qui peut être coupée ; on voit quel site est lent |
| 05/12 | 3 minutes au plus par site, passage Apify arrêté au-delà | Un site lent ne bloque plus les autres et ne coûte plus au-delà |
| 05/12 | Seule l'analyse de liens est vendue ; admin DMG mis de côté | Demande du client, qui paie pour cette fonction |
| 05/12 | Tester sur un corpus d'annonces réelles enregistré une fois, puis rejoué sans Apify | Trouver les bugs de lecture et d'analyse sur des centaines de cas pour quelques dollars, une seule fois |
| 05/12 | Corpus gardé hors Git | Contient des données réelles de vendeurs |
| 05/12 | Toute annonce lue doit avoir l'identifiant du lien demandé, sinon l'analyse s'arrête | Ne jamais noter la mauvaise voiture |
| 05/12 | Pas d'estimation de prix plutôt qu'une estimation sur des voitures différentes | Un prix faux est pire qu'une absence de prix pour le client |
| 05/12 | Journal des incidents stocké chez Apify (clé-valeur) | Persistant malgré la mise en veille de Render, sans nouveau compte ni service |
| 05/12 | Nom public : AutoVerdicts | Aligné sur le nom de domaine |
| 07/12 | Valeur de marché réservée au Premium (outil DMG) | Demande du client ; supprime aussi le coût Apify par analyse publique |
| 07/12 | Carte grise calculée dans le navigateur, en fourchette | Barèmes publics fixes ; la région change le montant sans rappeler le serveur |
| 07/12 | Surveillance par GitHub Actions + alertes ntfy | Gratuit (dépôt public), tourne même quand Render dort ; la sonde quotidienne trouve elle-même une annonce à lire |
| 07/12 | Leboncoin : jusqu'à 3 essais de lecture d'une annonce | Lecture parfois bloquée par Leboncoin ; un appel de plus seulement en cas d'échec |
| 07/12 | Kilométrage : lecture neutre, sans pénalité annuelle | Demande du client : faible kilométrage ≠ compteur trafiqué |
| 05/12 | Pas de « ping » extérieur pour empêcher la veille Render | Render le considère comme un abus de l'offre gratuite ; la vraie solution est l'instance Starter (7 $/mois) |

---

## 6. Journal des difficultés

| Date | Problème | Cause | Solution |
|---|---|---|---|
| 22/10 | `ImportError` au scaffold | Fichiers nommés `init.py` au lieu de `__init__.py` | Renommage |
| 22/10 | `datetime.utcnow()` déprécié | Python 3.12 | `datetime.now(timezone.utc)` |
| 22/10 | `total_pose_fr_eur` non sérialisé | Méthode simple non exposée | `@computed_field @property` |
| 22/10 | Build pnpm bloqué (sharp) | Builds ignorés par défaut | `pnpm approve-builds` |
| 23/10 | mobile.de bloque le scraping | Protection anti-robot | Bascule Apify |
| 23/10 | ScraperAPI 403 | Offre gratuite sans proxys premium | Abandon, Apify |
| 24/10 | Build Vercel refusé | Version de Next.js vulnérable | Montée de version |
| 24/10 | Recherche KO en ligne | CORS non configuré sur Render | `VERDICT_CORS_ORIGINS` + Manual Deploy |
| 24/10 | `ECONNRESET` sur `/search` | Proxy Next sur requêtes longues | Appel direct de l'API |
| 25/10 | `days_max` introuvable | Schéma non déployé sur Render | **Render ne redéploie pas tout seul** + code résistant |
| 25/10 | Kleinanzeigen renvoie 0 annonce | Champs en snake_case | Diagnostic `/debug/raw`, mapping adapté |
| 27/10 | Éditions partielles qui cassent les fichiers | Morceaux de code ambigus | Règle : fichiers complets uniquement |
| 27/10 | « Prix du marché » identique partout | Médiane unique | Régression prix ~ âge + km |
| 26-27/10 | Push refusé | Le dépôt distant avait un commit de l'automatisation hebdo | `git pull --rebase` avant `git push` |
| 27/10 | Toutes les recherches échouent sans message | Crédit Apify épuisé + écran vide sans état d'erreur | État vide explicite, puis Apify payé le 02/11 |
| 27/10 | `/analyse` : « fetch failed » | Endpoint `/evaluate-url` inexistant | Endpoint ajouté |
| 27/10 | Build Vercel : `RefObject<HTMLInputElement \| null>` | Types React 19 plus stricts | Type du ref élargi |
| 27/10 | Notes trop généreuses sur annonce incomplète | Formules Annonce / Historique | Annonce = 18 × taux de complétude ; Historique noté avec au moins 2 éléments |
| 27/10 | Erreurs d'analyse incompréhensibles | Message générique | Boîte d'erreur : cause en clair + message brut copiable |
| 02/11 | `git add` : « pathspec did not match » | Dossier créé en `admin/conso` au lieu de `admin/api/conso` | `Move-Item` vers le bon dossier |
| 02/11 | Bons plans hebdo trop coûteux | Automatisation qui lit des centaines d'annonces | Suppression de `weekly.yml` et de la section |
| 02/11 | Onglet Zone DNS d'OVH proposant de « commander » une zone, puis erreur 400 « already exists » | Domaine tout juste acheté, zone en cours d'activation | Ne rien commander, attendre ; serveurs DNS OVH vérifiés |
| 03/11 | Voitures intactes de Kleinanzeigen marquées accidentées | « unbeschädigt » contient « beschädigt », « unfallfrei » contient « unfall » | Formes saines testées en premier + test automatique |
| 03/11 | 2 tests API en échec après push (`/evaluate-from-url`, `/evaluation/{id}` en 404) | Routes oubliées dans le `main.py` livré | `main.py` complet rétabli (04/11) ; tests lancés avant tout commit |
| 05/11 | Analyse d'un lien Kleinanzeigen : erreur 502 | L'acteur Kleinanzeigen n'accepte pas les liens d'annonce | Lecture par Cheerio Scraper |
| 05/11 | Cheerio Scraper : 403 « full-permission-actor-not-approved » | Acteur à autoriser dans la console Apify | Autorisation donnée dans Apify |
| 05/11 | Attributs Kleinanzeigen mal lus | Le libellé est un nœud texte, pas une balise | Libellé = texte complet moins la valeur |
| 05/11 | Rapport PDF aux couleurs de l'écran (texte pâle) | Le style du bilan, recopié dans la page, écrasait le style d'impression | Règle d'impression plus prioritaire, vérifiée sur un PDF généré |
| 06→23/11 | Conso du jour et moteur déduit absents du site | Lot du 06/11 livré mais jamais collé ni poussé (`git status` vide, GitHub à `a820c6a`) | Lot refait et intégré à la livraison du 23/11 ; vérifier `git log -1` après chaque push |
| 23/11 | Claude ne pouvait plus lire le repo | Repo passé en privé ; le connecteur GitHub ne voyait que les repos publics | Repo repassé en public le temps de la session (ou donner l'accès au repo à l'appli Claude dans GitHub) |
| 23/11 | « TCe 90 » reconnu comme un 1.3 TCe | Mot-clé « tce 90 » rangé par erreur dans le 1.3 TCe | Mot-clé retiré, fiche 0.9 TCe créée |
| 23/11 | « A 180 CDI » reconnu comme un OM651 | Mots-clés « 180 cdi » et « cdi » trop larges | Retirés ; règle Mercedes 160/180 diesel → 1.5 OM607/608 |
| 23/11 | BMW « 320 » ou Mercedes « A 180 » introuvables sur les sites français | Ces sites classent par série (« Série 3 », « Classe A ») | Traduction du modèle + contrôle du modèle dans l'annonce |
| 05/12 | Recherche France : « Failed to fetch » en moins de 5 s | Serveur Render endormi : page d'attente illisible pour le site, un seul nouvel essai après 4 s | Réveil automatique avec voyant, recherche en tâche de fond, délai par site |
| 05/12 | Analyse d'un lien Leboncoin : HTTP 502 (« Input is not valid: Field input.startUrls ») | L'acteur attend `startUrls` en liste de textes, pas d'objets `{"url"}` (trouvé par le banc d'essai) | Liens envoyés en texte simple + test |
| 05/12 | Leboncoin : le bilan portait sur une autre voiture que le lien | L'acteur de recherche, avec un lien d'annonce, renvoie une autre annonce | Garde-fou d'identifiant pour tous les sites + acteur de détail Leboncoin |
| 05/12 | Annonces AutoScout24 France facturées comme des imports | Liens en autoscout24.com, classés Allemagne | Pays du vendeur lu dans l'annonce |
| 05/12 | `corpus.zip` (données de vendeurs) poussé sur le repo public | Archive créée à la racine du repo, `git add -A` | Repo en privé, fichier retiré de l'historique, `/corpus*.zip` ignoré, archive créée hors du repo |
| 05/12 | Prix de marché d'une Clio RS estimé à 3 250 € | Repli sur toutes les puissances quand il manquait des comparables proches | Pas d'estimation plutôt qu'un mélange de puissances ou de carburants |
| 05/12 | Voyant « Serveur injoignable » alors que le serveur répondait | Site ouvert depuis www.autoverdicts.fr, adresse absente de `VERDICT_CORS_ORIGINS` (console : « blocked by CORS policy ») | Les 4 adresses autoverdicts + Vercel ajoutées sur Render |

---

## 7. Coûts mensuels (au 05/11/2026)

| Poste | Coût | Statut |
|---|---|---|
| Apify Starter | 19 $/mois (19 $ d'usage inclus) | Payé depuis le 02/11 |
| Vercel | 0 $ (Hobby) → 20 $/mois (Pro) | Pro à prendre avant toute vente |
| Render | 0 $ → environ 7 $/mois | Offre payante conseillée pour le SaaS (pas de mise en veille) |
| Google Play | 25 $ une seule fois | Payé |
| Apple Developer | 99 $/an | Pas encore |
| Noms de domaine (OVH) | autoverdicts.com + autoverdicts.fr, environ 10 à 15 €/an chacun | Achetés le 02/11 |
| API plaque (SIV) | 0 $ (10 requêtes/mois) à 59 $/mois (600 requêtes), dépassement 0,01 $ | Pas encore souscrit |
| API Claude (analyse IA du moteur) | À l'usage : 10 $ les 1 000 recherches web + texte traité, soit quelques centimes par voiture nouvelle ; 0 en cache | À activer (`ANTHROPIC_API_KEY` sur Render) |

---

## 8. État actuel (05/12/2026)

- Voyant du serveur et réveil automatique ; recherche en tâche de fond avec avancement par site.

- Tout le site protégé par identifiant et mot de passe (depuis le 06/11).
- Liens d'annonces français acceptés (Leboncoin, La Centrale, AutoScout24 France) en plus des allemands.
- Moteur déduit par règles dans le bilan et l'admin ; analyse IA de la motorisation dans le bilan
  (active dès que `ANTHROPIC_API_KEY` est sur Render).
- `/admin/france` : recherche sur le marché français, mêmes filtres et même note que `/admin`.
- Bouton Conso Apify : dépense du jour, de la veille et par acteur, en plus du mois.
- Accueil AutoVerdict en ligne : analyse de lien, bilan sur 20, prix de marché estimé en direct avec
  fourchette et annonces comparables, fiabilité du moteur sourcée, rapport PDF, boîte d'erreur détaillée.
- Outil plaque d'immatriculation dans `/admin` (en attente du jeton `PLAQUE_API_TOKEN`).
- `/admin` (DJOHN MARA GAMOS) : recherche multi-sites avec note bon plan sur 100 équitable entre les
  sites, méthode affichée, entonnoir par site, date de publication, annonces de plus de 30 jours
  écartées, « 10 de plus » qui conserve la liste, bouton Conso Apify.
- Base de prix de référence prête mais jamais générée (à lancer à la main depuis l'onglet Actions).
- Apify payé. Kleinanzeigen réparé. **Render à redéployer** après chaque push touchant l'API.
- Domaine autoverdicts.com acheté, pas encore branché.

### Avancement de la phase 0 (voir STRATEGIE-SAAS.md)
- [x] Apify Starter
- [x] Page Consommation dans l'admin
- [x] Automatisations coûteuses arrêtées
- [ ] Plafond de dépense réglé dans Apify (Billing > Limits)
- [ ] Repo passé en privé (fait puis repassé en public le 23/11 pour la session : à refermer)
- [ ] Route serveur + clé secrète vers Render (fin des appels directs du navigateur)
- [ ] Liste blanche des sites + CORS limité
- [x] Domaine acheté (autoverdicts.com, autoverdicts.fr)
- [ ] Domaine branché sur Vercel, Cloudflare, Vercel Pro
- [ ] Double authentification sur tous les comptes

---

## 9. Backlog

- [x] Classement équitable entre les sites + entonnoir par site (03/11).
- [ ] Intégrer les défauts connus du moteur à la note bon plan (base moteurs à porter côté serveur).
- [ ] Brancher autoverdicts.com sur Vercel + `VERDICT_CORS_ORIGINS` sur Render ; .fr redirigé vers le .com.
- [x] Modèle d'estimation de prix (année, km, puissance, carburant) avec fourchette et fiabilité (05/11).
- [ ] Enregistrement de chaque annonce lue (base Neon) : alimente la cote et l'historique.
- [ ] Mode saisie manuelle (compléter une annonce, base du Premium).
- [ ] Scoring vendeur (ancienneté du compte, nombre d'annonces, joker de méfiance).
- [ ] Comptes (Google + e-mail), crédits, Stripe, pages légales.
- [x] Rapport PDF téléchargeable (05/11).
- [x] Fiabilité des moteurs avec sources et niveaux de preuve (05/11).
- [x] Outil plaque d'immatriculation dans l'admin (05/11, fournisseur à souscrire).
- [ ] Étendre la base moteurs (Toyota, Hyundai/Kia essence, Opel, Volvo, Mazda...) avec sources.
- [x] Marché français dans l'admin et liens français dans le bilan (23/11).
- [x] Déduction du moteur par règles + analyse IA de la motorisation avec sources (23/11).
- [ ] Reporter dans `engines.ts` (avec sources) les problèmes que l'analyse IA trouve souvent.
- [ ] Ajouter les règles de déduction d'autres modèles courants (Opel avant 2019, Toyota essence, Hyundai/Kia essence, Fiat essence).
- [ ] SEO : rendu serveur de l'accueil, calculateurs gratuits (malus, import, Crit'Air), pages moteurs.
- [ ] Historique véhicule : lien carVertical / Histovec avec le VIN.
- [ ] Appli Android (puis iOS), crédits via Google Play, vidéos récompensées.

---

## 10. Modèle à recopier pour chaque nouvelle session

### [JJ/MM/AAAA] — [titre court]
- Fait : ... (avec les numéros de commit)
- Décisions : ... (à reporter aussi section 5)
- Difficultés : ... (à reporter aussi section 6)
- Reste à faire : ...
