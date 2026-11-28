"""Minimaler Cache im Speicher, dessen Einträge nach `ttl_seconds` verfallen.

Reicht für einen einzelnen uvicorn-Prozess. Wird der Cache später von mehreren
Prozessen gebraucht, ist das die Stelle, an der man Redis einsetzt.
"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Generic, Hashable, TypeVar

K = TypeVar("K", bound=Hashable)
V = TypeVar("V")


class TTLCache(Generic[K, V]):
    def __init__(self, ttl_seconds: float, clock: Callable[[], float] = time.monotonic):
        self._ttl = ttl_seconds
        self._clock = clock  # in Tests austauschbar, damit niemand wirklich warten muss
        self._data: dict[K, tuple[float, V]] = {}
        self._lock = threading.Lock()

    def get(self, key: K) -> V | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if self._clock() >= expires_at:
                del self._data[key]
                return None
            return value

    def set(self, key: K, value: V) -> None:
        with self._lock:
            self._data[key] = (self._clock() + self._ttl, value)
