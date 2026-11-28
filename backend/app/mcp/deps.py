"""Ein gemeinsamer MCP-Client für die ganze App (httpx.Client ist thread-sicher)."""
from __future__ import annotations

from functools import lru_cache

from .client import McpClient


@lru_cache(maxsize=1)
def get_client() -> McpClient:
    return McpClient()
