from datetime import date

import pytest

from app.cache import TTLCache
from app.game.rarity import Rarity, assign_tiers
from app.mcp.client import McpError, McpToolError
from app.services.offers import McpOfferService, MockOfferService, SearchParams, pool_pages


def raw_offer(offer_id: str, price: float) -> dict:
    return {"offer_id": offer_id, "title": f"Car {offer_id}", "group_type": "SEDAN",
            "price_total": {"display_amount": {"currency_code": "EUR", "value": price}}}


class PagedFakeMcp:
    """Fake-MCP mit `total_pages` Seiten à 2 Angebote; Seite p kostet ab p*100 €."""

    def __init__(self, total_pages: int, matrix_id: str | None = "M1"):
        self.total_pages, self.matrix_id = total_pages, matrix_id
        self.calls: list[tuple[str, dict]] = []

    def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        if name == "SelectLocation":
            return {"location_selection_id": "SEL"}
        page = arguments.get("page", 1)
        response = {
            "offers": [raw_offer(f"P{page}-A", page * 100.0), raw_offer(f"P{page}-B", page * 100.0 + 5)],
            "page": page, "total_pages": self.total_pages, "total_offers": self.total_pages * 2,
        }
        if self.matrix_id:
            response["offer_matrix_id"] = self.matrix_id
        return response

    def offer_calls(self):
        return [args for name, args in self.calls if name == "GetOffers"]


def search(**overrides) -> SearchParams:
    base = dict(pickup_location_id="BRANCH:11", return_location_id=None,
                pickup_date=date(2026, 12, 2), return_date=date(2026, 12, 5))
    return SearchParams(**{**base, **overrides})


@pytest.mark.parametrize("total,expected", [
    (0, []), (1, [1]), (2, [1, 2]), (3, [1, 2, 3]), (4, [1, 2, 3, 4]), (6, [1, 2, 3, 5, 6]),
    (12, [1, 3, 6, 9, 12]), (15, [1, 4, 8, 12, 15]), (24, [1, 6, 12, 18, 24]),
])
def test_pool_pages(total, expected):
    assert pool_pages(total) == expected


def test_pool_fetches_five_pages_spread_over_the_price_range():
    fake = PagedFakeMcp(total_pages=12)
    pool = McpOfferService(fake).get_pool(search())
    assert [c.get("page") for c in fake.offer_calls()] == [None, 3, 6, 9, 12]
    assert [car.offer_id for car in pool.cars] == [
        f"P{p}-{x}" for p in (1, 3, 6, 9, 12) for x in "AB"]
    assert pool.offer_matrix_id == "M1"


def test_later_pages_reuse_matrix_id_and_search_arguments():
    fake = PagedFakeMcp(total_pages=12)
    McpOfferService(fake).get_pool(search(pickup_time="09:00", driver_age=25))
    first, *later_pages = fake.offer_calls()
    assert "offer_matrix_id" not in first  # die erste Seite hat noch keine
    assert len(later_pages) == 4
    for later in later_pages:
        assert later["offer_matrix_id"] == "M1"
        # "the same trip spec must be used": alles außer page/offer_matrix_id bleibt gleich
        assert {k: v for k, v in later.items() if k not in ("page", "offer_matrix_id")} == first


def test_single_page_search_needs_one_call():
    fake = PagedFakeMcp(total_pages=1)
    pool = McpOfferService(fake).get_pool(search())
    assert len(fake.offer_calls()) == 1
    assert len(pool.cars) == 2


def test_pool_is_cached_per_search():
    fake = PagedFakeMcp(total_pages=12)
    service = McpOfferService(fake, pool_cache=TTLCache(300))
    first = service.get_pool(search())
    second = service.get_pool(search())
    assert second is first
    assert len(fake.offer_calls()) == 5  # nur die erste Runde hat den Server gefragt
    service.get_pool(search(driver_age=30))  # andere Suche: neuer Pool
    assert len(fake.offer_calls()) == 10


def test_pool_without_matrix_id_is_an_error():
    with pytest.raises(McpError, match="offer_matrix_id"):
        McpOfferService(PagedFakeMcp(total_pages=3, matrix_id=None)).get_pool(search())


def test_plain_offers_still_work_without_matrix_id():
    # /api/offers braucht die ID nicht, eine leere oder ID-lose Antwort ist dort kein Fehler.
    cars = McpOfferService(PagedFakeMcp(total_pages=3, matrix_id=None)).get_offers(search())
    assert len(cars) == 2


def test_tool_error_on_later_page_is_not_swallowed():
    class Failing(PagedFakeMcp):
        def call_tool(self, name, arguments=None):
            if name == "GetOffers" and (arguments or {}).get("page") == 12:
                raise McpToolError("GetOffers", "offer expired")
            return super().call_tool(name, arguments)

    with pytest.raises(McpToolError):
        McpOfferService(Failing(total_pages=12)).get_pool(search())


def test_mock_pool_spans_cheap_to_expensive_and_gives_sensible_tiers():
    # Die Fixture ist eine Momentaufnahme des echten Servers; deshalb prüfen wir Eigenschaften
    # und keine exakten Autos oder Preise.
    pool = MockOfferService().get_pool(search())
    prices = sorted(c.price_total for c in pool.cars)
    assert len(pool.cars) >= 30
    assert prices[0] < 200 and prices[-1] > 900
    assert pool.offer_matrix_id

    tiers = assign_tiers(pool.cars)
    common, rare, epic = (tiers[r] for r in (Rarity.COMMON, Rarity.RARE, Rarity.EPIC))
    assert len(common) + len(rare) + len(epic) == len(pool.cars)
    assert len(common) > len(rare) > len(epic) > 0
    # Teurer heißt seltener: kein Epic ist billiger als ein Common.
    assert min(c.price_total for c in epic) > max(c.price_total for c in common)
    # Epic ist das obere Ende, nicht schon die Mittelklasse.
    assert min(c.price_total for c in epic) > 400
    assert "Porsche 911 Carrera" in {c.title for c in epic}
