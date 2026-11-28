import pytest
from fastapi.testclient import TestClient

from app.api.bookings import get_booking_service
from app.main import app
from app.services.bookings import (ADDONS, MILEAGE_PLANS, PROTECTION_PACKAGES, MockBookingService,
                                   _find_car)
from app.services.offers import MockOfferService, SearchParams

client = TestClient(app)

OFFER_ID = MockOfferService().get_pool(SearchParams("BRANCH:11", None, None, None)).cars[0].offer_id
BASE_PRICE = _find_car(OFFER_ID).price_total

SEARCH = {"pickup_location_id": "BRANCH:11", "return_location_id": "BRANCH:110",
          "pickup_date": "2026-12-02", "return_date": "2026-12-05",
          "pickup_time": "10:00", "return_time": "18:00"}

DRIVER = {"first_name": "Max", "last_name": "Mustermann", "email": "max@example.com",
          "phone_number": "+49 151 12345678", "date_of_birth": "1999-05-17"}

TERMS_OK = ["TERMS_GENERAL"]


@pytest.fixture(autouse=True)
def fresh_service():
    """Jeder Test bekommt einen leeren Mock, damit sich Entwürfe nicht beeinflussen."""
    service = MockBookingService()
    app.dependency_overrides[get_booking_service] = lambda: service
    return service


def create(**extra) -> dict:
    body = {"offer_matrix_id": "M1", "offer_id": OFFER_ID, "search": SEARCH, **extra}
    response = client.post("/api/bookings", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def url(draft: dict, path: str) -> str:
    return f"/api/bookings/{draft['booking_id']}/{path}"


def ready_booking() -> dict:
    """Ein Entwurf mit Kilometerpaket und Fahrer, bereit zum Bestätigen."""
    draft = create()
    assert client.put(url(draft, "mileage-plan"), json={"plan_number": "LIMITED"}).status_code == 200
    assert client.put(url(draft, "driver"), json=DRIVER).status_code == 200
    return draft


# --- Entwurf ----------------------------------------------------------------------------------

def test_create_returns_a_draft_with_the_car_and_its_price():
    draft = create()
    assert draft["booking_id"].startswith("MOCK-")
    assert draft["vehicle"]["offer_id"] == OFFER_ID
    assert draft["total_price"] == BASE_PRICE
    assert draft["currency"] == "EUR"
    assert draft["expires_in_minutes"] == 60
    assert draft["missing_driver_fields"] == ["first_name", "last_name", "email", "phone_number", "date_of_birth"]


def test_create_works_without_search_context():
    body = {"offer_matrix_id": "M1", "offer_id": OFFER_ID}
    assert client.post("/api/bookings", json=body).status_code == 201


def test_create_with_unknown_offer_is_422():
    response = client.post("/api/bookings", json={"offer_matrix_id": "M1", "offer_id": "NOPE"})
    assert response.status_code == 422
    assert "expire" in response.json()["detail"]


@pytest.mark.parametrize("body", [{}, {"offer_id": OFFER_ID}, {"offer_matrix_id": "M1"},
                                  {"offer_matrix_id": "", "offer_id": OFFER_ID}])
def test_create_rejects_missing_fields(body):
    assert client.post("/api/bookings", json=body).status_code == 422


def test_drafts_are_independent():
    first, second = create(), create()
    assert first["booking_id"] != second["booking_id"]
    client.put(url(first, "mileage-plan"), json={"plan_number": "UNLIMITED"})
    assert client.get(url(second, "mileage-plans")).json()["selected"] is None


# --- Kilometerpaket, Schutz, Extras ------------------------------------------------------------

def test_mileage_plans_and_choosing_one_changes_the_price():
    draft = create()
    plans = client.get(url(draft, "mileage-plans")).json()
    assert [p["plan_number"] for p in plans["plans"]] == ["LIMITED", "UNLIMITED"]
    assert plans["selected"] is None and plans["auto_selected"] is False
    unlimited = next(p for p in plans["plans"] if p["plan_number"] == "UNLIMITED")
    assert unlimited["included_km"] is None and unlimited["extra_km_price"] is None

    totals = client.put(url(draft, "mileage-plan"), json={"plan_number": "UNLIMITED"}).json()
    assert totals["total_price"] == pytest.approx(BASE_PRICE + MILEAGE_PLANS["UNLIMITED"].price)
    assert client.get(url(draft, "mileage-plans")).json()["selected"] == "UNLIMITED"


def test_unknown_mileage_plan_is_422():
    draft = create()
    assert client.put(url(draft, "mileage-plan"), json={"plan_number": "FOREVER"}).status_code == 422


def test_protection_can_be_chosen_changed_and_removed():
    draft = create()
    packages = client.get(url(draft, "protection")).json()["packages"]
    assert {p["id"] for p in packages} == set(PROTECTION_PACKAGES)
    assert all(1 <= p["stars"] <= 5 for p in packages)

    smart = client.put(url(draft, "protection"), json={"package_id": "SMART"}).json()
    assert smart["total_price"] == pytest.approx(BASE_PRICE + PROTECTION_PACKAGES["SMART"].price)
    all_in = client.put(url(draft, "protection"), json={"package_id": "ALL_IN"}).json()
    assert all_in["total_price"] == pytest.approx(BASE_PRICE + PROTECTION_PACKAGES["ALL_IN"].price)
    none = client.put(url(draft, "protection"), json={"package_id": None}).json()
    assert none["total_price"] == pytest.approx(BASE_PRICE)


def test_unknown_protection_package_is_422():
    draft = create()
    assert client.put(url(draft, "protection"), json={"package_id": "GOLD"}).status_code == 422


def test_addons_add_keep_and_remove():
    draft = create()
    listing = client.get(url(draft, "addons")).json()
    assert any(a["is_protection"] for a in listing["addons"])

    totals = client.put(url(draft, "addons"), json={"items": [
        {"charge_code": "GPS", "quantity": 1}, {"charge_code": "CHILD_SEAT", "quantity": 2}]}).json()
    assert totals["total_price"] == pytest.approx(BASE_PRICE + ADDONS["GPS"].price + 2 * ADDONS["CHILD_SEAT"].price)
    assert client.get(url(draft, "addons")).json()["selected"] == {"GPS": 1, "CHILD_SEAT": 2}

    # Nicht genannte Extras bleiben (wie bei ConfigureAddOns), Menge 0 entfernt eines.
    totals = client.put(url(draft, "addons"), json={"items": [{"charge_code": "GPS", "quantity": 0}]}).json()
    assert totals["total_price"] == pytest.approx(BASE_PRICE + 2 * ADDONS["CHILD_SEAT"].price)
    assert client.get(url(draft, "addons")).json()["selected"] == {"CHILD_SEAT": 2}


@pytest.mark.parametrize("items", [
    [{"charge_code": "JETPACK", "quantity": 1}],     # unbekannt
    [{"charge_code": "GPS", "quantity": 2}],          # mehr als erlaubt (max 1)
])
def test_invalid_addons_are_422(items):
    draft = create()
    assert client.put(url(draft, "addons"), json={"items": items}).status_code == 422


def test_negative_or_huge_quantity_is_422():
    draft = create()
    for quantity in (-1, 10):
        body = {"items": [{"charge_code": "GPS", "quantity": quantity}]}
        assert client.put(url(draft, "addons"), json=body).status_code == 422


# --- Fahrer -----------------------------------------------------------------------------------

def test_valid_driver_clears_the_missing_fields():
    draft = create()
    totals = client.put(url(draft, "driver"), json=DRIVER).json()
    assert totals["missing_driver_fields"] == []


@pytest.mark.parametrize("change", [
    {"phone_number": "0151 12345678"},        # ohne Ländervorwahl lehnt auch der Server ab
    {"phone_number": "+49"},
    {"email": "not-an-email"},
    {"first_name": "   "},
    {"date_of_birth": "2015-01-01"},          # unter 18
    {"date_of_birth": "irgendwann"},
    {"country_code": "de"},
])
def test_invalid_driver_data_is_422(change):
    draft = create()
    assert client.put(url(draft, "driver"), json={**DRIVER, **change}).status_code == 422


def test_driver_requires_the_mandatory_fields():
    draft = create()
    for name in ("first_name", "last_name", "email", "phone_number", "date_of_birth"):
        body = {k: v for k, v in DRIVER.items() if k != name}
        assert client.put(url(draft, "driver"), json=body).status_code == 422, name


# --- Zusammenfassung --------------------------------------------------------------------------

def test_summary_shows_everything_the_user_chose():
    draft = create()
    client.put(url(draft, "mileage-plan"), json={"plan_number": "UNLIMITED"})
    client.put(url(draft, "protection"), json={"package_id": "SMART"})
    client.put(url(draft, "addons"), json={"items": [{"charge_code": "CHILD_SEAT", "quantity": 2}]})
    client.put(url(draft, "driver"), json=DRIVER)

    summary = client.get(url(draft, "summary")).json()
    assert summary["vehicle"]["offer_id"] == OFFER_ID
    assert summary["mileage"] == "Unlimited mileage"
    assert summary["protection"] == "Smart Protection"
    assert summary["extras"] == [{"label": "Child seat x2", "price": 14.0}]
    assert summary["driver"]["last_name"] == "Mustermann"
    assert summary["missing_driver_fields"] == []
    assert summary["total_price"] == pytest.approx(BASE_PRICE + 29 + 19 + 14)
    assert summary["pay_on_pickup"] is True


def test_summary_pickup_and_return_come_from_the_search():
    summary = client.get(url(create(), "summary")).json()
    assert summary["pickup"] == {"location": "München Flughafen", "date": "2026-12-02", "time": "10:00"}
    assert summary["dropoff"]["location"] == "Frankfurt a. M. Flughafen"
    assert summary["dropoff"]["date"] == "2026-12-05"


def test_summary_without_search_context_still_works():
    draft = client.post("/api/bookings", json={"offer_matrix_id": "M1", "offer_id": OFFER_ID}).json()
    summary = client.get(url(draft, "summary")).json()
    assert summary["pickup"] == {"location": None, "date": None, "time": None}


def test_summary_terms_have_required_optional_and_statements():
    terms = {t["consent_id"]: t for t in client.get(url(create(), "summary")).json()["terms"]}
    assert terms["TERMS_GENERAL"]["confirmation"] == "required"
    assert terms["PRIVACY_NOTICE"]["confirmation"] == "none"
    assert {terms["TEXT_MESSAGE_V2"]["confirmation"], terms["NO_TEXT_MESSAGE"]["confirmation"]} == {"optional"}


# --- Bestätigen -------------------------------------------------------------------------------

def total_of(draft: dict) -> float:
    return client.get(url(draft, "summary")).json()["total_price"]


def confirm(draft: dict, **body):
    payload = {"confirmed": True, "agreed_total_price": total_of(draft), "consent_ids": TERMS_OK, **body}
    return client.post(url(draft, "confirm"), json=payload)


def test_confirm_creates_a_reservation_at_the_agreed_price():
    draft = ready_booking()
    response = confirm(draft)
    assert response.status_code == 200
    reservation = response.json()
    assert reservation["reservation_number"].startswith("MOCK-RES-")
    assert reservation["total_price"] == pytest.approx(BASE_PRICE)
    assert reservation["pay_on_pickup"] is True


def test_confirmed_booking_cannot_be_confirmed_or_changed_again():
    draft = ready_booking()
    assert confirm(draft).status_code == 200
    assert confirm(draft).status_code == 409
    assert client.put(url(draft, "mileage-plan"), json={"plan_number": "UNLIMITED"}).status_code == 409
    assert client.put(url(draft, "driver"), json=DRIVER).status_code == 409
    assert client.get(url(draft, "summary")).status_code == 200  # ansehen bleibt möglich


def test_confirm_needs_mileage_plan_and_driver():
    draft = create()
    response = client.post(url(draft, "confirm"), json={
        "confirmed": True, "agreed_total_price": BASE_PRICE, "consent_ids": TERMS_OK})
    assert response.status_code == 409
    missing = response.json()["missing"]
    assert "mileage_plan" in missing and "driver.first_name" in missing


def test_confirm_with_a_stale_price_is_refused_and_returns_the_new_price():
    draft = ready_booking()
    shown = total_of(draft)
    client.put(url(draft, "addons"), json={"items": [{"charge_code": "GPS", "quantity": 1}]})
    response = client.post(url(draft, "confirm"), json={
        "confirmed": True, "agreed_total_price": shown, "consent_ids": TERMS_OK})
    assert response.status_code == 409
    body = response.json()
    assert body["total_price"] == pytest.approx(shown + ADDONS["GPS"].price)
    assert body["currency"] == "EUR"
    # Mit dem neuen Preis geht es.
    assert confirm(draft).status_code == 200


def test_confirm_requires_the_required_terms():
    draft = ready_booking()
    assert confirm(draft, consent_ids=[]).status_code == 422
    assert confirm(draft, consent_ids=["TEXT_MESSAGE_V2"]).status_code == 422


def test_confirm_rejects_unknown_terms():
    assert confirm(ready_booking(), consent_ids=TERMS_OK + ["MADE_UP"]).status_code == 422


def test_text_message_terms_are_a_yes_or_no_choice():
    assert confirm(ready_booking(), consent_ids=TERMS_OK + ["TEXT_MESSAGE_V2", "NO_TEXT_MESSAGE"]).status_code == 422
    assert confirm(ready_booking(), consent_ids=TERMS_OK + ["NO_TEXT_MESSAGE"]).status_code == 200
    assert confirm(ready_booking(), consent_ids=TERMS_OK + ["TEXT_MESSAGE_V2"]).status_code == 200


@pytest.mark.parametrize("body", [
    {"confirmed": False, "agreed_total_price": 100.0, "consent_ids": TERMS_OK},
    {"agreed_total_price": 100.0, "consent_ids": TERMS_OK},          # confirmed fehlt
    {"confirmed": True, "consent_ids": TERMS_OK},                    # Preis fehlt
    {"confirmed": True, "agreed_total_price": 0, "consent_ids": TERMS_OK},
])
def test_confirm_needs_an_explicit_yes_and_a_price(body):
    draft = ready_booking()
    assert client.post(url(draft, "confirm"), json=body).status_code == 422


def test_nothing_is_confirmed_by_the_other_steps():
    # Entwurf, Wahl, Fahrer und Zusammenfassung erzeugen nie eine Reservierung.
    draft = ready_booking()
    client.get(url(draft, "summary"))
    assert "reservation" not in client.get(url(draft, "summary")).text.lower()


# --- Fehlerfälle ------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path,body", [
    ("get", "mileage-plans", None), ("put", "mileage-plan", {"plan_number": "LIMITED"}),
    ("get", "protection", None), ("put", "protection", {"package_id": None}),
    ("get", "addons", None), ("put", "addons", {"items": []}), ("put", "driver", DRIVER),
    ("get", "summary", None),
    ("post", "confirm", {"confirmed": True, "agreed_total_price": 10.0, "consent_ids": TERMS_OK}),
])
def test_unknown_booking_is_404(method, path, body):
    response = getattr(client, method)(f"/api/bookings/DOES-NOT-EXIST/{path}", **({"json": body} if body else {}))
    assert response.status_code == 404
    assert "expire" in response.json()["detail"]


def test_real_mode_is_not_available_yet(monkeypatch):
    app.dependency_overrides.clear()
    monkeypatch.setenv("USE_MOCK_MCP", "0")
    body = {"offer_matrix_id": "M1", "offer_id": OFFER_ID}
    assert client.post("/api/bookings", json=body).status_code == 501
