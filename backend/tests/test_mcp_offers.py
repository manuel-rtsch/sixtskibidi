import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.offers import get_offer_service
from app.cache import TTLCache
from app.main import app
from app.mcp.client import McpError, McpToolError
from app.services.locations import McpLocationService
from app.services.offers import (InvalidLocation, LocationNotSelectable, McpOfferService,
                                 SearchParams)

# Wörtlich die Fehlermeldung, die der echte Server bei einer erfundenen ID geliefert hat.
REAL_INVALID_LOCATION_TEXT = ("search service error: rpc error: code = InvalidArgument "
                              "desc = ERROR_INVALID_LOCATION")

FIXTURES = Path(__file__).parent / "fixtures"
OFFERS_RESPONSE = json.loads((FIXTURES / "get_offers_muc.json").read_text(encoding="utf-8"))


class FakeMcp:
    """Ersatz für McpClient. `handlers` ordnet Tool-Namen eine Antwort zu."""

    def __init__(self, handlers):
        self.handlers, self.calls = handlers, []

    def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        handler = self.handlers[name]
        if isinstance(handler, Exception):
            raise handler
        return handler(arguments) if callable(handler) else handler

    def names(self):
        return [name for name, _ in self.calls]


def select_ok(arguments):
    return {"location_selection_id": f"SEL-{arguments['location_id']}-{arguments['location_purpose']}"}


def make_service(**handlers):
    fake = FakeMcp({"SelectLocation": select_ok, "GetOffers": OFFERS_RESPONSE, **handlers})
    return McpOfferService(fake, selection_cache=TTLCache(600)), fake


def search(**overrides):
    base = dict(pickup_location_id="BRANCH:11", return_location_id=None,
                pickup_date=date(2026, 12, 2), return_date=date(2026, 12, 5))
    return SearchParams(**{**base, **overrides})


def test_same_location_selects_once_and_reuses_the_selection_id():
    service, fake = make_service()
    cars = service.get_offers(search())
    assert len(cars) == 8
    assert fake.names() == ["SelectLocation", "GetOffers"]
    args = fake.calls[1][1]
    assert args["pickup_location_selection_id"] == args["return_location_selection_id"] == "SEL-BRANCH:11-1"


def test_different_return_location_uses_return_purpose():
    service, fake = make_service()
    service.get_offers(search(return_location_id="BRANCH:22"))
    assert [c[1]["location_purpose"] for c in fake.calls if c[0] == "SelectLocation"] == [1, 2]
    args = fake.calls[-1][1]
    assert args["pickup_location_selection_id"] == "SEL-BRANCH:11-1"
    assert args["return_location_selection_id"] == "SEL-BRANCH:22-2"


def test_get_offers_receives_separate_dates_times_and_age():
    service, fake = make_service()
    service.get_offers(search(pickup_time="09:30", return_time="18:00", driver_age=22))
    args = fake.calls[-1][1]
    assert args["pickup_date"] == "2026-12-02"
    assert args["return_date"] == "2026-12-05"
    assert (args["pickup_time"], args["return_time"], args["driver_age"]) == ("09:30", "18:00", 22)
    assert args["vehicle_type"] == 1


def test_selection_ids_are_cached_but_offers_are_not():
    service, fake = make_service()
    service.get_offers(search())
    service.get_offers(search())
    assert fake.names() == ["SelectLocation", "GetOffers", "GetOffers"]


def test_branch_list_instead_of_selection_raises():
    # Bei Städten liefert der Server nur nahe Filialen, aber keine location_selection_id.
    service, _ = make_service(SelectLocation={"nearby_branches": [{"location_id": "BRANCH:1"}]})
    with pytest.raises(LocationNotSelectable):
        service.get_offers(search(pickup_location_id="CITY:Munich"))


def test_unknown_location_id_raises_invalid_location():
    service, _ = make_service(
        SelectLocation=McpToolError("SelectLocation", REAL_INVALID_LOCATION_TEXT))
    with pytest.raises(InvalidLocation):
        service.get_offers(search(pickup_location_id="CITY:Munich"))


def test_other_tool_errors_are_not_mistaken_for_invalid_location():
    service, _ = make_service(SelectLocation=McpToolError("SelectLocation", "quota exceeded"))
    with pytest.raises(McpToolError):
        service.get_offers(search())


def test_not_selectable_is_a_kind_of_invalid_location():
    assert issubclass(LocationNotSelectable, InvalidLocation)


def test_offer_with_missing_field_becomes_mcp_error():
    service, _ = make_service(GetOffers={"offers": [{"offer_id": "X"}]})
    with pytest.raises(McpError):
        service.get_offers(search())


def test_no_offers_returns_empty_list():
    service, _ = make_service(GetOffers={"offers": []})
    assert service.get_offers(search()) == []


def test_location_suggestions_are_cached_per_query_and_purpose():
    suggestion = {"location": {"location_id": "BRANCH:11", "title": "München Flughafen"}}
    fake = FakeMcp({"SuggestLocations": {"suggestions": [suggestion]}})
    service = McpLocationService(fake, cache=TTLCache(3600))
    service.suggest("Munich")
    service.suggest("  MUNICH ")   # gleiche Suche, nur anders geschrieben
    service.suggest("Munich", purpose=2)  # anderer Zweck: eigener Eintrag
    assert fake.names() == ["SuggestLocations", "SuggestLocations"]


def override_offer_service(service):
    app.dependency_overrides[get_offer_service] = lambda: service


def test_api_non_branch_location_is_422():
    service, _ = make_service(SelectLocation={})
    override_offer_service(service)
    try:
        response = TestClient(app).get("/api/offers", params={
            "pickup_location_id": "CITY:Munich", "pickup_date": "2026-12-02", "return_date": "2026-12-05"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
    assert "branch" in response.json()["detail"]


def test_api_unknown_location_id_is_422_not_502():
    service, _ = make_service(
        SelectLocation=McpToolError("SelectLocation", REAL_INVALID_LOCATION_TEXT))
    override_offer_service(service)
    try:
        response = TestClient(app).get("/api/offers", params={
            "pickup_location_id": "CITY:Munich", "pickup_date": "2026-12-02", "return_date": "2026-12-05"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 422
    assert "CITY:Munich" in response.json()["detail"]


def test_api_server_error_is_502():
    service, _ = make_service(GetOffers=McpError("expired"))
    override_offer_service(service)
    try:
        response = TestClient(app).get("/api/offers", params={
            "pickup_location_id": "BRANCH:11", "pickup_date": "2026-12-02", "return_date": "2026-12-05"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 502
