import pytest
from fastapi.testclient import TestClient

from app.api.offers import get_offer_service
from app.game.bodies import body_for, sprite_path
from app.game.rarity import Rarity
from app.main import app
from app.mcp.client import McpError
from app.services.offers import InvalidLocation, MockOfferService, OfferPool, SearchParams
from tests.test_spin_api import FixedPool

client = TestClient(app)

BODY = {
    "pickup_location_id": "BRANCH:11",
    "pickup_date": "2026-12-02",
    "return_date": "2026-12-05",
}


def play(seed: int) -> dict:
    response = client.post("/api/slot", json={**BODY, "seed": seed})
    assert response.status_code == 200
    return response.json()


def test_round_has_three_reels_and_a_verdict(seeds_allowed):
    data = play(7)
    pool = MockOfferService().get_pool(SearchParams("BRANCH:11", None, None, None))
    assert data["seed"] == 7
    assert data["offer_matrix_id"] == pool.offer_matrix_id
    assert len(data["reels"]) == 3
    valid = {c.offer_id for c in pool.cars}
    for reel in data["reels"]:
        assert reel["car"]["offer_id"] in valid
        body = body_for(reel["car"]["group_type"])
        assert reel["body"] == body.value
        assert reel["sprite"] == sprite_path(body, Rarity(reel["rarity"]))


def test_verdict_is_decided_by_the_server_from_the_rarities(seeds_allowed):
    outcomes = {play(seed)["won"] for seed in range(100)}
    assert outcomes == {True, False}  # beides kommt vor
    for seed in range(100):
        data = play(seed)
        same = len({r["rarity"] for r in data["reels"]}) == 1
        assert data["won"] == same
        if data["won"]:
            assert data["prize"] in data["reels"]
        else:
            assert data["prize"] is None


def test_odds_and_win_chance_are_part_of_the_answer(seeds_allowed):
    data = play(1)
    assert data["odds"] == {"common": 60, "rare": 30, "epic": 10}
    assert data["win_chance"] == 24.4
    assert data["win_share"] == {"common": 88.5, "rare": 11.1, "epic": 0.4}


def test_same_seed_same_round(seeds_allowed):
    assert play(42) == play(42)


def test_seed_is_forbidden_by_default():
    assert client.post("/api/slot", json={**BODY, "seed": 1}).status_code == 403


def test_without_seed_the_server_rolls():
    seeds = {client.post("/api/slot", json=BODY).json()["seed"] for _ in range(10)}
    assert len(seeds) > 1


def test_single_spin_endpoint_still_works(seeds_allowed):
    response = client.post("/api/spin", json={**BODY, "seed": 3})
    assert response.status_code == 200
    assert set(response.json()) >= {"rarity", "car", "body", "sprite", "seed", "offer_matrix_id", "odds"}


@pytest.mark.parametrize("change", [
    {"pickup_date": "2026-12-05", "return_date": "2026-12-02"},
    {"pickup_time": "25:00"},
    {"driver_age": 17},
])
def test_invalid_input_is_rejected(change):
    assert client.post("/api/slot", json={**BODY, **change}).status_code == 422


def test_empty_pool_is_404():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(OfferPool([], "M1"))
    assert client.post("/api/slot", json=BODY).status_code == 404


def test_unknown_location_is_422():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(error=InvalidLocation("nope"))
    assert client.post("/api/slot", json=BODY).status_code == 422


def test_sixt_server_error_is_502():
    app.dependency_overrides[get_offer_service] = lambda: FixedPool(error=McpError("down"))
    assert client.post("/api/slot", json=BODY).status_code == 502
