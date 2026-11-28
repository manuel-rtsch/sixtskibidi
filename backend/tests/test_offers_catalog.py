"""Katalog (Cars-Seite): Blättern und Filter bei /api/offers."""
import pytest
from fastapi.testclient import TestClient

from app.api.offers import get_offer_service
from app.cache import TTLCache
from app.main import app
from app.services.offers import (NO_FILTERS, McpOfferService, MockOfferService, OfferFilters,
                                 SearchParams)
from tests.test_offer_pool import PagedFakeMcp

client = TestClient(app)

PARAMS = {
    "pickup_location_id": "BRANCH:11",
    "pickup_date": "2026-12-02",
    "return_date": "2026-12-05",
}


def get(**extra):
    response = client.get("/api/offers", params={**PARAMS, **extra})
    assert response.status_code == 200, response.text
    return response.json()


def all_cars():
    """Alle Autos des Mocks, unabhängig vom Endpunkt."""
    return MockOfferService().get_pool(SearchParams("BRANCH:11", None, None, None)).cars


# --- Blättern ----------------------------------------------------------------------------

def test_first_page_has_paging_info():
    data = get()
    assert (data["page"], data["total_pages"], data["total_offers"]) == (1, 5, 36)
    assert data["offer_matrix_id"]


def test_all_pages_together_are_every_car_once_sorted_by_price():
    first = get()
    pages = [first] + [get(page=p, offer_matrix_id=first["offer_matrix_id"]) for p in range(2, 6)]
    ids = [o["offer_id"] for page in pages for o in page["offers"]]
    prices = [o["price_total"] for page in pages for o in page["offers"]]
    assert [len(page["offers"]) for page in pages] == [8, 8, 8, 8, 4]
    assert len(set(ids)) == 36
    assert prices == sorted(prices)


def test_page_beyond_the_end_is_empty_not_an_error():
    data = get(page=9, offer_matrix_id="M1")
    assert data["offers"] == []
    assert data["total_pages"] == 5


def test_page_two_needs_the_matrix_id():
    assert client.get("/api/offers", params={**PARAMS, "page": 2}).status_code == 422


@pytest.mark.parametrize("extra", [{"page": 0}, {"transmission": "cvt"}, {"min_passengers": 0},
                                   {"min_passengers": 13}, {"min_bags": -1}])
def test_invalid_paging_or_filter_values_are_rejected(extra):
    assert client.get("/api/offers", params={**PARAMS, **extra}).status_code == 422


# --- Filter ------------------------------------------------------------------------------

def test_transmission_filter():
    data = get(transmission="manual")
    expected = [c for c in all_cars() if c.transmission == "manual"]
    assert expected, "Testdaten ohne Schaltwagen"
    assert data["total_offers"] == len(expected)
    assert {o["transmission"] for o in data["offers"]} == {"manual"}


def test_electric_filter():
    data = get(electric_only="true")
    expected = [c for c in all_cars() if c.is_electric]
    assert expected, "Testdaten ohne Elektroautos"
    assert data["total_offers"] == len(expected)
    assert all(o["is_electric"] for o in data["offers"])


def test_passenger_and_bag_filters():
    big = get(min_passengers=7)
    assert big["total_offers"] == len([c for c in all_cars() if c.passengers >= 7])
    assert all(o["passengers"] >= 7 for o in big["offers"])
    luggage = get(min_bags=5)
    assert luggage["total_offers"] == len([c for c in all_cars() if c.bags >= 5])
    assert all(o["bags"] >= 5 for o in luggage["offers"])


def test_filters_combine():
    data = get(transmission="automatic", electric_only="true", min_passengers=5)
    expected = [c for c in all_cars() if c.transmission == "automatic" and c.is_electric and c.passengers >= 5]
    assert data["total_offers"] == len(expected)


def test_no_match_is_an_empty_list_not_an_error():
    data = get(min_passengers=12, min_bags=10)
    assert data["offers"] == []
    assert (data["total_offers"], data["total_pages"]) == (0, 0)


# --- echter Service (Fake-MCP): wie die Parameter an GetOffers gehen ---------------------------

def mcp_service():
    fake = PagedFakeMcp(total_pages=7)
    return McpOfferService(fake, selection_cache=TTLCache(600)), fake


def search():
    from datetime import date
    return SearchParams("BRANCH:11", None, date(2026, 12, 2), date(2026, 12, 5))


def test_filters_are_translated_to_getoffers_parameters():
    service, fake = mcp_service()
    service.get_page(search(), OfferFilters("manual", True, 5, 3))
    args = fake.offer_calls()[0]
    assert args["transmission_type"] == "manual"
    assert args["show_electric_only"] is True
    assert (args["min_passengers_count"], args["min_bags_count"]) == (5, 3)
    assert "page" not in args and "offer_matrix_id" not in args


def test_unset_filters_are_not_sent():
    service, fake = mcp_service()
    service.get_page(search(), NO_FILTERS)
    args = fake.offer_calls()[0]
    # Der Service gibt None weiter, der McpClient lässt None-Werte weg (siehe test_mcp_client).
    # Wichtig ist vor allem, dass show_electric_only nicht als False gesendet wird.
    for name in ("transmission_type", "show_electric_only", "min_passengers_count", "min_bags_count"):
        assert args[name] is None


def test_later_pages_send_page_and_matrix_id_with_the_same_filters():
    service, fake = mcp_service()
    filters = OfferFilters("automatic")
    page = service.get_page(search(), filters, page=3, offer_matrix_id="M1")
    args = fake.offer_calls()[0]
    assert (args["page"], args["offer_matrix_id"], args["transmission_type"]) == (3, "M1", "automatic")
    assert (page.page, page.total_pages, page.total_offers) == (3, 7, 14)
    assert [c.offer_id for c in page.cars] == ["P3-A", "P3-B"]


def test_api_passes_everything_through_to_the_real_service():
    service, fake = mcp_service()
    app.dependency_overrides[get_offer_service] = lambda: service
    data = client.get("/api/offers", params={**PARAMS, "page": 2, "offer_matrix_id": "M1",
                                             "transmission": "manual", "min_passengers": 4}).json()
    args = fake.offer_calls()[0]
    assert (args["page"], args["offer_matrix_id"]) == (2, "M1")
    assert (args["transmission_type"], args["min_passengers_count"]) == ("manual", 4)
    assert (data["page"], data["total_pages"], data["offer_matrix_id"]) == (2, 7, "M1")
