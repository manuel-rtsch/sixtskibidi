from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.offers import MockOfferService, SearchParams, normalize_offer

client = TestClient(app)

PARAMS = {
    "pickup_location_id": "BRANCH:11",
    "pickup_date": "2026-11-29",
    "return_date": "2026-11-29",
}


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_offers_returns_mock_cars():
    response = client.get("/api/offers", params=PARAMS)
    assert response.status_code == 200
    offers = response.json()["offers"]
    assert len(offers) == 8
    prices = [o["price_total"] for o in offers]
    assert prices == sorted(prices)  # aufsteigend nach Preis
    first = offers[0]
    assert first["title"] and first["price_total"] > 0
    assert first["currency"] == "EUR"
    assert first["image_url"].startswith("https://www.sixt.com/")


def test_offers_multi_day_and_optional_params_are_accepted():
    params = {**PARAMS, "pickup_date": "2026-12-02", "return_date": "2026-12-05",
              "return_location_id": "BRANCH:110", "pickup_time": "09:30",
              "return_time": "18:00", "driver_age": 25}
    assert client.get("/api/offers", params=params).status_code == 200


def test_return_before_pickup_is_rejected():
    params = {**PARAMS, "pickup_date": "2026-12-05", "return_date": "2026-12-02"}
    assert client.get("/api/offers", params=params).status_code == 422


def test_same_day_return_time_must_be_after_pickup_time():
    params = {**PARAMS, "pickup_time": "18:00", "return_time": "10:00"}
    assert client.get("/api/offers", params=params).status_code == 422


@pytest.mark.parametrize("name,value", [
    ("pickup_time", "25:00"), ("pickup_time", "9:30"), ("return_time", "abc"),
    ("driver_age", 17), ("driver_age", 150),
])
def test_invalid_optional_values_are_rejected(name, value):
    assert client.get("/api/offers", params={**PARAMS, name: value}).status_code == 422


def test_missing_parameter_is_rejected():
    params = {k: v for k, v in PARAMS.items() if k != "pickup_location_id"}
    assert client.get("/api/offers", params=params).status_code == 422


def test_normalize_missing_price_raises():
    # Kein stilles 0: ein Angebot ohne Preis darf nicht durchrutschen.
    with pytest.raises(KeyError):
        normalize_offer({"offer_id": "X", "title": "Y", "group_type": "SUV"})


def test_mock_service_maps_all_fields():
    search = SearchParams("BRANCH:11", None, date(2026, 11, 29), date(2026, 11, 29))
    bmw = next(c for c in MockOfferService().get_offers(search) if c.title == "BMW 520")
    assert bmw.group_type == "SEDAN"
    assert bmw.transmission == "automatic"
    assert bmw.is_electric is False
