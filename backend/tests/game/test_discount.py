"""Spielbonus: Höhe, Obergrenze, Signatur, und der Weg vom Gewinn bis in die Zusammenfassung."""
import time

import pytest
from fastapi.testclient import TestClient

from app.game import discount
from app.game.discount import BONUS_PERCENT, MAX_BONUS, InvalidProof, bonus_amount, sign_win, verify
from app.game.rarity import Rarity
from app.main import app
from tests.test_bookings import DRIVER, SEARCH

client = TestClient(app)
BODY = {"pickup_location_id": "BRANCH:11", "pickup_date": "2026-12-02", "return_date": "2026-12-05"}


# --- Höhe -------------------------------------------------------------------------------------

@pytest.mark.parametrize("rarity,percent", [(Rarity.COMMON, 5), (Rarity.RARE, 10), (Rarity.EPIC, 20)])
def test_the_bonus_depends_on_the_rarity_only(rarity, percent):
    assert BONUS_PERCENT[rarity] == percent
    assert bonus_amount(rarity, 100.0) == percent


def test_the_bonus_is_capped():
    assert bonus_amount(Rarity.EPIC, 10_000.0) == MAX_BONUS


def test_the_bonus_is_never_higher_than_the_price_and_never_negative():
    assert bonus_amount(Rarity.EPIC, 0.0) == 0.0
    assert 0 <= bonus_amount(Rarity.EPIC, 3.0) <= 3.0


def test_amounts_are_rounded_to_cents():
    assert bonus_amount(Rarity.COMMON, 33.33) == 1.67


# --- Signatur ---------------------------------------------------------------------------------

def test_a_signed_win_verifies_for_its_car():
    bonus, proof = sign_win("OFFER-1", Rarity.RARE, 200.0, "EUR")
    assert verify(proof, "OFFER-1") == bonus and bonus.amount == 20.0


def test_a_proof_for_another_car_is_refused():
    _, proof = sign_win("OFFER-1", Rarity.EPIC, 200.0, "EUR")
    with pytest.raises(InvalidProof, match="different car"):
        verify(proof, "OFFER-2")


def test_an_expired_proof_is_refused():
    _, proof = sign_win("OFFER-1", Rarity.EPIC, 200.0, "EUR", now=time.time() - 2 * 3600)
    with pytest.raises(InvalidProof, match="expired"):
        verify(proof, "OFFER-1")


def test_a_tampered_proof_is_refused():
    _, proof = sign_win("OFFER-1", Rarity.COMMON, 200.0, "EUR")
    _, other = sign_win("OFFER-1", Rarity.EPIC, 200.0, "EUR")
    forged = other.rsplit(".", 1)[0] + "." + proof.rsplit(".", 1)[1]  # Epic-Inhalt, Signatur eines Common-Gewinns
    with pytest.raises(InvalidProof):
        verify(forged, "OFFER-1")


@pytest.mark.parametrize("junk", ["", "abc", "a.b", "....", "e30=.00"])
def test_garbage_is_refused_without_crashing(junk):
    with pytest.raises(InvalidProof):
        verify(junk, "OFFER-1")


def test_a_proof_signed_with_another_secret_is_refused(monkeypatch):
    monkeypatch.setenv("GAME_SECRET", "one")
    _, proof = sign_win("OFFER-1", Rarity.EPIC, 200.0, "EUR")
    monkeypatch.setenv("GAME_SECRET", "two")
    with pytest.raises(InvalidProof):
        verify(proof, "OFFER-1")


# --- Slot-Antwort -----------------------------------------------------------------------------

def play(seed: int, **extra) -> dict:
    response = client.post("/api/slot", json={**BODY, "seed": seed, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def find_round(seeds_allowed, won: bool) -> dict:
    return next(r for r in (play(s) for s in range(100)) if r["won"] is won)


def test_a_win_carries_a_bonus_for_the_prize_car(seeds_allowed):
    data = find_round(seeds_allowed, True)
    bonus = data["bonus"]
    assert bonus["percent"] == BONUS_PERCENT[Rarity(data["prize"]["rarity"])]
    assert bonus["amount"] == bonus_amount(Rarity(data["prize"]["rarity"]), data["prize"]["car"]["price_total"])
    assert verify(bonus["proof"], data["prize"]["car"]["offer_id"]).amount == bonus["amount"]


def test_a_loss_has_no_bonus(seeds_allowed):
    assert find_round(seeds_allowed, False)["bonus"] is None


# --- Filter für den Spin ----------------------------------------------------------------------

def test_the_slot_only_draws_cars_that_match_the_filters(seeds_allowed):
    for seed in range(15):
        data = play(seed, min_passengers=5, transmission="automatic")
        assert all(r["car"]["passengers"] >= 5 and r["car"]["transmission"] == "automatic" for r in data["reels"])


def test_electric_only_draws_electric_cars(seeds_allowed):
    assert all(r["car"]["is_electric"] for r in play(3, electric_only=True)["reels"])


def test_impossible_filters_are_a_clean_404(seeds_allowed):
    response = client.post("/api/slot", json={**BODY, "min_passengers": 12, "min_bags": 12, "electric_only": True})
    assert response.status_code == 404 and "filters" in response.json()["detail"]


def test_bad_filter_values_are_422():
    assert client.post("/api/slot", json={**BODY, "transmission": "cvt"}).status_code == 422


# --- Buchung ----------------------------------------------------------------------------------

def book_with(proof, offer_id, matrix="M1"):
    return client.post("/api/bookings", json={"offer_matrix_id": matrix, "offer_id": offer_id, "search": SEARCH,
                                              **({"game_proof": proof} if proof else {})})


def test_the_summary_shows_the_bonus_but_keeps_sixts_total(seeds_allowed):
    data = find_round(seeds_allowed, True)
    prize = data["prize"]["car"]
    draft = book_with(data["bonus"]["proof"], prize["offer_id"], data["offer_matrix_id"])
    assert draft.status_code == 201, draft.text
    booking = draft.json()["booking_id"]
    client.put(f"/api/bookings/{booking}/driver", json=DRIVER)
    summary = client.get(f"/api/bookings/{booking}/summary").json()
    line = summary["game_bonus"]
    assert line["name"] == "Game bonus (simulated)"
    assert line["amount"] == data["bonus"]["amount"]
    assert line["total_after_bonus"] == pytest.approx(summary["total_price"] - line["amount"])
    assert summary["total_price"] >= prize["price_total"]  # Sixts Preis bleibt unverändert, der Bonus ist nur eine Zeile


def test_no_proof_no_bonus():
    draft = book_with(None, discount_free_offer()).json()
    client.put(f"/api/bookings/{draft['booking_id']}/driver", json=DRIVER)
    assert client.get(f"/api/bookings/{draft['booking_id']}/summary").json()["game_bonus"] is None


def discount_free_offer() -> str:
    from tests.test_bookings import OFFER_ID
    return OFFER_ID


def test_a_proof_for_a_different_car_creates_no_draft(seeds_allowed):
    data = find_round(seeds_allowed, True)
    other = next(r["car"]["offer_id"] for r in data["reels"] if r["car"]["offer_id"] != data["prize"]["car"]["offer_id"])
    response = book_with(data["bonus"]["proof"], other)
    assert response.status_code == 422 and "different car" in response.json()["detail"]


def test_a_made_up_proof_is_422():
    response = book_with("not-a-real-proof", discount_free_offer())
    assert response.status_code == 422


def test_confirming_still_needs_sixts_total_not_the_total_after_the_bonus(seeds_allowed):
    data = find_round(seeds_allowed, True)
    booking = book_with(data["bonus"]["proof"], data["prize"]["car"]["offer_id"], data["offer_matrix_id"]).json()["booking_id"]
    client.put(f"/api/bookings/{booking}/driver", json=DRIVER)
    summary = client.get(f"/api/bookings/{booking}/summary").json()
    wrong = client.post(f"/api/bookings/{booking}/confirm", json={
        "confirmed": True, "agreed_total_price": summary["game_bonus"]["total_after_bonus"], "consent_ids": []})
    assert wrong.status_code == 409  # PriceChanged: Sixts Preis ist verbindlich
    right = client.post(f"/api/bookings/{booking}/confirm", json={
        "confirmed": True, "agreed_total_price": summary["total_price"], "consent_ids": []})
    assert right.status_code == 200 and right.json()["total_price"] == summary["total_price"]
