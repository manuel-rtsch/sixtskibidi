import pytest
from fastapi.testclient import TestClient

from app.api.bookings import get_booking_service
from app.main import app
from app.services import bookings as bookings_module
from app.services.bookings import MockBookingService, _find_car
from app.services.offers import MockOfferService, SearchParams

client = TestClient(app)

OFFER_ID = MockOfferService().get_pool(SearchParams("BRANCH:11", None, None, None)).cars[0].offer_id
BASE_PRICE = _find_car(OFFER_ID).price_total

SEARCH = {"pickup_location_id": "BRANCH:11", "return_location_id": "BRANCH:110",
          "pickup_date": "2026-12-02", "return_date": "2026-12-05",
          "pickup_time": "10:00", "return_time": "18:00"}  # 3 Tage

DRIVER = {"first_name": "Max", "last_name": "Mustermann", "email": "max@example.com",
          "phone_number": "+49 151 12345678", "date_of_birth": "1999-05-17"}

# Preise aus den echten Antworten (pro Tag oder einmalig), für 3 Tage gerechnet.
UNLIMITED_KM = 2.70                 # einmalig
SMART, BASIC, ALL_IN = 14.00 * 3, 9.01 * 3, 22.71 * 3
GPS = 13.84 * 3                     # max 1
CHILD_SEAT = 16.99 * 3              # max 3
PRIORITY = 44.04                    # einmalig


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


def put(draft: dict, path: str, body: dict) -> dict:
    response = client.put(url(draft, path), json=body)
    assert response.status_code == 200, response.text
    return response.json()


def ready_booking() -> dict:
    """Ein Entwurf mit Fahrer, bereit zum Bestätigen (das Kilometerpaket ist vorgewählt)."""
    draft = create()
    put(draft, "driver", DRIVER)
    return draft


# --- Entwurf ----------------------------------------------------------------------------------

def test_create_returns_a_draft_with_the_car_and_its_price():
    draft = create()
    assert draft["booking_id"].startswith("MOCK-")
    assert draft["vehicle"]["title"] == _find_car(OFFER_ID).title
    assert draft["vehicle"]["group_type"] == _find_car(OFFER_ID).group_type
    assert draft["total_price"] == BASE_PRICE
    assert draft["currency"] == "EUR"
    assert draft["expires_in_minutes"] == 60
    assert draft["missing_driver_fields"] == ["first_name", "last_name", "email", "phone_number", "date_of_birth"]


def test_create_works_without_search_context():
    assert client.post("/api/bookings", json={"offer_matrix_id": "M1", "offer_id": OFFER_ID}).status_code == 201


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
    put(first, "mileage-plan", {"plan_number": "2"})
    assert client.get(url(second, "mileage-plans")).json()["total_price"] == BASE_PRICE


# --- Kilometerpaket ---------------------------------------------------------------------------

def test_the_first_mileage_plan_is_preselected_like_at_sixt():
    plans = client.get(url(create(), "mileage-plans")).json()
    assert [(p["plan_number"], p["title"], p["selected"]) for p in plans["plans"]] == [
        ("1", "900 km", True), ("2", "Unlimited kilometers", False)]
    assert plans["auto_selected"] is False
    limited, unlimited = plans["plans"]
    assert limited["extra_km_cost"] == 0.36 and limited["price"] is None
    assert unlimited["price"]["amount"] == 2.70 and unlimited["price"]["unit"] == "one_time"


def test_choosing_unlimited_kilometers_changes_the_price_and_the_selection():
    draft = create()
    totals = put(draft, "mileage-plan", {"plan_number": "2"})
    assert totals["total_price"] == pytest.approx(BASE_PRICE + UNLIMITED_KM)
    plans = client.get(url(draft, "mileage-plans")).json()
    assert [p["selected"] for p in plans["plans"]] == [False, True]
    assert plans["total_price"] == pytest.approx(BASE_PRICE + UNLIMITED_KM)


def test_unknown_mileage_plan_is_422():
    assert client.put(url(create(), "mileage-plan"), json={"plan_number": "9"}).status_code == 422


# --- Schutz -----------------------------------------------------------------------------------

def test_protection_packages_are_the_real_ones():
    packages = client.get(url(create(), "protection")).json()["packages"]
    assert [p["id"] for p in packages] == ["999999", "1001616", "1005200", "1004532"]
    assert packages[0]["name"] == "No extra protection" and packages[0]["stars"] is None
    assert [p["stars"] for p in packages[1:]] == [1, 2, 3]
    smart = packages[2]
    assert smart["price"] == {"label": "14.00 EUR / day", "amount": 14.0, "unit": "day"}
    assert smart["deductible"] == "No deductible" and smart["features"]
    assert not any(p["selected"] for p in packages)


def test_protection_is_priced_per_day_and_can_be_changed_and_removed():
    draft = create()
    assert put(draft, "protection", {"package_id": "1005200"})["total_price"] == pytest.approx(BASE_PRICE + SMART)
    assert put(draft, "protection", {"package_id": "1004532"})["total_price"] == pytest.approx(BASE_PRICE + ALL_IN)
    assert put(draft, "protection", {"package_id": "1001616"})["total_price"] == pytest.approx(BASE_PRICE + BASIC)
    assert put(draft, "protection", {"package_id": "999999"})["total_price"] == pytest.approx(BASE_PRICE)
    assert put(draft, "protection", {"package_id": None})["total_price"] == pytest.approx(BASE_PRICE)
    selected = [p["id"] for p in client.get(url(draft, "protection")).json()["packages"] if p["selected"]]
    assert selected == []


def test_unknown_protection_package_is_422():
    assert client.put(url(create(), "protection"), json={"package_id": "GOLD"}).status_code == 422


# --- Extras -----------------------------------------------------------------------------------

def test_addons_come_with_description_limits_and_price_units():
    addons = {a["charge_code"]: a for a in client.get(url(create(), "addons")).json()["addons"]}
    assert len(addons) == 14
    assert addons["CS"]["max_quantity"] == 3 and "children" in addons["CS"]["description"]
    assert addons["AD"]["price"]["unit"] == "day_and_driver"
    assert addons["M1"]["price"]["unit"] == "one_time"
    assert addons["BC"]["is_protection"] is True and addons["NG"]["is_protection"] is False
    assert all(a["quantity"] == 0 for a in addons.values())


def test_addons_add_keep_and_remove():
    draft = create()
    totals = put(draft, "addons", {"items": [{"charge_code": "NG", "quantity": 1},
                                              {"charge_code": "CS", "quantity": 2}]})
    assert totals["total_price"] == pytest.approx(BASE_PRICE + GPS + 2 * CHILD_SEAT)
    quantities = {a["charge_code"]: a["quantity"] for a in client.get(url(draft, "addons")).json()["addons"] if a["quantity"]}
    assert quantities == {"NG": 1, "CS": 2}

    # Nicht genannte Extras bleiben (wie bei ConfigureAddOns), Menge 0 entfernt eines.
    totals = put(draft, "addons", {"items": [{"charge_code": "NG", "quantity": 0},
                                              {"charge_code": "M1", "quantity": 1}]})
    assert totals["total_price"] == pytest.approx(BASE_PRICE + 2 * CHILD_SEAT + PRIORITY)


@pytest.mark.parametrize("items", [
    [{"charge_code": "JETPACK", "quantity": 1}],     # unbekannt
    [{"charge_code": "NG", "quantity": 2}],           # mehr als erlaubt (max 1)
    [{"charge_code": "CS", "quantity": 4}],           # mehr als erlaubt (max 3)
])
def test_invalid_addons_are_422(items):
    assert client.put(url(create(), "addons"), json={"items": items}).status_code == 422


def test_negative_or_huge_quantity_is_422():
    draft = create()
    for quantity in (-1, 10):
        assert client.put(url(draft, "addons"), json={"items": [{"charge_code": "NG", "quantity": quantity}]}).status_code == 422


# --- Fahrer -----------------------------------------------------------------------------------

def test_valid_driver_clears_the_missing_fields():
    assert put(create(), "driver", DRIVER)["missing_driver_fields"] == []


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
    assert client.put(url(create(), "driver"), json={**DRIVER, **change}).status_code == 422


@pytest.mark.parametrize("change,field,hint", [
    ({"phone_number": "0151 12345678"}, "phone_number", "country code"),
    ({"email": "not-an-email"}, "email", "valid email"),
    ({"date_of_birth": "2015-01-01"}, "date_of_birth", "at least 18"),
])
def test_driver_errors_name_the_field_and_say_what_to_do(change, field, hint):
    # Der Spieler soll eine Meldung sehen, die er versteht, keinen regulären Ausdruck.
    detail = client.put(url(create(), "driver"), json={**DRIVER, **change}).json()["detail"]
    assert detail[0]["loc"][-1] == field
    assert hint in detail[0]["msg"]
    assert "^" not in detail[0]["msg"]  # kein Regex in der Meldung


def test_driver_requires_the_mandatory_fields():
    draft = create()
    for name in ("first_name", "last_name", "email", "phone_number", "date_of_birth"):
        body = {k: v for k, v in DRIVER.items() if k != name}
        assert client.put(url(draft, "driver"), json=body).status_code == 422, name


# --- Zusammenfassung --------------------------------------------------------------------------

def test_summary_shows_everything_the_user_chose():
    draft = create()
    put(draft, "mileage-plan", {"plan_number": "2"})
    put(draft, "protection", {"package_id": "1005200"})
    put(draft, "addons", {"items": [{"charge_code": "CS", "quantity": 2}]})
    put(draft, "driver", DRIVER)

    summary = client.get(url(draft, "summary")).json()
    assert summary["vehicle"]["title"] == _find_car(OFFER_ID).title
    assert summary["mileage"]["name"] == "Unlimited kilometers"
    assert summary["protection"] == {"id": "1005200", "name": "Smart Protection", "quantity": 1,
                                     "price_label": "14.00 EUR / day"}
    assert [(e["id"], e["quantity"]) for e in summary["extras"]] == [("CS", 2)]
    assert summary["driver"]["last_name"] == "Mustermann" and summary["driver"]["date_of_birth"] == "1999-05-17"
    assert summary["missing_driver_fields"] == []
    assert summary["total_price"] == pytest.approx(BASE_PRICE + UNLIMITED_KM + SMART + 2 * CHILD_SEAT)
    assert summary["payment_plan"] == "pay on pickup"
    assert summary["payment_required_at_booking"] is False


def test_summary_defaults_have_the_preselected_mileage_and_no_protection():
    summary = client.get(url(create(), "summary")).json()
    assert summary["mileage"]["name"] == "900 km"
    assert summary["protection"] is None and summary["extras"] == [] and summary["driver"] is None


def test_summary_price_breakdown_adds_up_to_the_total():
    draft = create()
    put(draft, "protection", {"package_id": "1005200"})
    put(draft, "addons", {"items": [{"charge_code": "NG", "quantity": 1}]})
    summary = client.get(url(draft, "summary")).json()
    sections = {s["type"]: s for s in summary["price_breakdown"]}
    assert list(sections) == ["RENTAL_CHARGES", "TOTAL"]
    assert sum(line["amount"] for line in sections["RENTAL_CHARGES"]["lines"]) == pytest.approx(summary["total_price"], abs=0.01)
    assert sections["TOTAL"]["lines"][0]["amount"] == summary["total_price"]
    assert [line["description"] for line in sections["RENTAL_CHARGES"]["lines"]][1:] == [
        "Smart Protection", "GPS and Android Auto / Apple CarPlay"]


def test_summary_pickup_and_return_come_from_the_search():
    summary = client.get(url(create(), "summary")).json()
    assert summary["pickup"] == {"location": "München Flughafen", "date": "2026-12-02", "time": "10:00"}
    assert summary["dropoff"] == {"location": "Frankfurt a. M. Flughafen", "date": "2026-12-05", "time": "18:00"}


def test_summary_without_search_context_still_works():
    draft = client.post("/api/bookings", json={"offer_matrix_id": "M1", "offer_id": OFFER_ID}).json()
    summary = client.get(url(draft, "summary")).json()
    assert summary["pickup"] == {"location": None, "date": None, "time": None}


def test_summary_terms_match_what_sixt_sends():
    summary = client.get(url(create(), "summary")).json()
    terms = {t["consent_id"]: t for t in summary["terms"]}
    assert set(terms) == {"TEXT_MESSAGE_V2", "NO_SMS", "DISCLOSURE_CONSENT"}
    assert terms["DISCLOSURE_CONSENT"]["confirmation"] == "none"
    assert terms["TEXT_MESSAGE_V2"]["confirmation"] == terms["NO_SMS"]["confirmation"] == "optional"
    assert not any(t["required"] for t in terms.values())
    assert summary["expires_at"].endswith("Z")


# --- Bestätigen -------------------------------------------------------------------------------

def total_of(draft: dict) -> float:
    return client.get(url(draft, "summary")).json()["total_price"]


def confirm(draft: dict, **body):
    payload = {"confirmed": True, "agreed_total_price": total_of(draft), "consent_ids": [], **body}
    return client.post(url(draft, "confirm"), json=payload)


def test_confirm_creates_a_reservation_at_the_agreed_price():
    draft = ready_booking()
    response = confirm(draft)
    assert response.status_code == 200
    reservation = response.json()
    assert reservation["reservation_number"].startswith("MOCK-RES-")
    assert reservation["total_price"] == pytest.approx(BASE_PRICE)
    assert reservation["currency"] == "EUR"


def test_confirmed_booking_cannot_be_confirmed_or_changed_again():
    draft = ready_booking()
    assert confirm(draft).status_code == 200
    assert confirm(draft).status_code == 409
    assert client.put(url(draft, "mileage-plan"), json={"plan_number": "2"}).status_code == 409
    assert client.put(url(draft, "driver"), json=DRIVER).status_code == 409
    assert client.get(url(draft, "summary")).status_code == 200  # ansehen bleibt möglich


def test_confirm_needs_the_driver():
    draft = create()
    response = client.post(url(draft, "confirm"), json={
        "confirmed": True, "agreed_total_price": BASE_PRICE, "consent_ids": []})
    assert response.status_code == 409
    assert response.json()["missing"] == [
        "driver.first_name", "driver.last_name", "driver.email", "driver.phone_number", "driver.date_of_birth"]


def test_confirm_with_a_stale_price_is_refused_and_returns_the_new_price():
    draft = ready_booking()
    shown = total_of(draft)
    put(draft, "addons", {"items": [{"charge_code": "NG", "quantity": 1}]})
    response = client.post(url(draft, "confirm"), json={
        "confirmed": True, "agreed_total_price": shown, "consent_ids": []})
    assert response.status_code == 409
    body = response.json()
    assert body["total_price"] == pytest.approx(shown + GPS)
    assert body["currency"] == "EUR"
    assert confirm(draft).status_code == 200  # mit dem neuen Preis geht es


def test_confirm_rejects_unknown_terms():
    assert confirm(ready_booking(), consent_ids=["MADE_UP"]).status_code == 422


def test_text_message_terms_are_a_yes_or_no_choice():
    assert confirm(ready_booking(), consent_ids=["TEXT_MESSAGE_V2", "NO_SMS"]).status_code == 422
    assert confirm(ready_booking(), consent_ids=["NO_SMS"]).status_code == 200
    assert confirm(ready_booking(), consent_ids=["TEXT_MESSAGE_V2"]).status_code == 200


def test_statement_terms_may_be_sent_but_need_not_be():
    assert confirm(ready_booking(), consent_ids=["DISCLOSURE_CONSENT", "NO_SMS"]).status_code == 200


def test_required_terms_must_be_accepted(monkeypatch):
    # In Sixts Antwort ist keine Bedingung Pflicht; die Regel muss trotzdem gelten, falls es eine gibt.
    catalog = bookings_module._catalog()
    terms = [t.model_copy(update={"required": t.consent_id == "DISCLOSURE_CONSENT"}) for t in catalog["terms"]]
    monkeypatch.setattr(bookings_module, "_catalog", lambda: {**catalog, "terms": terms})
    draft = ready_booking()
    refused = confirm(draft, consent_ids=["NO_SMS"])
    assert refused.status_code == 422 and "DISCLOSURE_CONSENT" in refused.json()["detail"]
    assert confirm(draft, consent_ids=["DISCLOSURE_CONSENT"]).status_code == 200


@pytest.mark.parametrize("body", [
    {"confirmed": False, "agreed_total_price": 100.0, "consent_ids": []},
    {"agreed_total_price": 100.0, "consent_ids": []},          # confirmed fehlt
    {"confirmed": True, "consent_ids": []},                    # Preis fehlt
    {"confirmed": True, "agreed_total_price": 0, "consent_ids": []},
])
def test_confirm_needs_an_explicit_yes_and_a_price(body):
    assert client.post(url(ready_booking(), "confirm"), json=body).status_code == 422


# --- Fehlerfälle ------------------------------------------------------------------------------

@pytest.mark.parametrize("method,path,body", [
    ("get", "mileage-plans", None), ("put", "mileage-plan", {"plan_number": "1"}),
    ("get", "protection", None), ("put", "protection", {"package_id": None}),
    ("get", "addons", None), ("put", "addons", {"items": []}), ("put", "driver", DRIVER),
    ("get", "summary", None),
    ("post", "confirm", {"confirmed": True, "agreed_total_price": 10.0, "consent_ids": []}),
])
def test_unknown_booking_is_404(method, path, body):
    response = getattr(client, method)(f"/api/bookings/DOES-NOT-EXIST/{path}", **({"json": body} if body else {}))
    assert response.status_code == 404
    assert "expire" in response.json()["detail"]


def test_the_service_is_chosen_by_the_mock_switch(monkeypatch):
    # Nur die Auswahl prüfen, es wird nichts aufgerufen (Tests dürfen nie ins Netz).
    from app.api.bookings import get_booking_service as choose
    from app.services.bookings_mcp import McpBookingService
    monkeypatch.setenv("USE_MOCK_MCP", "1")
    assert isinstance(choose(), MockBookingService)
    monkeypatch.setenv("USE_MOCK_MCP", "0")
    assert isinstance(choose(), McpBookingService)
