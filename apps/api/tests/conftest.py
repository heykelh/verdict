"""Les tests n'ecrivent jamais dans le journal des incidents de production (stockage Apify)."""
import pytest


@pytest.fixture(autouse=True)
def _journal_incidents_coupe(monkeypatch):
    monkeypatch.setenv("VERDICT_INCIDENTS", "off")
