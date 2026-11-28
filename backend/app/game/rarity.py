"""Seltenheit und Slot-Ziehung.

Regeln (bewusst einfach, damit man sie der Jury erklären kann):

1. Die Autos des Pools werden nach Preis sortiert und nach Rang geteilt: die günstigere Hälfte
   (50 %) ist COMMON, die nächsten 30 % sind RARE, das teuerste Fünftel (20 %) ist EPIC.
   Teurer heißt also seltener. Weil nach Rang geteilt wird und nicht nach festen Preisgrenzen,
   passen sich die Stufen jedem Ort an und einzelne Ausreißer verschieben nichts.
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

# Anteil des Pools pro Stufe in Prozent (nach Preis-Rang). Nicht zu verwechseln mit WEIGHTS:
# das ist die Größe der Stufen, WEIGHTS ist die Ziehungswahrscheinlichkeit pro Spin.
TIER_PERCENT: dict[Rarity, int] = {Rarity.COMMON: 50, Rarity.RARE: 30, Rarity.EPIC: 20}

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
    """Teilt die Autos nach Preis-Rang in COMMON (günstige Hälfte), RARE und EPIC (teuerstes Fünftel).

    Gleich teure Autos landen immer in derselben Stufe: sie bekommen die Stufe des
    ersten Autos mit diesem Preis. Sonst wäre es Zufall, welches von zwei gleich
    teuren Autos "selten" ist.
    """
    ordered = sorted(cars, key=lambda c: (c.price_total, c.offer_id))  # offer_id: stabile Reihenfolge
    tiers: dict[Rarity, list[Car]] = {rarity: [] for rarity in Rarity}
    n = len(ordered)
    common_end = TIER_PERCENT[Rarity.COMMON]
    rare_end = common_end + TIER_PERCENT[Rarity.RARE]
    first_index_of_price: dict[float, int] = {}
    for index, car in enumerate(ordered):
        first = first_index_of_price.setdefault(car.price_total, index)
        rank_percent = first * 100  # mit n multipliziert statt geteilt: ganze Zahlen, keine Rundung
        if rank_percent < common_end * n:
            tiers[Rarity.COMMON].append(car)
        elif rank_percent < rare_end * n:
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
