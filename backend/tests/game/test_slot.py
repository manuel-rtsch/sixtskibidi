from collections import Counter

import pytest

from app.game.rarity import (REELS, WEIGHTS, Rarity, SlotResult, assign_tiers, spin, spin_slot,
                             win_chance_percent, win_share_percent)
from tests.game.test_rarity import pool


def test_three_reels():
    assert REELS == 3
    assert len(spin_slot(pool(24), seed=1).reels) == 3


def test_same_seed_same_round():
    cars = pool(24)
    assert spin_slot(cars, seed=99) == spin_slot(cars, seed=99)


def test_different_seeds_differ():
    cars = pool(24)
    assert len({tuple(r.car.offer_id for r in spin_slot(cars, seed=s).reels) for s in range(50)}) > 1


def test_empty_pool_raises():
    with pytest.raises(ValueError):
        spin_slot([], seed=1)


def test_reels_show_different_cars_when_the_pool_is_big_enough():
    cars = pool(24)
    for seed in range(500):
        ids = [r.car.offer_id for r in spin_slot(cars, seed=seed).reels]
        assert len(set(ids)) == 3, f"seed {seed} drew a car twice: {ids}"


def test_small_tiers_still_give_distinct_cars():
    # 3 Autos: COMMON hat 2, RARE 1, EPIC 0. Trotzdem müssen alle drei Walzen verschiedene Autos zeigen.
    cars = pool(3)
    for seed in range(200):
        ids = [r.car.offer_id for r in spin_slot(cars, seed=seed).reels]
        assert sorted(ids) == sorted(c.offer_id for c in cars)


@pytest.mark.parametrize("n", [1, 2])
def test_pool_smaller_than_the_reels_allows_repeats(n):
    result = spin_slot(pool(n), seed=5)
    assert len(result.reels) == 3
    assert {r.car.offer_id for r in result.reels} <= {c.offer_id for c in pool(n)}


def test_won_exactly_when_all_rarities_are_equal():
    cars = pool(24)
    for seed in range(500):
        result = spin_slot(cars, seed=seed)
        assert result.won == (len({r.rarity for r in result.reels}) == 1)


def test_prize_is_one_of_the_drawn_cars_and_only_on_a_win():
    cars = pool(24)
    seen_win = seen_loss = False
    for seed in range(500):
        result = spin_slot(cars, seed=seed)
        assert isinstance(result, SlotResult)
        if result.won:
            seen_win = True
            assert result.prize in result.reels
            assert result.prize.rarity == result.reels[0].rarity
        else:
            seen_loss = True
            assert result.prize is None
    assert seen_win and seen_loss


def test_every_reel_car_belongs_to_its_rarity_tier():
    cars = pool(24)
    tiers = assign_tiers(cars)
    for seed in range(200):
        for reel in spin_slot(cars, seed=seed).reels:
            assert reel.car in tiers[reel.rarity]


def test_single_reel_of_a_round_is_a_normal_spin():
    # Die erste Walze nutzt denselben Zufall wie ein einzelner Spin mit demselben Seed.
    cars = pool(24)
    for seed in range(50):
        assert spin_slot(cars, seed=seed).reels[0] == spin(cars, seed=seed)


# --- Gewinnchance -------------------------------------------------------------------------

def test_nominal_win_chance_is_about_24_percent():
    assert win_chance_percent() == pytest.approx(24.4, abs=0.01)  # 0,6³ + 0,3³ + 0,1³


def test_win_share_is_mostly_common():
    share = win_share_percent()
    assert sum(share.values()) == pytest.approx(100)
    assert share[Rarity.COMMON] == pytest.approx(88.5, abs=0.1)
    assert share[Rarity.RARE] == pytest.approx(11.1, abs=0.1)
    assert share[Rarity.EPIC] == pytest.approx(0.4, abs=0.1)


def test_win_chance_follows_the_weights(monkeypatch):
    monkeypatch.setitem(WEIGHTS, Rarity.COMMON, 100)
    monkeypatch.setitem(WEIGHTS, Rarity.RARE, 0)
    monkeypatch.setitem(WEIGHTS, Rarity.EPIC, 0)
    assert win_chance_percent() == pytest.approx(100)


def test_simulated_win_rate_matches_the_nominal_chance():
    cars = pool(30)
    rounds = 20_000
    results = [spin_slot(cars, seed=s) for s in range(rounds)]
    won = [r for r in results if r.won]
    assert len(won) / rounds * 100 == pytest.approx(win_chance_percent(), abs=1.5)
    # und der Großteil der Gewinne ist tatsächlich ein Common-Auto
    prizes = Counter(r.prize.rarity for r in won)
    assert prizes[Rarity.COMMON] / len(won) * 100 == pytest.approx(
        win_share_percent()[Rarity.COMMON], abs=3)
