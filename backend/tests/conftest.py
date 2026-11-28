"""Gemeinsame Fixtures für die API-Tests."""
import pytest

from app.main import app


@pytest.fixture
def seeds_allowed(monkeypatch):
    """Erlaubt Clients, den Seed eines Spins vorzugeben (sonst 403)."""
    monkeypatch.setenv("ALLOW_SPIN_SEED", "1")


@pytest.fixture(autouse=True)
def clean_overrides():
    """Entfernt nach jedem Test die ersetzten Services, damit Tests sich nicht beeinflussen."""
    yield
    app.dependency_overrides.clear()
