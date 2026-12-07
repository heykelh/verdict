import json
from pathlib import Path

from verdict_core.contracts import ImportCosts
from verdict_core.engine.tco import build_tco

REPO_ROOT = Path(__file__).resolve().parents[3]
MALUS_2026 = json.loads(
    (REPO_ROOT / "data" / "reference" / "malus" / "2026.json").read_text(encoding="utf-8")
)


def test_bmw_320d_importee_4_ans():
    # 320d : CO2 120 g/km (palier exact 310), masse 1600 kg, diesel, 4 ans
    costs = ImportCosts(coc_eur=250, controle_technique_fr_eur=90,
                        immatriculation_eur=500, transport_eur=800)
    res = build_tco(
        prix_de_eur=18000, co2_gkm=120, masse_kg=1600, carburant="diesel",
        annees_depuis_1re_immat=4, malus_ref=MALUS_2026,
        import_costs=costs, remise_en_etat_eur=800,
    )
    # Bareme officiel de decote : 48 mois -> 33 %. CO2 310 -> 207,7 ; masse (1600-1500)*10 = 1000 -> 670
    assert res.tco.malus_co2_eur == 207.7
    assert res.tco.malus_poids_eur == 670.0
    assert res.co2_approx is False
    # 18000 + 207,7 + 670 + 1640 (import) + 800 (remise)
    assert res.total_pose_fr_eur == 21317.7


def test_ref_2026_parse():
    assert MALUS_2026["co2"]["seuil_gkm"] == 108
    assert MALUS_2026["poids"]["seuil_kg"] == 1500
