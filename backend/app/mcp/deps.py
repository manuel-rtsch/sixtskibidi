"""Gemeinsame Objekte für die ganze App: ein MCP-Client und die Caches.

Die Services werden pro Anfrage neu gebaut, die Caches müssen aber überleben,
deshalb stehen sie hier als Singletons.
"""
from __future__ import annotations

from functools import lru_cache

from ..cache import TTLCache
from .client import McpClient

SUGGESTION_TTL = 60 * 60  # Standortvorschläge ändern sich praktisch nie
SELECTION_TTL = 10 * 60   # unbekannt, wie lange eine location_selection_id gilt: vorsichtig kurz


POOL_TTL = 5 * 60  # Angebote verfallen beim Server schnell; wie schnell, ist nicht dokumentiert


@lru_cache(maxsize=1)
def get_client() -> McpClient:
    return McpClient()


@lru_cache(maxsize=1)
def pool_cache() -> TTLCache:
    return TTLCache(POOL_TTL)


@lru_cache(maxsize=1)
def suggestion_cache() -> TTLCache:
    return TTLCache(SUGGESTION_TTL)


@lru_cache(maxsize=1)
def selection_cache() -> TTLCache:
    return TTLCache(SELECTION_TTL)
