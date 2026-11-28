from fastapi.testclient import TestClient

from app.main import app
from app.services.offers import MockOfferService, normalize_offer

client = TestClient(app)

PARAMS = {
    "pickup": "Munich Flughafen",
    "return_location": "Munich Flughafen",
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
    first = offers[0]
    assert first["title"] == "Fiat 500"
    assert first["price_total"] == 50.98
    assert first["currency"] == "EUR"
    assert first["image_url"].startswith("https://www.sixt.com/")


def test_offers_multi_day_dates_are_accepted():
    params = {**PARAMS, "pickup_date": "2026-12-02", "return_date": "2026-12-05"}
    assert client.get("/api/offers", params=params).status_code == 200


def test_return_before_pickup_is_rejected():
    params = {**PARAMS, "pickup_date": "2026-12-05", "return_date": "2026-12-02"}
    assert client.get("/api/offers", params=params).status_code == 422


def test_missing_parameter_is_rejected():
    params = {k: v for k, v in PARAMS.items() if k != "pickup"}
    assert client.get("/api/offers", params=params).status_code == 422


def test_normalize_missing_price_raises():
    # Kein stilles 0: ein Angebot ohne Preis darf nicht durchrutschen.
    import pytest
    with pytest.raises(KeyError):
        normalize_offer({"offer_id": "X", "title": "Y", "group_type": "SUV"})


def test_mock_service_maps_all_fields():
    from datetime import date
    cars = MockOfferService().get_offers("a", "b", date(2026, 11, 29), date(2026, 11, 29))
    bmw = next(c for c in cars if c.title == "BMW 520")
    assert bmw.group_type == "SEDAN"
    assert bmw.transmission == "automatic"
    assert bmw.is_electric is False
