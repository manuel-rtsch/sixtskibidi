import pytest

from app.game.bodies import Body, body_for, sprite_path
from app.game.rarity import Rarity

C, H, S, U, V = Body.CONVERTIBLE, Body.HATCHBACK, Body.SEDAN, Body.SUV, Body.VAN

# Alle Gruppen aus der GetOffers-Beschreibung des Sixt-MCP plus die am echten Server gesehenen.
EXPECTED = {
    # Limousine und Übriges
    "SEDAN": S, "SPECIAL_SEDAN": S, "LUXURY_SEDAN": S, "ELECTRIC_SEDAN": S,
    "SPECIAL_HYBRID_SEDAN": S, "LARGE_LUXURY_SEDAN": S, "FULL_SIZE_SEDAN": S,
    "ULTRA_LUXURY_SEDAN": S, "FULL_SIZE_LUXURY_SEDAN": S, "SPECIAL_LUXURY_SEDAN": S,
    "MIDSIZE_SEDAN": S, "PREMIUM_SEDAN": S, "MIDSIZE_ELECTRIC_CAR": S, "PREMIUM_ELECTRIC_CAR": S,
    "LUXURY_ELECTRIC_CAR": S, "EXTRAORDINARY_ELECTRIC_CAR": S,
    # Sportwagen: Cabrios und Coupés
    "CONVERTIBLE": C, "SPECIAL_CONVERTIBLE": C, "LUXURY_CONVERTIBLE": C,
    "ULTRA_LUXURY_CONVERTIBLE": C, "SMALL_CONVERTIBLE": C, "MIDSIZE_CONVERTIBLE": C,
    "SMALL_SPORTS_CONVERTIBLE": C, "SPECIAL_COUPE": C, "LUXURY_COUPE": C, "PREMIUM_COUPE": C,
    # Van
    "MINI_VAN": V, "VAN": V,
    # SUV (und Pickup, es gibt kein Truck-Sprite)
    "SUV": U, "SPECIAL_SUV": U, "MIDSIZE_SUV": U, "LUXURY_SUV": U, "FULL_SIZE_SUV": U,
    "LARGE_LUXURY_SUV": U, "ULTRA_LUXURY_SUV": U, "LARGE_FULL_SIZE_SUV": U,
    "FULL_SIZE_LUXURY_SUV": U, "SMALL_SUV": U, "PREMIUM_SUV": U, "PICKUP_TRUCKS": U,
    # Kleinwagen und Kombi
    "HATCHBACK": H, "STATION_WAGON": H, "MIDSIZE_ESTATE": H, "FULL_SIZE_ESTATE": H,
    "SMALL_ESTATE": H, "PREMIUM_ESTATE": H, "LUXURY_ESTATE": H, "SMALL_SEDAN": H,
    "MINI_SEDAN": H, "SMALL_SEDAN_AUTOMATIC": H, "ECONOMY_SEDAN": H, "SMALL_PREMIUM_SEDAN": H,
}


@pytest.mark.parametrize("group_type,expected", sorted(EXPECTED.items()))
def test_known_group_types(group_type, expected):
    assert body_for(group_type) is expected


def test_more_specific_words_beat_size_words():
    # "SMALL" macht sonst alles zum Kleinwagen, SUV und Cabrio müssen aber vorher gelten.
    assert body_for("SMALL_SUV") is U
    assert body_for("SMALL_CONVERTIBLE") is C
    assert body_for("MINI_VAN") is V


@pytest.mark.parametrize("group_type", ["", "UNKNOWN", "something_new", "ZZZ"])
def test_unknown_group_defaults_to_sedan(group_type):
    assert body_for(group_type) is S


def test_case_does_not_matter():
    assert body_for("premium_coupe") is C


def test_every_body_and_rarity_has_a_sprite_path():
    paths = {sprite_path(b, r) for b in Body for r in Rarity}
    assert len(paths) == 15  # 5 Karosserien x 3 Seltenheiten
    assert sprite_path(Body.SUV, Rarity.EPIC) == "/assets/cars/rarity/car-suv-epic.png"
    assert sprite_path(Body.HATCHBACK, Rarity.COMMON) == "/assets/cars/rarity/car-hatchback-common.png"
