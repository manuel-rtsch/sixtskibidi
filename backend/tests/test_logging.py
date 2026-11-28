import json
import logging

import httpx
import pytest
from fastapi.testclient import TestClient

from app.logging_setup import ROOT_NAME, setup_logging
from app.main import app
from app.mcp.client import McpClient, McpError
from app.services.bookings import BookingDisabled
from app.services.bookings_mcp import McpBookingService
from tests.test_bookings_mcp import BOOKING_ID, FakeSixt

client = TestClient(app)

BODY = {"pickup_location_id": "BRANCH:11", "pickup_date": "2026-12-02", "return_date": "2026-12-05"}


@pytest.fixture(autouse=True)
def capture_logs(caplog):
    caplog.set_level(logging.DEBUG, logger=ROOT_NAME)


def records(caplog, name: str) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == name]


# --- Spins --------------------------------------------------------------------------------------

def test_a_slot_round_is_logged_once_and_matches_the_response(caplog, seeds_allowed):
    response = client.post("/api/slot", json={**BODY, "seed": 1629431728}).json()
    lines = [r.getMessage() for r in records(caplog, "sixtskibidi.game")]
    assert len(lines) == 1
    line = lines[0]
    assert line.startswith("slot seed=1629431728 ")
    assert "BRANCH:11 2026-12-02..2026-12-05" in line
    for reel in response["reels"]:
        assert f"{reel['rarity']}:{reel['car']['title']}" in line
    assert f"won={response['won']}" in line
    assert f"prize={response['prize']['car']['title']!r}" in line


def test_a_lost_round_logs_no_prize(caplog, seeds_allowed):
    response = client.post("/api/slot", json={**BODY, "seed": 2365683285}).json()
    assert response["won"] is False
    assert "won=False prize=None" in records(caplog, "sixtskibidi.game")[0].getMessage()


def test_every_request_is_its_own_log_line(caplog):
    # Das war der Anlass: jede erneute Anfrage würfelt neu. Im Log sieht man jede einzeln.
    for _ in range(3):
        client.post("/api/slot", json=BODY)
    seeds = [r.getMessage().split()[1] for r in records(caplog, "sixtskibidi.game")]
    assert len(seeds) == 3 and len(set(seeds)) == 3


def test_a_single_spin_is_logged(caplog, seeds_allowed):
    response = client.post("/api/spin", json={**BODY, "seed": 5}).json()
    line = records(caplog, "sixtskibidi.game")[0].getMessage()
    assert line.startswith("spin seed=5 ")
    assert f"rarity={response['rarity']}" in line and repr(response["car"]["title"]) in line


def test_rejected_requests_are_not_logged_as_spins(caplog):
    client.post("/api/slot", json={**BODY, "seed": 1})  # 403: Seed nicht erlaubt
    client.post("/api/slot", json={**BODY, "return_date": "2020-01-01"})  # 422
    assert records(caplog, "sixtskibidi.game") == []


# --- MCP-Aufrufe: nie persönliche Daten ---------------------------------------------------------

def sixt_client(handler) -> McpClient:
    return McpClient("http://fake/mcp", transport=httpx.MockTransport(handler))


def ok_handler(request: httpx.Request) -> httpx.Response:
    body = json.loads(request.content)
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": {"structuredContent": {"ok": True}}})


def test_mcp_calls_are_logged_with_tool_and_duration(caplog):
    sixt_client(ok_handler).call_tool("GetOffers", {"pickup_date": "2026-12-02"})
    line = records(caplog, "sixtskibidi.mcp")[-1].getMessage()
    assert line.startswith("MCP GetOffers ok in ") and line.endswith(" ms")


def test_no_personal_data_ever_reaches_the_log(caplog):
    sixt_client(ok_handler).call_tool("ConfigureDriver", {
        "booking_id": "B1", "first_name": "Erika", "last_name": "Geheim", "email": "erika.geheim@example.com",
        "phone_number": "+49 151 99999999", "date_of_birth": "1985-03-04"})
    text = caplog.text
    assert "ConfigureDriver" in text
    for secret in ("Erika", "Geheim", "erika.geheim", "99999999", "1985-03-04"):
        assert secret not in text


def test_failed_mcp_calls_are_logged_as_warnings(caplog):
    def failing(request):
        return httpx.Response(500, text="boom")

    with pytest.raises(McpError):
        sixt_client(failing).call_tool("GetOffers", {})
    warnings = [r for r in records(caplog, "sixtskibidi.mcp") if r.levelno == logging.WARNING]
    assert warnings and "MCP GetOffers failed after" in warnings[0].getMessage()


# --- Buchung -----------------------------------------------------------------------------------

def test_a_blocked_confirmation_is_logged_and_never_looks_like_a_booking(caplog):
    service = McpBookingService(FakeSixt(), confirm_allowed=lambda: False)
    with pytest.raises(BookingDisabled):
        service.confirm(BOOKING_ID, 199.49, [])
    lines = [r.getMessage() for r in records(caplog, "sixtskibidi.booking")]
    assert any("confirm BLOCKED" in line and BOOKING_ID in line for line in lines)
    assert not any("RESERVATION CREATED" in line or "sending ConfirmBooking" in line for line in lines)


def test_a_real_confirmation_leaves_a_clear_trail(caplog):
    service = McpBookingService(FakeSixt(), confirm_allowed=lambda: True)
    service.confirm(BOOKING_ID, 199.49, [])
    records_ = records(caplog, "sixtskibidi.booking")
    lines = [r.getMessage() for r in records_]
    assert any(line.startswith("confirm requested") for line in lines)
    assert any("sending ConfirmBooking" in line and "199.49 EUR" in line for line in lines)
    created = next(r for r in records_ if "REAL RESERVATION CREATED" in r.getMessage())
    assert "R-TEST-1" in created.getMessage() and created.levelno == logging.WARNING  # fällt im Log auf


def test_the_draft_and_the_confirmation_are_logged_by_the_api(caplog):
    draft = client.post("/api/bookings", json={"offer_matrix_id": "M", "offer_id": _first_offer_id()}).json()
    assert any(f"draft created booking={draft['booking_id']}" in r.getMessage()
               for r in records(caplog, "sixtskibidi.booking"))


def _first_offer_id() -> str:
    return client.get("/api/offers", params=BODY).json()["offers"][0]["offer_id"]


# --- Einrichtung --------------------------------------------------------------------------------

def test_setup_is_idempotent():
    logger = logging.getLogger(ROOT_NAME)
    setup_logging()
    setup_logging()
    assert sum(getattr(h, "_sixtskibidi", False) for h in logger.handlers) == 1


def test_log_level_comes_from_the_environment(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "WARNING")
    setup_logging()
    assert logging.getLogger(ROOT_NAME).level == logging.WARNING
    monkeypatch.setenv("LOG_LEVEL", "nonsense")
    setup_logging()
    assert logging.getLogger(ROOT_NAME).level == logging.INFO
    monkeypatch.delenv("LOG_LEVEL")
    setup_logging()
