from collections import Counter

import pytest
from fastapi.testclient import TestClient

from app.api.offers import get_offer_service
from app.cache import TTLCache
from app.game.bodies import body_for, sprite_path
from app.game.rarity import WEIGHTS, Rarity, assign_tiers
from app.main import app
from app.mcp.client import McpError
from app.services.offers import (InvalidLocation, McpOfferService, MockOfferService, OfferPool,
                                 SearchParams)
from tests.test_offer_pool import PagedFakeMcp

client = TestClient(app)

BODY = {
    "pickup_location_id": "BRANCH:11",
    "pickup_date": "2026-12-02",
    "return_date": "2026-12-05",
}


@pytest.fixture
def seeds_allowed(monkeypatch):
    monkeypatch.setenv("ALLOW_SPIN_SEED", "1")


@pytest.fixture(autouse=True)
def clean_overrides():
    yield
    app.dependency_overrides.clear()


def mock_pool():
    return MockOfferService().get_pool(SearchParams("BRANCH:11", None, None, None))


def test_spin_returns_a_complete_result(seeds_allowed):
    response = client.post("/api/spin", json={**BODY, "seed": 7})
    assert response.status_code == 200
    data = response.json()
    pool = mock_pool()

    assert data["seed"] == 7
    assert data["offer_matrix_id"] == pool.offer_matrix_id
    assert data["odds"] == {"common": 60, "rare": 30, "epic": 10}
    # Das gezogene Auto stammt aus dem Pool und seine Seltenheit passt zu seinem Preis.
    assert data["car"]["offer_id"] in {c.offer_id for c in pool.cars}
    tiers = assign_tiers(pool.cars)
    assert data["car"]["offer_id"] in {c.offer_id for c in tiers[Rarity(data["rarity"])]}
    # Karosserie und Sprite gehören zusammen.
    body = body_for(data["car"]["group_type"])
    assert data["body"] == body.value
    assert data["sprite"] == sprite_path(body, Rarity(data["rarity"]))


def test_same_seed_gives_the_same_spin(seeds_allowed):
    first = client.post("/api/spin", json={**BODY, "seed": 123}).json()
    second = client.post("/api/spin", json={**BODY, "seed": 123}).json()
    assert first == second


def test_without_seed_the_server_rolls_and_reports_the_seed():
    results = [client.post("/api/spin", json=BODY).json() for _ in range(30)]
    assert all(isinstance(r["seed"], int) for r in results)
    assert len({r["car"]["offer_id"] for r in results}) > 1


def test_client_cannot_choose_the_seed_by_default():
    response = client.post("/api/spin", json={**BODY, "seed": 1})
    assert response.status_code == 403


def test_all_three_rarities_show_up_over_many_spins(seeds_allowed):
    counts = Counter(
        client.post("/api/spin", json={**BODY, "seed": s}).json()["rarity"] for s in range(300))
    assert set(counts) == {r.value for r in Rarity}
    assert counts["common"] > counts["rare"] > counts["epic"]
    assert WEIGHTS[Rarity.COMMON] > WEIGHTS[Rarity.RARE] > WEIGHTS[Rarity.EPIC]


@pytest.mark.parametrize("change", [
    {"pickup_location_id": ""},
    {"pickup_date": "nicht-ein-datum"},
    {"pickup_date": "2026-12-05", "return_date": "2026-12-02"},         # Rückgabe vor Abholung
    {"pickup_date": "2026-12-02", "return_date": "2026-12-02",
     "pickup_time": "18:00", "return_time": "10:00"},                    # selber Tag, Zeit rückwärts
    {"pickup_time": "25:00"},
    {"driver_age": 17},
    {"seed": -1},
])
def test_invalid_input_is_rejected(change):
    assert client.post("/api/spin", json={**BODY, **change}).status_code == 422


def test_missing_required_field_is_rejected():
    body = {k: v for k, v in BODY.items() if k != "pickup_date"}
    assert client.post("/api/spin", json=body).status_code == 422


class FixedPool:
    """Service, der einen festen Pool liefert (oder einen Fehler wirft)."""

    def __init__(self, pool=None, error=None):
        self.pool, self.error = pool, error

    def get_pool(self, search):
        if self.error:
            raise self.error
        return self.pool


def test_empty_pool_is_404():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(OfferPool([], "M1"))
    assert client.post("/api/spin", json=BODY).status_code == 404


def test_unknown_location_is_422():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(error=InvalidLocation("nope"))
    assert client.post("/api/spin", json=BODY).status_code == 422


def test_sixt_server_error_is_502():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(error=McpError("down"))
    response = client.post("/api/spin", json=BODY)
    assert response.status_code == 502
    assert "down" in response.json()["detail"]


def test_full_path_with_fake_mcp_asks_the_server_only_once(seeds_allowed):
    # Standort -> 5 Seiten Pool -> Spin. Der zweite Spin kommt aus dem Cache.
    fake = PagedFakeMcp(total_pages=12)
    service = McpOfferService(fake, selection_cache=TTLCache(600), pool_cache=TTLCache(300))
    app.dependency_overrides[get_offer_service] = lambda: service

    first = client.post("/api/spin", json={**BODY, "seed": 1})
    second = client.post("/api/spin", json={**BODY, "seed": 2})

    assert first.status_code == second.status_code == 200
    assert len(fake.offer_calls()) == 5  # Seiten 1, 3, 6, 9, 12 nur beim ersten Spin
    assert first.json()["offer_matrix_id"] == "M1"
    assert first.json()["car"]["offer_id"].startswith("P")
