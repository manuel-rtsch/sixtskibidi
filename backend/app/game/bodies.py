"""Zuordnung der Sixt-Fahrzeuggruppe (`group_type`) zu einem der 5 Karosserie-Sprites.

Die Sprites liegen im Frontend unter `apps/web/public/assets/cars/rarity/` und heißen
`car-{karosserie}-{seltenheit}.png`. Es gibt nur diese 5 Karosserien, deshalb wird gröber
zugeordnet:

    Sportwagen (Cabrio, Coupé, Roadster)      -> convertible
    Van                                       -> van
    SUV (und Pickups, es gibt kein Truck-Sprite) -> suv
    Kleinwagen und Kombi                      -> hatchback
    Limousine und alles Übrige                -> sedan

Die Reihenfolge der Regeln zählt: die erste passende gewinnt. Deshalb ist eine SMALL_SUV ein SUV
und ein SMALL_CONVERTIBLE ein Cabrio, obwohl beide auch "SMALL" heißen.
"""
from __future__ import annotations

from enum import Enum

from .rarity import Rarity


class Body(str, Enum):
    CONVERTIBLE = "convertible"
    HATCHBACK = "hatchback"
    SEDAN = "sedan"
    SUV = "suv"
    VAN = "van"


# Wo die Sprites im Frontend liegen (absoluter Pfad auf dem Frontend-Server, nicht im Backend).
SPRITE_DIR = "/assets/cars/rarity"

# (Wörter im group_type, Karosserie). Ein group_type wird an "_" in Wörter zerlegt.
_RULES: tuple[tuple[frozenset[str], Body], ...] = (
    (frozenset({"CONVERTIBLE", "COUPE", "ROADSTER", "SPORTS"}), Body.CONVERTIBLE),
    (frozenset({"VAN"}), Body.VAN),
    (frozenset({"SUV", "PICKUP"}), Body.SUV),
    (frozenset({"WAGON", "ESTATE", "HATCHBACK", "SMALL", "MINI", "ECONOMY"}), Body.HATCHBACK),
)


def body_for(group_type: str) -> Body:
    """Karosserie-Sprite für eine Sixt-Fahrzeuggruppe, z. B. "PREMIUM_COUPE" -> CONVERTIBLE."""
    words = set(group_type.upper().split("_"))
    for keywords, body in _RULES:
        if words & keywords:
            return body
    return Body.SEDAN


def sprite_path(body: Body, rarity: Rarity) -> str:
    return f"{SPRITE_DIR}/car-{body.value}-{rarity.value}.png"
