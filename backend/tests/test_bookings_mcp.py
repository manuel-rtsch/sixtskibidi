"""McpBookingService gegen einen Fake-Server, der die echten gespeicherten Antworten von Sixt liefert.

Wichtig: Diese Tests rufen Sixt nie wirklich auf. Insbesondere wird ConfirmBooking nur gegen den Fake
aufgerufen; ob und wie Sixt darauf antwortet, haben wir nie gesehen (wir bestätigen nie zum Testen).
"""
import copy
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.bookings import get_booking_service
from app.main import app
from app.mcp.client import McpError, McpToolError
from app.schemas_booking import DriverDetails
from app.services.bookings import (BookingDisabled, BookingNotFound, BookingNotReady, InvalidChoice,
                                   PriceChanged)
from app.services.bookings_mcp import McpBookingService

FIXTURES = Path(__file__).parent / "fixtures" / "booking"
BOOKING_ID = "3adc2b62-b1f7-495a-b8a7-5a8adcdf4828"

# Die echten Fehlertexte aus unseren Proben (siehe Gespräch/README).
ERR_UNKNOWN_BOOKING = "unknown booking_id for this customer; call CreateBooking first"
ERR_BAD_PLAN = "ConfigureMileagePlanWebsite: rpc error: code = InvalidArgument desc = ERROR_INVALID_MILEAGE_PLAN"
ERR_BAD_ADDON = "ConfigureAddOnsWebsite: rpc error: code = InvalidArgument desc = ERROR_INVALID_ADDONS_REQUESTED"
ERR_PHONE = "phone_number must include the country code, e.g. +49 151 12345678"
ERR_TOO_YOUNG = "the driver is too young for this vehicle; choose another offer or driver"

DRIVER = DriverDetails(first_name="Max", last_name="Mustermann", email="max@example.com",
                       phone_number="+49 151 12345678", date_of_birth="1999-05-17")


def real(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["result"]


DEFAULTS = {
    "CreateBooking": lambda args: real("create_booking"),
    "GetMileagePlans": lambda args: real("get_mileage_plans"),
    "ConfigureMileagePlan": lambda args: real("configure_mileage_plan"),
    "GetProtectionPackages": lambda args: real("get_protection_packages"),
    "GetAddOns": lambda args: real("get_addons"),
    "ConfigureAddOns": lambda args: real("configure_protection" if "packages" in args else "configure_addons"),
    "ConfigureDriver": lambda args: real("configure_driver"),
    "GetBookingSummary": lambda args: real("get_booking_summary"),
    "ConfirmBooking": lambda args: {"reservation_number": "R-TEST-1"},
}


class FakeSixt:
    """Ersatz für McpClient: merkt sich jeden Aufruf und liefert echte Antworten oder einen Fehler."""

    def __init__(self, **overrides):
        self.calls: list[tuple[str, dict]] = []
        self._handlers = {**DEFAULTS, **overrides}

    def call_tool(self, name, arguments=None):
        self.calls.append((name, copy.deepcopy(arguments or {})))
        handler = self._handlers[name]
        if isinstance(handler, Exception):
            raise handler
        return handler(arguments or {}) if callable(handler) else handler

    def tools(self) -> list[str]:
        return [name for name, _ in self.calls]

    def args(self, tool: str) -> dict:
        return next(args for name, args in self.calls if name == tool)


def make(allowed: bool = False, **overrides) -> tuple[McpBookingService, FakeSixt]:
    fake = FakeSixt(**overrides)
    return McpBookingService(fake, confirm_allowed=lambda: allowed), fake


def tool_error(text: str) -> McpToolError:
    return McpToolError("SomeTool", text)


# --- Entwurf ----------------------------------------------------------------------------------

def test_create_calls_createbooking_and_maps_the_answer():
    service, fake = make()
    draft = service.create("MATRIX-1", "MBMR-11-11", "EUR", search=None)
    assert fake.tools() == ["CreateBooking"]
    assert fake.args("CreateBooking") == {"offer_matrix_id": "MATRIX-1", "offer_id": "MBMR-11-11",
                                          "currency": "EUR", "language": "en"}
    assert draft.booking_id == BOOKING_ID
    assert (draft.total_price, draft.currency) == (78.98, "EUR")
    assert draft.vehicle.title == "Fiat 500"
    assert draft.missing_driver_fields == ["first_name", "last_name", "email", "phone_number", "date_of_birth"]


def test_a_known_currency_is_sent_with_later_calls():
    service, fake = make()
    service.create("M", "O", None, None)
    service.mileage_plans(BOOKING_ID)
    assert fake.args("GetMileagePlans")["currency"] == "EUR"
    assert fake.args("GetMileagePlans")["booking_id"] == BOOKING_ID


# --- Kilometerpaket, Schutz, Extras -----------------------------------------------------------

def test_mileage_plans():
    service, _ = make()
    plans = service.mileage_plans(BOOKING_ID)
    assert [(p.plan_number, p.selected) for p in plans.plans] == [("1", True), ("2", False)]
    assert plans.auto_selected is False and plans.total_price == 78.98


def test_choosing_a_mileage_plan_sends_it_and_returns_the_new_price():
    service, fake = make()
    totals = service.choose_mileage(BOOKING_ID, "2")
    assert fake.args("ConfigureMileagePlan")["plan_number"] == "2"
    assert totals.total_price == 81.98


def test_missing_driver_fields_are_remembered_between_steps():
    # ConfigureMileagePlan nennt sie nicht; wir merken uns den Stand aus CreateBooking.
    service, _ = make()
    service.create("M", "O", None, None)
    assert service.choose_mileage(BOOKING_ID, "2").missing_driver_fields == [
        "first_name", "last_name", "email", "phone_number", "date_of_birth"]
    assert service.set_driver(BOOKING_ID, DRIVER).missing_driver_fields == []
    assert service.choose_mileage(BOOKING_ID, "1").missing_driver_fields == []


def test_protection_packages_and_choosing_one():
    service, fake = make()
    packages = service.protection_packages(BOOKING_ID)
    assert [p.id for p in packages.packages] == ["999999", "1001616", "1005200", "1004532"]
    totals = service.choose_protection(BOOKING_ID, "1005200")
    assert fake.args("ConfigureAddOns")["packages"] == ["1005200"]
    assert totals.total_price == 135.49


def test_no_protection_is_sixts_own_package():
    service, fake = make()
    service.choose_protection(BOOKING_ID, None)
    assert fake.args("ConfigureAddOns")["packages"] == ["999999"]


def test_addons_listing_and_choosing():
    service, fake = make()
    listing = service.addons(BOOKING_ID)
    assert len(listing.addons) == 14
    assert listing.total_price == 135.49  # Stand der gespeicherten Antwort nach Kilometer- und Schutzwahl
    totals = service.choose_addons(BOOKING_ID, {"BS": 1, "NG": 1})
    assert fake.args("ConfigureAddOns")["product_options"] == [
        {"charge_code": "BS", "quantity": 1}, {"charge_code": "NG", "quantity": 1}]
    assert totals.total_price == 199.49


def test_the_addon_limit_is_checked_by_us_because_sixt_does_not():
    service, fake = make()
    with pytest.raises(InvalidChoice, match="At most 1"):
        service.choose_addons(BOOKING_ID, {"NG": 2})  # GPS: max 1, Sixt würde es durchlassen
    assert "ConfigureAddOns" not in fake.tools()


def test_unknown_addon_is_left_to_sixt_to_reject():
    service, _ = make(ConfigureAddOns=tool_error(ERR_BAD_ADDON))
    with pytest.raises(InvalidChoice, match="ERROR_INVALID_ADDONS_REQUESTED"):
        service.choose_addons(BOOKING_ID, {"ZZ": 1})


# --- Fahrer, Zusammenfassung ------------------------------------------------------------------

def test_set_driver_sends_the_fields_sixt_expects():
    service, fake = make()
    totals = service.set_driver(BOOKING_ID, DRIVER)
    args = fake.args("ConfigureDriver")
    assert args["first_name"] == "Max" and args["last_name"] == "Mustermann"
    assert args["phone_number"] == "+49 151 12345678"
    assert args["date_of_birth"] == "1999-05-17"  # als Text, nicht als date-Objekt
    assert "street" not in args  # nicht gesetzte Felder werden nicht gesendet
    assert totals.missing_driver_fields == []


def test_summary_is_mapped():
    service, _ = make()
    summary = service.summary(BOOKING_ID)
    assert summary.total_price == 199.49 and summary.payment_plan == "pay on pickup"
    assert summary.mileage.name == "Unlimited kilometers"


# --- Fehler übersetzen ------------------------------------------------------------------------

@pytest.mark.parametrize("tool,call,error,expected", [
    ("GetBookingSummary", lambda s: s.summary("x"), ERR_UNKNOWN_BOOKING, BookingNotFound),
    ("ConfigureMileagePlan", lambda s: s.choose_mileage("x", "1"), ERR_UNKNOWN_BOOKING, BookingNotFound),
    ("ConfigureMileagePlan", lambda s: s.choose_mileage("x", "99"), ERR_BAD_PLAN, InvalidChoice),
    ("ConfigureAddOns", lambda s: s.choose_protection("x", "GOLD"), ERR_BAD_ADDON, InvalidChoice),
    ("ConfigureDriver", lambda s: s.set_driver("x", DRIVER), ERR_PHONE, InvalidChoice),
    ("ConfigureDriver", lambda s: s.set_driver("x", DRIVER), ERR_TOO_YOUNG, InvalidChoice),
    ("CreateBooking", lambda s: s.create("M", "O", None, None), "offer expired", BookingNotFound),
])
def test_tool_errors_become_our_errors(tool, call, error, expected):
    service, _ = make(**{tool: tool_error(error)})
    with pytest.raises(expected) as info:
        call(service)
    assert error in str(info.value)  # die Meldung von Sixt geht nicht verloren


def test_driver_error_text_reaches_the_user():
    service, _ = make(ConfigureDriver=tool_error(ERR_TOO_YOUNG))
    with pytest.raises(InvalidChoice, match="too young"):
        service.set_driver(BOOKING_ID, DRIVER)


def test_transport_errors_are_not_disguised():
    service, _ = make(GetBookingSummary=McpError("server down"))
    with pytest.raises(McpError, match="server down"):
        service.summary(BOOKING_ID)


# --- Bestätigen: die Sicherheitstests ---------------------------------------------------------

def test_confirm_is_disabled_by_default_and_never_reaches_sixt():
    service, fake = make(allowed=False)
    with pytest.raises(BookingDisabled):
        service.confirm(BOOKING_ID, 199.49, [])
    assert fake.calls == []  # nicht einmal die Zusammenfassung wird geholt


def test_the_default_switch_reads_the_environment(monkeypatch):
    fake = FakeSixt()
    service = McpBookingService(fake)  # echter Standard: allow_real_booking()
    monkeypatch.delenv("ALLOW_REAL_BOOKING", raising=False)
    with pytest.raises(BookingDisabled):
        service.confirm(BOOKING_ID, 199.49, [])
    monkeypatch.setenv("ALLOW_REAL_BOOKING", "0")
    with pytest.raises(BookingDisabled):
        service.confirm(BOOKING_ID, 199.49, [])
    assert "ConfirmBooking" not in fake.tools()
    monkeypatch.setenv("ALLOW_REAL_BOOKING", "1")
    assert service.confirm(BOOKING_ID, 199.49, []).reservation_number == "R-TEST-1"


def test_confirm_checks_everything_then_sends_the_price_as_sixt_wants_it():
    service, fake = make(allowed=True)
    reservation = service.confirm(BOOKING_ID, 199.49, ["NO_SMS"])
    assert fake.tools() == ["GetBookingSummary", "ConfirmBooking"]
    args = fake.args("ConfirmBooking")
    assert args["confirmed"] is True
    assert args["agreed_total_price"] == "199.49 EUR"
    assert args["consent_ids"] == ["NO_SMS"]
    assert (reservation.reservation_number, reservation.total_price, reservation.currency) == ("R-TEST-1", 199.49, "EUR")


def test_confirm_without_consents_sends_no_consent_list():
    service, fake = make(allowed=True)
    service.confirm(BOOKING_ID, 199.49, [])
    assert fake.args("ConfirmBooking")["consent_ids"] is None


def test_stale_price_is_refused_before_confirmbooking():
    service, fake = make(allowed=True)
    with pytest.raises(PriceChanged) as info:
        service.confirm(BOOKING_ID, 150.00, [])
    assert info.value.total_price == 199.49
    assert "ConfirmBooking" not in fake.tools()


def test_missing_driver_fields_stop_the_confirmation():
    def summary_without_driver(args):
        raw = real("get_booking_summary")
        raw["missing_driver_fields"] = ["phone", "birthdate"]
        return raw

    service, fake = make(allowed=True, GetBookingSummary=summary_without_driver)
    with pytest.raises(BookingNotReady) as info:
        service.confirm(BOOKING_ID, 199.49, [])
    assert info.value.missing == ["driver.phone_number", "driver.date_of_birth"]
    assert "ConfirmBooking" not in fake.tools()


@pytest.mark.parametrize("consent_ids", [["MADE_UP"], ["TEXT_MESSAGE_V2", "NO_SMS"]])
def test_invalid_consents_stop_the_confirmation(consent_ids):
    service, fake = make(allowed=True)
    with pytest.raises(InvalidChoice):
        service.confirm(BOOKING_ID, 199.49, consent_ids)
    assert "ConfirmBooking" not in fake.tools()


@pytest.mark.parametrize("answer,number", [
    ({"reservation_number": "A1"}, "A1"), ({"reservation_id": "B2"}, "B2"),
    ({"reservation_no": 12345}, "12345"), ({"reservation": "C3"}, "C3"),
])
def test_the_reservation_number_is_found_under_several_names(answer, number):
    service, _ = make(allowed=True, ConfirmBooking=answer)
    assert service.confirm(BOOKING_ID, 199.49, []).reservation_number == number


def test_an_answer_without_reservation_number_is_reported_with_the_raw_answer():
    service, _ = make(allowed=True, ConfirmBooking={"status": "ok", "next_step": "none"})
    with pytest.raises(McpError, match="no reservation number.*status"):
        service.confirm(BOOKING_ID, 199.49, [])


# --- über die API ------------------------------------------------------------------------------

def test_api_confirm_is_403_while_real_booking_is_disabled():
    service, fake = make(allowed=False)
    app.dependency_overrides[get_booking_service] = lambda: service
    response = TestClient(app).post(f"/api/bookings/{BOOKING_ID}/confirm", json={
        "confirmed": True, "agreed_total_price": 199.49, "consent_ids": []})
    assert response.status_code == 403
    assert "ALLOW_REAL_BOOKING" in response.json()["detail"]
    assert fake.calls == []


def test_api_unknown_booking_is_404_and_bad_choice_is_422():
    service, _ = make(GetBookingSummary=tool_error(ERR_UNKNOWN_BOOKING),
                      ConfigureMileagePlan=tool_error(ERR_BAD_PLAN))
    app.dependency_overrides[get_booking_service] = lambda: service
    api = TestClient(app)
    assert api.get("/api/bookings/nope/summary").status_code == 404
    assert api.put(f"/api/bookings/{BOOKING_ID}/mileage-plan", json={"plan_number": "99"}).status_code == 422


def test_api_transport_error_is_502():
    service, _ = make(GetBookingSummary=McpError("down"))
    app.dependency_overrides[get_booking_service] = lambda: service
    assert TestClient(app).get(f"/api/bookings/{BOOKING_ID}/summary").status_code == 502
