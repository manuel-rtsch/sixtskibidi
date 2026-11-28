import json

import httpx
import pytest

from app.mcp.client import McpClient, McpError, McpToolError


def make_client(handler) -> tuple[McpClient, list[dict]]:
    """Client mit Fake-Server; `calls` sammelt alle gesendeten JSON-RPC-Nachrichten."""
    calls: list[dict] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append({"body": body, "headers": request.headers})
        return handler(body)

    return McpClient("http://fake/mcp", transport=httpx.MockTransport(wrapped)), calls


def rpc_result(body: dict, result: dict) -> httpx.Response:
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "result": result})


def test_call_uses_tools_call_and_returns_structured_content():
    def handler(body):
        if body["method"] == "initialize":
            return rpc_result(body, {"capabilities": {}})
        return rpc_result(body, {"content": [{"type": "text", "text": "ignored"}],
                                 "structuredContent": {"suggestions": [1]}})

    client, calls = make_client(handler)
    assert client.call_tool("SuggestLocations", {"query": "Munich"}) == {"suggestions": [1]}

    call = calls[-1]["body"]
    assert call["method"] == "tools/call"
    assert call["params"] == {"name": "SuggestLocations", "arguments": {"query": "Munich"}}


def test_initialize_runs_once():
    def handler(body):
        return rpc_result(body, {"structuredContent": {}})

    client, calls = make_client(handler)
    client.call_tool("A")
    client.call_tool("B")
    methods = [c["body"]["method"] for c in calls]
    assert methods == ["initialize", "tools/call", "tools/call"]


def test_accept_header_is_sent():
    client, calls = make_client(lambda body: rpc_result(body, {"structuredContent": {}}))
    client.call_tool("A")
    assert "text/event-stream" in calls[-1]["headers"]["accept"]


def test_none_arguments_are_dropped():
    client, calls = make_client(lambda body: rpc_result(body, {"structuredContent": {}}))
    client.call_tool("GetOffers", {"pickup_date": "2026-12-02", "pickup_time": None})
    assert calls[-1]["body"]["params"]["arguments"] == {"pickup_date": "2026-12-02"}


def test_text_fallback_when_no_structured_content():
    client, _ = make_client(lambda body: rpc_result(
        body, {"content": [{"type": "text", "text": '{"ok": true}'}]}))
    assert client.call_tool("A") == {"ok": True}


def test_non_json_text_raises():
    client, _ = make_client(lambda body: rpc_result(
        body, {"content": [{"type": "text", "text": "not json"}]}))
    with pytest.raises(McpError):
        client.call_tool("A")


def test_jsonrpc_error_raises():
    # Genau der Fehler, den der alte Pipeline-Client bekam.
    def handler(body):
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": body["id"], "error": {
            "code": 0, "message": 'JSON RPC not handled: "SuggestLocations" unsupported'}})

    client, _ = make_client(handler)
    with pytest.raises(McpError, match="unsupported"):
        client.call_tool("SuggestLocations")


def test_tool_error_raises():
    def handler(body):
        if body["method"] == "initialize":
            return rpc_result(body, {})
        return rpc_result(body, {"isError": True,
                                 "content": [{"type": "text", "text": "offer expired"}]})

    client, _ = make_client(handler)
    with pytest.raises(McpToolError, match="offer expired") as info:
        client.call_tool("CreateBooking")
    assert info.value.tool == "CreateBooking"
    assert info.value.text == "offer expired"


def test_http_error_raises_mcp_error():
    client, _ = make_client(lambda body: httpx.Response(500, text="boom"))
    with pytest.raises(McpError):
        client.call_tool("A")


def test_empty_result_raises():
    client, _ = make_client(lambda body: rpc_result(body, {}))
    with pytest.raises(McpError):
        client.call_tool("A")
