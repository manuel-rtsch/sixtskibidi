"""Die Übersetzer gegen die echten, gespeicherten Antworten des Sixt-MCP."""
import json
from pathlib import Path

import pytest

from app.services import booking_map as bm

FIXTURES = Path(__file__).parent / "fixtures" / "booking"


def real(name: str) -> dict:
    """Das `result` einer echten Antwort."""
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))["result"]


# --- Preistexte -------------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("199.49 EUR", (199.49, "EUR")), ("0.36 EUR", (0.36, "EUR")), ("78.98 EUR", (78.98, "EUR")),
    ("-67.05 EUR", (-67.05, "EUR")), (" 5 USD ", (5.0, "USD")),
])
def test_parse_money(text, expected):
    assert bm.parse_money(text) == expected


@pytest.mark.parametrize("text", ["", "EUR", "199,49 EUR", "abc", "10 EUR / day"])
def test_parse_money_rejects_other_text(text):
    with pytest.raises(ValueError):
        bm.parse_money(text)


@pytest.mark.parametrize("label,amount,unit", [
    ("14.17 EUR / day", 14.17, "day"),
    ("112.05 EUR / one-time", 112.05, "one_time"),
    ("2.70 EUR one-time", 2.70, "one_time"),            # ohne Schrägstrich, so steht es beim Kilometerpaket
    ("13.84 EUR / day & driver", 13.84, "day_and_driver"),
    ("0.00 EUR / day", 0.0, "day"),
    ("5.00 EUR / hour", 5.0, None),                      # unbekannte Einheit
])
def test_parse_price_tag(label, amount, unit):
    tag = bm.parse_price_tag(label)
    assert (tag.label, tag.amount, tag.unit) == (label, amount, unit)


def test_unreadable_price_label_is_kept_as_text():
    tag = bm.parse_price_tag("ask at the counter")
    assert tag.label == "ask at the counter" and tag.amount is None


def test_missing_price_label_is_none():
    assert bm.parse_price_tag(None) is None and bm.parse_price_tag("") is None


def test_driver_field_names_are_mapped_to_ours():
    assert bm.map_driver_fields(["first_name", "last_name", "email", "phone", "birthdate"]) == [
        "first_name", "last_name", "email", "phone_number", "date_of_birth"]
    assert bm.map_driver_fields(None) == []


# --- CreateBooking ----------------------------------------------------------------------------

def test_create_booking_totals_and_missing_driver_fields():
    totals = bm.normalize_totals(real("create_booking"))
    assert (totals.total_price, totals.currency) == (78.98, "EUR")
    assert totals.missing_driver_fields == ["first_name", "last_name", "email", "phone_number", "date_of_birth"]


def test_create_booking_vehicle():
    vehicle = bm.normalize_vehicle(real("create_booking")["vehicle"])
    assert (vehicle.title, vehicle.subtitle, vehicle.group_type) == ("Fiat 500", "or similar | Sedan", "SEDAN")
    assert (vehicle.transmission, vehicle.passengers) == ("manual", 2)
    assert vehicle.image_url.startswith("https://www.sixt.com/")


def test_mileage_plans_default_is_preselected():
    plans = bm.normalize_mileage_plans(real("create_booking")["mileage_plans"])
    assert [(p.plan_number, p.selected) for p in plans] == [("1", True), ("2", False)]
    limited, unlimited = plans
    assert limited.title == "900 km" and limited.extra_km_cost == 0.36 and limited.price is None
    assert unlimited.price.amount == 2.70 and unlimited.price.unit == "one_time" and unlimited.extra_km_cost is None


def test_protection_packages_include_the_no_protection_option():
    packages = bm.normalize_packages(real("create_booking")["packages"])
    assert [p.id for p in packages] == ["999999", "1001616", "1005200", "1004532"]
    none, basic, smart, all_in = packages
    assert none.stars is None and none.price.amount == 0.0
    assert (basic.stars, smart.stars, all_in.stars) == (1, 2, 3)
    assert smart.price.amount == 14.0 and smart.price.unit == "day"
    assert smart.deductible == "No deductible" and len(all_in.features) == 4
    assert not any(p.selected for p in packages)


def test_addons_from_create_booking_use_name():
    addons = bm.normalize_addons(real("create_booking")["addons"])
    assert len(addons) == 20
    by_code = {a.charge_code: a for a in addons}
    assert by_code["NG"].name == "GPS and Android Auto / Apple CarPlay"
    assert by_code["TG"].is_protection and not by_code["NG"].is_protection
    assert all(a.quantity == 0 for a in addons)


# --- GetAddOns --------------------------------------------------------------------------------

def test_addons_from_get_addons_use_title_description_and_max_quantity():
    addons = bm.normalize_addons(real("get_addons")["addons"])
    assert len(addons) == 14
    child = next(a for a in addons if a.charge_code == "CS")
    assert child.name == "Child seat" and child.max_quantity == 3 and "children" in child.description
    assert next(a for a in addons if a.charge_code == "AD").price.unit == "day_and_driver"


def test_selected_addons_carry_their_quantity():
    addons = bm.normalize_addons(real("configure_addons")["addons"])
    chosen = {a.charge_code: a.quantity for a in addons if a.quantity}
    assert chosen == {"BS": 1, "NG": 1}


# --- Zwischenstände ---------------------------------------------------------------------------

def test_totals_follow_the_steps():
    steps = ["create_booking", "configure_mileage_plan", "configure_protection", "configure_addons", "configure_driver"]
    assert [bm.normalize_totals(real(name)).total_price for name in steps] == [78.98, 81.98, 135.49, 199.49, 199.49]


def test_driver_step_clears_the_missing_fields():
    assert bm.normalize_totals(real("configure_driver")).missing_driver_fields == []


# --- Zusammenfassung --------------------------------------------------------------------------

def test_summary():
    summary = bm.normalize_summary(real("get_booking_summary"))
    assert (summary.total_price, summary.currency) == (199.49, "EUR")
    assert summary.missing_driver_fields == []
    assert summary.vehicle.title == "Fiat 500"
    assert summary.pickup.location == "Munich Airport"
    assert (str(summary.pickup.date), summary.pickup.time) == ("2026-12-02", "10:00")
    assert (str(summary.dropoff.date), summary.dropoff.time) == ("2026-12-05", "10:00")
    assert (summary.mileage.id, summary.mileage.name) == ("2", "Unlimited kilometers")
    assert (summary.protection.id, summary.protection.name) == ("1005200", "Smart Protection")
    assert {(e.id, e.quantity) for e in summary.extras} == {("NG", 1), ("BS", 1)}
    assert summary.driver.last_name == "Mustermann" and summary.driver.date_of_birth == "1999-05-17"
    assert summary.payment_plan == "pay on pickup"
    assert summary.payment_required_at_booking is False
    assert summary.expires_at.startswith("2026-11-28T")


def test_summary_price_breakdown_adds_up_to_the_total():
    summary = bm.normalize_summary(real("get_booking_summary"))
    sections = {s.type: s for s in summary.price_breakdown}
    assert list(sections) == ["RENTAL_CHARGES", "FEES_AND_TAXES", "DISCOUNT", "TOTAL"]
    assert any("Protection discount" in line.description and line.amount < 0 for line in sections["DISCOUNT"].lines)
    parts = sum(line.amount for kind in ("RENTAL_CHARGES", "FEES_AND_TAXES", "DISCOUNT")
                for line in sections[kind].lines)
    assert parts == pytest.approx(summary.total_price, abs=0.01)
    assert sections["TOTAL"].lines[0].amount == summary.total_price


def test_summary_terms():
    terms = {t.consent_id: t for t in bm.normalize_summary(real("get_booking_summary")).terms}
    assert set(terms) == {"TEXT_MESSAGE_V2", "NO_SMS", "DISCLOSURE_CONSENT"}
    assert terms["TEXT_MESSAGE_V2"].type == "text_message_v2" and terms["NO_SMS"].type == "no_text_message"
    assert terms["DISCLOSURE_CONSENT"].confirmation == "none"
    assert not any(t.required for t in terms.values())


def test_missing_mandatory_field_raises_instead_of_guessing():
    raw = real("get_booking_summary")
    del raw["total_price"]
    with pytest.raises(KeyError):
        bm.normalize_summary(raw)
