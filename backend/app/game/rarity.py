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


REELS = 3  # Anzahl der Walzen: drei Ziehungen pro Runde


@dataclass(frozen=True)
class SpinResult:
    rarity: Rarity  # Seltenheit des tatsächlich gezogenen Autos (nach einem evtl. Fallback)
    car: Car


@dataclass(frozen=True)
class SlotResult:
    """Eine Runde an der Slot-Machine: drei Walzen und das Urteil."""

    reels: list[SpinResult]
    won: bool  # gewonnen, wenn alle Walzen dieselbe Seltenheit haben
    prize: SpinResult | None  # bei Sieg eines der drei Autos, sonst None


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


def _draw_one(rng: random.Random, tiers: dict[Rarity, list[Car]], taken: set[str]) -> SpinResult:
    """Seltenheit würfeln, dann ein Auto dieser Stufe, das noch nicht gezogen wurde (`taken`)."""
    drawn = rng.choices(list(WEIGHTS), weights=list(WEIGHTS.values()))[0]
    for rarity in _FALLBACK_ORDER[drawn]:
        candidates = [car for car in tiers[rarity] if car.offer_id not in taken]
        if candidates:
            return SpinResult(rarity=rarity, car=rng.choice(candidates))
    raise AssertionError("unreachable: some car is always left")  # pragma: no cover


def spin(cars: list[Car], seed: int | None = None) -> SpinResult:
    """Ein einzelner Spin: Seltenheit würfeln, dann ein Auto dieser Stufe."""
    if not cars:
        raise ValueError("cannot spin with an empty pool")
    rng = random.Random(seed)
    return _draw_one(rng, assign_tiers(cars), taken=set())


def spin_slot(cars: list[Car], seed: int | None = None, reels: int = REELS) -> SlotResult:
    """Eine Runde mit `reels` Walzen: jede Walze ist ein eigener Spin.

    - Die Walzen ziehen ohne Zurücklegen, es kommen also verschiedene Autos vor. Hat der Pool
      weniger Autos als Walzen, geht es nicht anders, dann dürfen sich Autos wiederholen.
    - Gewonnen hat man, wenn alle Walzen dieselbe Seltenheit zeigen.
    - Der Preis ist bei einem Sieg eines der gezogenen Autos, zufällig gewählt.
    """
    if not cars:
        raise ValueError("cannot spin with an empty pool")
    rng = random.Random(seed)
    tiers = assign_tiers(cars)  # einmal berechnet: die Stufen verschieben sich nicht zwischen den Walzen
    distinct = len(cars) >= reels
    taken: set[str] = set()
    results: list[SpinResult] = []
    for _ in range(reels):
        result = _draw_one(rng, tiers, taken)
        results.append(result)
        if distinct:
            taken.add(result.car.offer_id)
    won = len({result.rarity for result in results}) == 1
    prize = rng.choice(results) if won else None
    return SlotResult(reels=results, won=won, prize=prize)


def win_chance_percent(reels: int = REELS) -> float:
    """Nominale Gewinnchance einer Runde in Prozent, aus WEIGHTS berechnet.

    "Nominal" heißt: ohne Sondereffekte sehr kleiner Pools (leere Stufen, Fallback).
    Mit 60/30/10 und 3 Walzen: 0,6³ + 0,3³ + 0,1³ = 24,4 %.
    """
    total = sum(WEIGHTS.values())
    return 100 * sum((weight / total) ** reels for weight in WEIGHTS.values())


def win_share_percent(reels: int = REELS) -> dict[Rarity, float]:
    """Welcher Anteil der Gewinne auf welche Seltenheit entfällt (Summe 100)."""
    total = sum(WEIGHTS.values())
    per_rarity = {rarity: (weight / total) ** reels for rarity, weight in WEIGHTS.items()}
    wins = sum(per_rarity.values())
    return {rarity: 100 * value / wins for rarity, value in per_rarity.items()}
