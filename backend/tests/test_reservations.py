"""My Garage: Reservierung nachschlagen und stornieren.

Mock: ein Ablauf durch die API (Buchung bestätigen, dann nachschlagen und stornieren).
Echte Variante: gegen einen Fake-Server. ACHTUNG: Die Antwortformen von GetBooking und CancelBooking sind
eine Annahme, weil wir nie eine echte Reservierung gesehen haben (siehe app/services/booking_map.py).
"""
import logging
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.api.bookings import get_booking_service
from app.api.reservations import get_reservation_service
from app.main import app
from app.mcp.client import McpError, McpToolError
from app.schemas_booking import CancelCost
from app.services import booking_map as bm
from app.services.bookings import BookingDisabled, MockBookingService
from app.services.reservations import (CancellationCostChanged, CancellationNotPossible, McpReservationService,
                                       MockReservationService, ReservationNotFound)
from tests.test_bookings import DRIVER, OFFER_ID
from tests.test_bookings_mcp import FakeSixt

client = TestClient(app)

LAST, EMAIL = DRIVER["last_name"], DRIVER["email"]


def search(days_ahead: int) -> dict:
    pickup = date.today() + timedelta(days=days_ahead)
    return {"pickup_location_id": "BRANCH:11", "return_location_id": "BRANCH:110",
            "pickup_date": pickup.isoformat(), "return_date": (pickup + timedelta(days=3)).isoformat(),
            "pickup_time": "10:00", "return_time": "18:00"}


@pytest.fixture
def garage():
    """Mock-Buchung und Mock-My-Garage teilen sich denselben Speicher, wie in der App."""
    bookings = MockBookingService()
    app.dependency_overrides[get_booking_service] = lambda: bookings
    app.dependency_overrides[get_reservation_service] = lambda: MockReservationService(bookings)
    return bookings


def book(days_ahead: int = 10) -> dict:
    """Bucht im Mock ein Auto und gibt die Bestätigung zurück."""
    draft = client.post("/api/bookings", json={"offer_matrix_id": "M", "offer_id": OFFER_ID, "search": search(days_ahead)}).json()
    base = f"/api/bookings/{draft['booking_id']}"
    assert client.put(f"{base}/driver", json=DRIVER).status_code == 200
    total = client.get(f"{base}/summary").json()["total_price"]
    done = client.post(f"{base}/confirm", json={"confirmed": True, "agreed_total_price": total, "consent_ids": []})
    assert done.status_code == 200
    return done.json()


def lookup_body(reservation: dict, **change) -> dict:
    return {"reservation_number": reservation["reservation_number"], "last_name": LAST, "email": EMAIL, **change}


# --- Nachschlagen (Mock) ----------------------------------------------------------------------

def test_lookup_shows_the_reservation_made_in_the_booking_flow(garage):
    reservation = book()
    data = client.post("/api/reservations/lookup", json=lookup_body(reservation)).json()
    assert data["reservation_number"] == reservation["reservation_number"]
    assert data["status"] == "confirmed"
    assert data["vehicle"]["group_type"] and data["vehicle"]["title"]
    assert data["pickup"]["location"] == "München Flughafen" and data["dropoff"]["location"] == "Frankfurt a. M. Flughafen"
    assert data["pickup"]["time"] == "10:00"
    assert data["driver"]["last_name"] == LAST
    assert data["total_price"] == reservation["total_price"] and data["currency"] == "EUR"


def test_name_and_email_match_regardless_of_case_and_spaces(garage):
    reservation = book()
    body = lookup_body(reservation, last_name="  mUSTERMANN ", email=" MAX@Example.COM ")
    assert client.post("/api/reservations/lookup", json=body).status_code == 200


@pytest.mark.parametrize("change", [
    {"last_name": "Anders"}, {"email": "jemand@example.com"}, {"reservation_number": "MOCK-RES-0000000"},
])
def test_wrong_details_all_give_the_same_404(garage, change):
    # Die Antwort verrät nicht, ob Nummer, Name oder E-Mail falsch war.
    reservation = book()
    response = client.post("/api/reservations/lookup", json=lookup_body(reservation, **change))
    assert response.status_code == 404
    assert response.json()["detail"] == "No reservation found for these details"


def test_a_draft_that_was_never_confirmed_is_not_a_reservation(garage):
    draft = client.post("/api/bookings", json={"offer_matrix_id": "M", "offer_id": OFFER_ID}).json()
    client.put(f"/api/bookings/{draft['booking_id']}/driver", json=DRIVER)
    body = {"reservation_number": draft["booking_id"], "last_name": LAST, "email": EMAIL}
    assert client.post("/api/reservations/lookup", json=body).status_code == 404


@pytest.mark.parametrize("body", [
    {}, {"reservation_number": "X", "last_name": "A"}, {"reservation_number": "", "last_name": "A", "email": "a@b.de"},
    {"reservation_number": "X", "last_name": "A", "email": "kaputt"},
])
def test_invalid_lookup_input_is_422(garage, body):
    assert client.post("/api/reservations/lookup", json=body).status_code == 422


def test_the_email_error_names_the_field(garage):
    detail = client.post("/api/reservations/lookup", json={"reservation_number": "X", "last_name": "A", "email": "kaputt"}).json()["detail"]
    assert detail[0]["loc"][-1] == "email" and "valid email" in detail[0]["msg"]


def test_personal_data_never_goes_into_the_url(garage):
    # Alles läuft als POST mit Body: GET wird nicht angeboten.
    reservation = book()
    assert client.get("/api/reservations/lookup", params=lookup_body(reservation)).status_code == 405


# --- Stornieren (Mock) ------------------------------------------------------------------------

def test_early_cancellation_is_free(garage):
    reservation = book(days_ahead=10)
    preview = client.post("/api/reservations/cancel-preview", json=lookup_body(reservation)).json()
    assert preview["can_cancel"] is True
    assert preview["cancellation_cost"] == {"amount": 0.0, "currency": "EUR"}


def test_late_cancellation_costs_a_share_of_the_total(garage):
    reservation = book(days_ahead=1)
    cost = client.post("/api/reservations/cancel-preview", json=lookup_body(reservation)).json()["cancellation_cost"]
    assert cost["amount"] == pytest.approx(reservation["total_price"] * 0.20, abs=0.01) and cost["amount"] > 0


def cancel_body(reservation: dict, amount: float, currency: str = "EUR", **change) -> dict:
    return {**lookup_body(reservation), "confirmed": True, "agreed_amount": amount, "agreed_currency": currency, **change}


def test_cancelling_at_the_agreed_cost_works_and_is_visible_afterwards(garage):
    reservation = book(days_ahead=1)
    cost = client.post("/api/reservations/cancel-preview", json=lookup_body(reservation)).json()["cancellation_cost"]
    response = client.post("/api/reservations/cancel", json=cancel_body(reservation, cost["amount"]))
    assert response.status_code == 200
    assert response.json() == {"reservation_number": reservation["reservation_number"], "cancelled": True,
                               "cancellation_cost": cost}
    assert client.post("/api/reservations/lookup", json=lookup_body(reservation)).json()["status"] == "cancelled"


def test_a_stale_cost_is_refused_and_returns_the_current_one(garage):
    reservation = book(days_ahead=1)
    cost = client.post("/api/reservations/cancel-preview", json=lookup_body(reservation)).json()["cancellation_cost"]
    response = client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0))
    assert response.status_code == 409
    assert response.json()["cancellation_cost"] == cost
    # Nichts wurde storniert.
    assert client.post("/api/reservations/lookup", json=lookup_body(reservation)).json()["status"] == "confirmed"


def test_a_different_currency_is_refused(garage):
    reservation = book()
    assert client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0, "USD")).status_code == 409


def test_a_reservation_cannot_be_cancelled_twice(garage):
    reservation = book()
    assert client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0)).status_code == 200
    again = client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0))
    assert again.status_code == 409 and "already cancelled" in again.json()["detail"]
    preview = client.post("/api/reservations/cancel-preview", json=lookup_body(reservation)).json()
    assert preview["can_cancel"] is False and "already cancelled" in preview["reason"]


def test_cancelling_someone_elses_reservation_is_a_404(garage):
    reservation = book()
    response = client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0, email="fremd@example.com"))
    assert response.status_code == 404
    assert client.post("/api/reservations/lookup", json=lookup_body(reservation)).json()["status"] == "confirmed"


@pytest.mark.parametrize("change", [{"confirmed": False}, {"agreed_amount": -1}, {"agreed_currency": "EURO"}])
def test_cancel_needs_an_explicit_yes_and_valid_amounts(garage, change):
    reservation = book()
    assert client.post("/api/reservations/cancel", json=cancel_body(reservation, 0.0, **change)).status_code == 422
    assert client.post("/api/reservations/lookup", json=lookup_body(reservation)).json()["status"] == "confirmed"


def test_the_service_is_chosen_by_the_mock_switch(monkeypatch):
    monkeypatch.setenv("USE_MOCK_MCP", "1")
    assert isinstance(get_reservation_service(), MockReservationService)
    monkeypatch.setenv("USE_MOCK_MCP", "0")
    assert isinstance(get_reservation_service(), McpReservationService)


# --- Übersetzer (Formen sind Annahmen) --------------------------------------------------------

def test_normalize_reservation_reads_the_assumed_shape():
    raw = {"reservation_id": "ABC123", "status": "CONFIRMED", "vehicle": {
               "title": "Fiat 500", "sub_title": "or similar", "group_type": "SEDAN", "transmission": "manual", "passengers": 2},
           "pickup_at": "2026-12-02 10:00:00", "pickup_location": "Munich Airport",
           "return_at": "2026-12-05 10:00:00", "return_location": "Munich Airport",
           "driver": {"first_name": "Max", "last_name": "Mustermann", "email": "m@example.com", "extra": "ignored"},
           "total_price": "199.49 EUR"}
    r = bm.normalize_reservation(raw, "FALLBACK")
    assert (r.reservation_number, r.status, r.vehicle.title) == ("ABC123", "confirmed", "Fiat 500")
    assert (str(r.pickup.date), r.pickup.time, r.dropoff.location) == ("2026-12-02", "10:00", "Munich Airport")
    assert r.driver.last_name == "Mustermann" and (r.total_price, r.currency) == (199.49, "EUR")


def test_normalize_reservation_survives_missing_and_odd_fields():
    r = bm.normalize_reservation({"pickup_at": "bald", "pickup_location": "X"}, "R-1")
    assert r.reservation_number == "R-1" and r.status == "unknown"
    assert r.vehicle is None and r.driver is None and r.total_price is None
    assert r.pickup.location == "X" and r.pickup.date is None  # unbekanntes Datumsformat: nur der Ort bleibt


@pytest.mark.parametrize("key", ["reservation_id", "reservation_number", "reservation_no"])
def test_normalize_reservation_accepts_several_number_names(key):
    assert bm.normalize_reservation({key: "Z9"}, "FALLBACK").reservation_number == "Z9"


@pytest.mark.parametrize("raw,expected", [
    ({"can_cancel": True, "cancellation_cost": {"amount": 25, "currency": "eur"}}, (True, 25.0, "EUR")),
    ({"cancellable": False, "reason": "too late"}, (False, None, None)),
    ({"cancellation_cost": "12.50 EUR"}, (None, 12.5, "EUR")),
    ({"cancellation_cost": {"amount": "0.00", "currency": "EUR"}}, (None, 0.0, "EUR")),
    ({"cancellation_cost": 30, "currency": "EUR"}, (None, 30.0, "EUR")),
    ({}, (None, None, None)),
])
def test_normalize_cancel_preview(raw, expected):
    preview = bm.normalize_cancel_preview(raw, "R1")
    cost = preview.cancellation_cost
    assert (preview.can_cancel, cost.amount if cost else None, cost.currency if cost else None) == expected


def test_a_cost_without_currency_is_an_error_not_a_guess():
    with pytest.raises(McpError, match="without currency"):
        bm.normalize_cancel_preview({"cancellation_cost": 30}, "R1")


# --- Echte Variante gegen den Fake-Server ----------------------------------------------------

NUMBER = "R-4711"
BOOKING_RAW = {"reservation_id": NUMBER, "status": "confirmed", "pickup_location": "Munich Airport",
               "pickup_at": "2026-12-02 10:00:00", "total_price": "199.49 EUR"}


def preview_raw(amount=25.0, can=True):
    return {"can_cancel": can, "cancellation_cost": {"amount": amount, "currency": "EUR"}}


def real(allowed=False, cancel_handler=None, **overrides):
    def default_cancel(args):
        return preview_raw() if args["confirmed"] is False else {"status": "cancelled"}

    handlers = {"GetBooking": lambda args: BOOKING_RAW, "CancelBooking": cancel_handler or default_cancel, **overrides}
    fake = FakeSixt(**handlers)
    return McpReservationService(fake, cancel_allowed=lambda: allowed), fake


def calls(fake, tool):
    return [args for name, args in fake.calls if name == tool]


def test_lookup_sends_the_three_values_sixt_wants():
    service, fake = real()
    details = service.lookup(NUMBER, " Mustermann ", " max@example.com ")
    assert calls(fake, "GetBooking") == [{"reservation_id": NUMBER, "last_name": "Mustermann",
                                          "email": "max@example.com", "language": "en"}]
    assert (details.reservation_number, details.status, details.total_price) == (NUMBER, "confirmed", 199.49)


def test_a_failed_lookup_never_reveals_sixts_reason_but_hints_at_the_delay():
    service, _ = real(GetBooking=McpToolError("GetBooking", "email does not match the reservation"))
    with pytest.raises(ReservationNotFound) as info:
        service.lookup(NUMBER, "Mustermann", "x@example.com")
    message = str(info.value)
    assert message.startswith("No reservation found for these details")
    assert "email does not match" not in message  # nicht verraten, was davon nicht stimmt
    # Echter Text von Sixt: eine gerade bestätigte Reservierung kann bis zu einer Minute fehlen.
    assert "wait a minute" in message


def test_transport_errors_are_not_disguised_as_not_found():
    service, _ = real(GetBooking=McpError("server down"))
    with pytest.raises(McpError, match="server down"):
        service.lookup(NUMBER, "Mustermann", "max@example.com")


def test_the_preview_looks_up_first_because_sixt_requires_it():
    service, fake = real()
    preview = service.cancel_preview(NUMBER, "Mustermann", "max@example.com")
    assert fake.tools() == ["GetBooking", "CancelBooking"]
    assert calls(fake, "CancelBooking")[0]["confirmed"] is False
    assert preview.can_cancel is True and preview.cancellation_cost == CancelCost(amount=25.0, currency="EUR")


def test_cancelling_is_disabled_by_default_and_never_reaches_sixt():
    service, fake = real(allowed=False)
    with pytest.raises(BookingDisabled):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR")
    assert fake.calls == []


def test_the_default_switch_reads_the_environment(monkeypatch):
    fake = FakeSixt(GetBooking=lambda a: BOOKING_RAW, CancelBooking=lambda a: preview_raw() if a["confirmed"] is False else {})
    service = McpReservationService(fake)  # echter Standard: allow_real_booking()
    monkeypatch.delenv("ALLOW_REAL_BOOKING", raising=False)
    with pytest.raises(BookingDisabled):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR")
    assert fake.calls == []
    monkeypatch.setenv("ALLOW_REAL_BOOKING", "1")
    assert service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR").cancelled is True


def test_cancelling_checks_the_cost_first_then_cancels_at_exactly_that_cost():
    service, fake = real(allowed=True)
    result = service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR")
    assert fake.tools() == ["GetBooking", "CancelBooking", "CancelBooking"]
    first, final = calls(fake, "CancelBooking")
    assert first["confirmed"] is False
    assert final["confirmed"] is True and final["agreed_amount"] == 25.0 and final["agreed_currency"] == "EUR"
    assert result.cancelled is True and result.cancellation_cost.amount == 25.0


def test_a_changed_cost_is_refused_before_the_final_call():
    service, fake = real(allowed=True)
    with pytest.raises(CancellationCostChanged) as info:
        service.cancel(NUMBER, "Mustermann", "max@example.com", 10.0, "EUR")
    assert info.value.cost.amount == 25.0
    assert [c["confirmed"] for c in calls(fake, "CancelBooking")] == [False]  # nie confirmed=true


def test_a_reservation_sixt_says_cannot_be_cancelled_is_not_cancelled():
    service, fake = real(allowed=True, cancel_handler=lambda a: {"can_cancel": False, "reason": "already cancelled"})
    with pytest.raises(CancellationNotPossible, match="already cancelled"):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 0.0, "EUR")
    assert [c["confirmed"] for c in calls(fake, "CancelBooking")] == [False]


def test_when_sixt_names_no_cost_only_a_zero_agreement_is_accepted():
    handler = lambda a: {"can_cancel": True} if a["confirmed"] is False else {"status": "cancelled"}  # noqa: E731
    service, _ = real(allowed=True, cancel_handler=handler)
    assert service.cancel(NUMBER, "Mustermann", "max@example.com", 0.0, "EUR").cancelled is True
    service, fake = real(allowed=True, cancel_handler=handler)
    with pytest.raises(CancellationCostChanged):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 5.0, "EUR")
    assert [c["confirmed"] for c in calls(fake, "CancelBooking")] == [False]


def test_a_refusal_in_the_final_call_becomes_cancellation_not_possible():
    def handler(args):
        if args["confirmed"] is False:
            return preview_raw()
        raise McpToolError("CancelBooking", "cancellation window closed")

    service, _ = real(allowed=True, cancel_handler=handler)
    with pytest.raises(CancellationNotPossible, match="window closed"):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR")


# --- Log ---------------------------------------------------------------------------------------

def test_logs_name_the_reservation_but_never_name_or_email(caplog):
    caplog.set_level(logging.DEBUG, logger="sixtskibidi")
    service, _ = real(allowed=True)
    service.lookup(NUMBER, "Geheimname", "geheim@example.com")
    service.cancel(NUMBER, "Geheimname", "geheim@example.com", 25.0, "EUR")
    assert NUMBER in caplog.text and "RESERVATION CANCELLED" in caplog.text
    assert "Geheimname" not in caplog.text and "geheim@example.com" not in caplog.text


def test_a_blocked_cancel_is_logged_and_never_looks_like_a_cancellation(caplog):
    caplog.set_level(logging.DEBUG, logger="sixtskibidi")
    service, _ = real(allowed=False)
    with pytest.raises(BookingDisabled):
        service.cancel(NUMBER, "Mustermann", "max@example.com", 25.0, "EUR")
    assert "cancel BLOCKED" in caplog.text
    assert "sending CancelBooking" not in caplog.text and "RESERVATION CANCELLED" not in caplog.text


# --- über die API ------------------------------------------------------------------------------

def test_api_cancel_is_403_while_real_booking_is_disabled():
    service, fake = real(allowed=False)
    app.dependency_overrides[get_reservation_service] = lambda: service
    response = client.post("/api/reservations/cancel", json={
        "reservation_number": NUMBER, "last_name": "Mustermann", "email": "max@example.com",
        "confirmed": True, "agreed_amount": 25.0, "agreed_currency": "EUR"})
    assert response.status_code == 403 and "ALLOW_REAL_BOOKING" in response.json()["detail"]
    assert fake.calls == []


def test_api_maps_real_errors_to_status_codes():
    service, _ = real(GetBooking=McpToolError("GetBooking", "no such reservation"))
    app.dependency_overrides[get_reservation_service] = lambda: service
    body = {"reservation_number": NUMBER, "last_name": "Mustermann", "email": "max@example.com"}
    assert client.post("/api/reservations/lookup", json=body).status_code == 404
    service, _ = real(GetBooking=McpError("down"))
    app.dependency_overrides[get_reservation_service] = lambda: service
    assert client.post("/api/reservations/lookup", json=body).status_code == 502
