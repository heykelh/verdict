"""Types marche, purs (aucune I/O). Partages par le moteur et les scrapers."""
from __future__ import annotations

from pydantic import BaseModel, Field

from .contracts import Pays


class Comparable(BaseModel):
    source: str
    url: str | None = None
    prix_eur: float
    km: int
    annee: int
    motorisation: str | None = None
    co2_gkm: int | None = None
    masse_kg: int | None = None
    pays: Pays = Pays.de


class SearchCriteria(BaseModel):
    marque: str
    modele: str
    motorisation: str | None = None
    annee: int
    km: int
    annee_tol: int = 1
    km_tol: int = 20000


class MarketStats(BaseModel):
    count: int
    median_eur: float
    p25_eur: float
    p75_eur: float
    min_eur: float
    max_eur: float


class Candidate(BaseModel):
    source: str
    url: str | None = None
    titre: str | None = None
    image: str | None = None
    prix_eur: float
    km: int
    annee: int
    carburant: str | None = None
    puissance_kw: int | None = None
    price_rating: str | None = None
    has_damage: bool | None = None
    hu_ok: bool | None = None
    seller_type: str | None = None
    previous_owners: int | None = None
    co2_gkm: int | None = None
    masse_kg: int | None = None
    # Carte grise : puissance fiscale donnee par l'annonce (sites francais) et mois de 1re immatriculation.
    cv_fiscaux: int | None = None
    mois_immat: int | None = None
    ecart_marche_pct: float | None = None
    prix_marche_estime_eur: float | None = None
    # Fourchette du marche (quart le moins cher / quart le plus cher), nombre de comparables, confiance.
    prix_marche_bas_eur: float | None = None
    prix_marche_haut_eur: float | None = None
    prix_marche_n: int | None = None
    prix_marche_confiance: str | None = None
    marque: str | None = None
    modele: str | None = None
    date_annonce: str | None = None
    # Texte de l'annonce (tronque) : sert a l'identification du moteur, pas a la note.
    description: str | None = None
    cout_pose_estime_eur: float | None = None
    risks: list[str] = Field(default_factory=list)
    score: float = 0.0
    # Detail de la note « bon plan » sur 100 : prix, etat, usage, fraicheur, transparence, vendeur.
    score_details: dict[str, float] = Field(default_factory=dict)
