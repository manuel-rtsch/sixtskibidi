"""Schlanker MCP-Client (streamable HTTP, JSON-RPC 2.0).

Tools werden über die Methode `tools/call` aufgerufen: der Tool-Name steht in
`params.name`, die Tool-Parameter in `params.arguments`. Die Nutzdaten liefert
der Server in `result.structuredContent`.
"""
from __future__ import annotations

import itertools
import json
import logging
import threading
import time
from typing import Any

import httpx

from ..config import mcp_url

PROTOCOL_VERSION = "2025-06-18"
log = logging.getLogger("sixtskibidi.mcp")


class McpError(Exception):
    """Fehler beim MCP-Aufruf (Netzwerk, JSON-RPC-Fehler oder Tool-Fehler)."""


class McpToolError(McpError):
    """Das Tool selbst hat einen Fehler gemeldet (`isError`); `text` ist seine Meldung."""

    def __init__(self, tool: str, text: str):
        super().__init__(f"Tool {tool} returned an error: {text}")
        self.tool = tool
        self.text = text


class McpClient:
    def __init__(self, url: str | None = None, *, timeout: float = 60.0,
                 transport: httpx.BaseTransport | None = None):
        self.url = url or mcp_url()
        # `transport` erlaubt Tests ohne Netz (httpx.MockTransport).
        self._http = httpx.Client(timeout=timeout, transport=transport, headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        })
        self._ids = itertools.count(1)
        self._lock = threading.Lock()
        self._initialized = False

    def close(self) -> None:
        self._http.close()

    def _rpc(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        payload = {"jsonrpc": "2.0", "id": next(self._ids), "method": method, "params": params}
        try:
            response = self._http.post(self.url, json=payload)
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise McpError(f"MCP {method} request failed: {exc}") from exc
        if body.get("error"):
            raise McpError(f"MCP {method} failed: {body['error']}")
        return body.get("result", {})

    def _ensure_initialized(self) -> None:
        with self._lock:
            if self._initialized:
                return
            self._rpc("initialize", {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "sixtskibidi-backend", "version": "0.1"},
            })
            self._initialized = True

    def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        """Ruft ein MCP-Tool auf und gibt dessen Ergebnis als dict zurück.

        Protokolliert nur Tool-Name und Dauer, nie die Argumente: bei ConfigureDriver stehen dort
        E-Mail, Telefonnummer und Geburtsdatum.
        """
        started = time.monotonic()
        try:
            result = self._call_tool(name, arguments)
        except McpError as exc:
            log.warning("MCP %s failed after %d ms: %s", name, (time.monotonic() - started) * 1000, exc)
            raise
        log.info("MCP %s ok in %d ms", name, (time.monotonic() - started) * 1000)
        return result

    def _call_tool(self, name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
        self._ensure_initialized()
        # None-Werte weglassen: optionale Parameter sollen gar nicht gesendet werden.
        args = {k: v for k, v in (arguments or {}).items() if v is not None}
        result = self._rpc("tools/call", {"name": name, "arguments": args})

        if result.get("isError"):
            raise McpToolError(name, _text_of(result) or str(result))
        structured = result.get("structuredContent")
        if structured is not None:
            return structured
        # Fallback: manche Server liefern das JSON nur als Text.
        text = _text_of(result)
        if text:
            try:
                return json.loads(text)
            except ValueError as exc:
                raise McpError(f"Tool {name} returned non-JSON text") from exc
        raise McpError(f"Tool {name} returned no usable content")


def _text_of(result: dict[str, Any]) -> str:
    for item in result.get("content") or []:
        if item.get("type") == "text":
            return item.get("text", "")
    return ""
