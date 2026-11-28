from collections import Counter

import pytest

from app.game.rarity import TIER_PERCENT, WEIGHTS, Rarity, SpinResult, assign_tiers, spin
from app.schemas import Car


def car(offer_id: str, price: float) -> Car:
    return Car(offer_id=offer_id, title=f"Car {offer_id}", group_type="SEDAN",
               transmission="automatic", passengers=5, bags=2, price_total=price,
               currency="EUR", is_electric=False, is_hybrid=False)


def pool(n: int) -> list[Car]:
    """n Autos mit steigendem Preis: Car 0 ist das günstigste."""
    return [car(f"C{i:02d}", 50.0 + i * 5) for i in range(n)]


def test_weights_are_60_30_10():
    assert WEIGHTS == {Rarity.COMMON: 60, Rarity.RARE: 30, Rarity.EPIC: 10}


def test_tier_sizes_are_50_30_20_percent():
    assert TIER_PERCENT == {Rarity.COMMON: 50, Rarity.RARE: 30, Rarity.EPIC: 20}
    assert sum(TIER_PERCENT.values()) == 100


def test_tiers_split_50_30_20_by_rank():
    tiers = assign_tiers(pool(20))
    assert [len(tiers[r]) for r in Rarity] == [10, 6, 4]
    tiers = assign_tiers(pool(24))
    assert [len(tiers[r]) for r in Rarity] == [12, 8, 4]


def test_cheap_is_common_expensive_is_epic():
    tiers = assign_tiers(pool(9))
    assert max(c.price_total for c in tiers[Rarity.COMMON]) < min(c.price_total for c in tiers[Rarity.RARE])
    assert max(c.price_total for c in tiers[Rarity.RARE]) < min(c.price_total for c in tiers[Rarity.EPIC])
    assert tiers[Rarity.EPIC][-1].price_total == 50.0 + 8 * 5


def test_input_order_does_not_matter():
    cars = pool(12)
    assert assign_tiers(list(reversed(cars))) == assign_tiers(cars)


def test_cars_with_equal_price_share_a_tier():
    # Bei 6 Autos endet COMMON nach Platz 3. C und D (beide 70 €) liegen genau an dieser Grenze,
    # sollen aber zusammenbleiben, und zwar in der niedrigeren Stufe.
    cars = [car("A", 50), car("B", 60), car("C", 70), car("D", 70), car("E", 80), car("F", 90)]
    tiers = assign_tiers(cars)
    tier_of = {c.offer_id: r for r, members in tiers.items() for c in members}
    assert tier_of["C"] == tier_of["D"] == Rarity.COMMON
    assert tier_of["E"] != Rarity.COMMON


@pytest.mark.parametrize("n,expected", [
    (1, [1, 0, 0]), (2, [1, 1, 0]), (3, [2, 1, 0]), (5, [3, 1, 1]), (10, [5, 3, 2]),
])
def test_small_pools(n, expected):
    tiers = assign_tiers(pool(n))
    assert [len(tiers[r]) for r in Rarity] == expected


def test_empty_pool_raises():
    with pytest.raises(ValueError):
        spin([], seed=1)


def test_same_seed_same_result():
    cars = pool(24)
    assert spin(cars, seed=42) == spin(cars, seed=42)


def test_different_seeds_give_different_results():
    cars = pool(24)
    assert len({spin(cars, seed=s).car.offer_id for s in range(50)}) > 1


def test_result_rarity_matches_the_cars_tier():
    cars = pool(24)
    tiers = assign_tiers(cars)
    for seed in range(200):
        result = spin(cars, seed=seed)
        assert isinstance(result, SpinResult)
        assert result.car in tiers[result.rarity]


def test_distribution_is_about_60_30_10_and_all_three_occur():
    cars = pool(24)
    counts = Counter(spin(cars, seed=s).rarity for s in range(10_000))
    assert set(counts) == set(Rarity)  # alle drei kommen vor
    total = sum(counts.values())
    assert counts[Rarity.COMMON] / total == pytest.approx(0.60, abs=0.02)
    assert counts[Rarity.RARE] / total == pytest.approx(0.30, abs=0.02)
    assert counts[Rarity.EPIC] / total == pytest.approx(0.10, abs=0.02)


def test_single_car_pool_always_returns_that_car_as_common():
    only = pool(1)
    results = [spin(only, seed=s) for s in range(100)]
    assert results == [SpinResult(Rarity.COMMON, only[0])] * 100


def test_two_car_pool_falls_back_when_epic_is_empty():
    # Bei 2 Autos gibt es kein EPIC: eine Epic-Ziehung nimmt das nächstliegende (RARE).
    cars = pool(2)
    rarities = Counter(spin(cars, seed=s).rarity for s in range(2000))
    assert set(rarities) == {Rarity.COMMON, Rarity.RARE}
    assert rarities[Rarity.RARE] / 2000 == pytest.approx(0.40, abs=0.04)  # 30 % + 10 % Fallback
