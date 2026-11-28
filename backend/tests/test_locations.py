from fastapi.testclient import TestClient

from app.api.locations import get_location_service
from app.main import app
from app.mcp.client import McpError
from app.services.locations import McpLocationService, normalize_location

client = TestClient(app)

REAL_SUGGESTION = {"location": {
    "is_sixt_branch": True, "location_id": "BRANCH:11",
    "opening_hours": {"summaries": []}, "title": "München Flughafen", "type": "airport"}}


class FakeMcp:
    """Ersatz für McpClient: merkt sich Aufrufe, liefert eine feste Antwort."""

    def __init__(self, response=None, error=None):
        self.response, self.error, self.calls = response, error, []

    def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        if self.error:
            raise self.error
        return self.response


def test_normalize_location():
    loc = normalize_location(REAL_SUGGESTION)
    assert (loc.location_id, loc.title, loc.type, loc.is_branch) == (
        "BRANCH:11", "München Flughafen", "airport", True)


def test_mcp_service_calls_suggest_locations_with_expected_arguments():
    fake = FakeMcp({"suggestions": [REAL_SUGGESTION]})
    result = McpLocationService(fake).suggest("Munich", purpose=2)
    assert [loc.location_id for loc in result] == ["BRANCH:11"]
    assert fake.calls == [("SuggestLocations", {
        "query": "Munich", "location_purpose": 2, "vehicle_type": 1, "language": "de"})]


def test_mcp_service_without_suggestions_returns_empty_list():
    assert McpLocationService(FakeMcp({"next_step": "x"})).suggest("zzz") == []


def test_api_mock_filters_by_query():
    response = client.get("/api/locations", params={"query": "frank"})
    assert response.status_code == 200
    titles = [loc["title"] for loc in response.json()["locations"]]
    assert len(titles) == 8
    assert all("frank" in title.casefold() for title in titles)


def test_api_mock_understands_english_city_name():
    # "Munich" steht nur in einem Titel; die deutschen Titel heißen "München".
    titles = [loc["title"] for loc in client.get(
        "/api/locations", params={"query": "Munich"}).json()["locations"]]
    assert len(titles) == 10
    assert "München Flughafen" in titles and "Munich Ostbahnhof" in titles


def test_api_mock_without_match_returns_all():
    response = client.get("/api/locations", params={"query": "Nirgendwo"})
    assert len(response.json()["locations"]) == 25


def test_api_rejects_short_query_and_bad_purpose():
    assert client.get("/api/locations", params={"query": "a"}).status_code == 422
    assert client.get("/api/locations", params={"query": "Munich", "purpose": 3}).status_code == 422


def test_mcp_error_becomes_502():
    app.dependency_overrides[get_location_service] = lambda: McpLocationService(
        FakeMcp(error=McpError("server down")))
    try:
        response = client.get("/api/locations", params={"query": "Munich"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 502
    assert "server down" in response.json()["detail"]
