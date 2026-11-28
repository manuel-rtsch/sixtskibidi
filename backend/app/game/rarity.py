"""Seltenheit und Slot-Ziehung.

Regeln (bewusst einfach, damit man sie der Jury erklären kann):

1. Die Autos des Pools werden nach Preis sortiert und in drei gleich große Gruppen geteilt:
   das günstigste Drittel ist COMMON, das mittlere RARE, das teuerste EPIC.
   Teurer heißt also seltener.
2. Gezogen wird in zwei Schritten: erst die Seltenheit mit festen Gewichten (60/30/10),
   dann ein zufälliges Auto dieser Stufe. Die Gewichte hängen nicht von der Poolgröße ab,
   jede Stufe kommt also realistisch vor.
3. Alles läuft über ein `random.Random(seed)`: gleicher Seed und gleicher Pool
   ergeben immer dasselbe Ergebnis. Das LLM entscheidet nichts.
"""
from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum

from ..schemas import Car


class Rarity(str, Enum):
    COMMON = "common"
    RARE = "rare"
    EPIC = "epic"


# Wahrscheinlichkeit pro Spin in Prozent. Die Summe muss nicht 100 sein, aber so ist es lesbar.
WEIGHTS: dict[Rarity, int] = {Rarity.COMMON: 60, Rarity.RARE: 30, Rarity.EPIC: 10}

# Ist eine gezogene Stufe leer (sehr kleiner Pool), nimmt man die nächstliegende nicht leere.
_FALLBACK_ORDER: dict[Rarity, tuple[Rarity, ...]] = {
    Rarity.COMMON: (Rarity.COMMON, Rarity.RARE, Rarity.EPIC),
    Rarity.RARE: (Rarity.RARE, Rarity.COMMON, Rarity.EPIC),
    Rarity.EPIC: (Rarity.EPIC, Rarity.RARE, Rarity.COMMON),
}


@dataclass(frozen=True)
class SpinResult:
    rarity: Rarity  # Seltenheit des tatsächlich gezogenen Autos (nach einem evtl. Fallback)
    car: Car


def assign_tiers(cars: list[Car]) -> dict[Rarity, list[Car]]:
    """Teilt die Autos nach Preis in drei Gruppen (unteres, mittleres, oberes Drittel).

    Gleich teure Autos landen immer in derselben Stufe: sie bekommen die Stufe des
    ersten Autos mit diesem Preis. Sonst wäre es Zufall, welches von zwei gleich
    teuren Autos "selten" ist.
    """
    ordered = sorted(cars, key=lambda c: (c.price_total, c.offer_id))  # offer_id: stabile Reihenfolge
    tiers: dict[Rarity, list[Car]] = {rarity: [] for rarity in Rarity}
    n = len(ordered)
    first_index_of_price: dict[float, int] = {}
    for index, car in enumerate(ordered):
        first = first_index_of_price.setdefault(car.price_total, index)
        position = first / n  # 0.0 (günstigstes) bis < 1.0 (teuerstes)
        if position < 1 / 3:
            tiers[Rarity.COMMON].append(car)
        elif position < 2 / 3:
            tiers[Rarity.RARE].append(car)
        else:
            tiers[Rarity.EPIC].append(car)
    return tiers


def spin(cars: list[Car], seed: int | None = None) -> SpinResult:
    """Ein Spin: Seltenheit würfeln, dann ein Auto dieser Stufe."""
    if not cars:
        raise ValueError("cannot spin with an empty pool")
    rng = random.Random(seed)
    tiers = assign_tiers(cars)
    drawn = rng.choices(list(WEIGHTS), weights=list(WEIGHTS.values()))[0]
    for rarity in _FALLBACK_ORDER[drawn]:
        if tiers[rarity]:
            return SpinResult(rarity=rarity, car=rng.choice(tiers[rarity]))
    raise AssertionError("unreachable: pool is not empty")  # pragma: no cover
