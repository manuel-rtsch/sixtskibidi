"""Kleiner Client für ein OpenAI-kompatibles Chat-Gateway (POST {base}/chat/completions).

Bewusst schlicht: Der Request enthält nur `model` und `messages` (und optional `response_format`), weil
Modelle unterschiedliche Parameter vertragen (manche lehnen `temperature` oder `max_tokens` ab).

Schutz für das geteilte Team-Kontingent (60 Anfragen/Minute, 25 $): eigenes Limit weit darunter und ein
Zwischenspeicher gegen doppelte Anfragen. Der Key steht nie in einer Fehlermeldung oder im Log.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from ..cache import TTLCache
from ..config import DEFAULT_LLM_BASE_URL

log = logging.getLogger("sixtskibidi.llm")


class LLMError(Exception):
    """Das Modell ist nicht erreichbar oder hat etwas Unbrauchbares geliefert."""


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str) -> dict[str, Any]: ...


class RateLimiter:
    """Höchstens `max_calls` Aufrufe in `per_seconds`. Wartet nie, sagt nur Ja oder Nein."""

    def __init__(self, max_calls: int = 30, per_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self._max, self._window, self._clock = max_calls, per_seconds, clock
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            now = self._clock()
            while self._calls and now - self._calls[0] >= self._window:
                self._calls.popleft()
            if len(self._calls) >= self._max:
                return False
            self._calls.append(now)
            return True


def extract_json(text: str) -> dict[str, Any]:
    """Das JSON-Objekt aus einer Modellantwort, auch wenn es in ```json ... ``` oder in Text steckt."""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise LLMError("LLM answer contained no JSON object")
    try:
        value = json.loads(text[start:end + 1])
    except ValueError as exc:
        raise LLMError("LLM answer was not valid JSON") from exc
    if not isinstance(value, dict):
        raise LLMError("LLM answer was not a JSON object")
    return value


class OpenAICompatClient:
    def __init__(self, api_key: str, model: str, base_url: str = DEFAULT_LLM_BASE_URL, *, timeout: float = 30.0,
                 json_mode: bool = False, transport: httpx.BaseTransport | None = None,
                 limiter: RateLimiter | None = None, cache: TTLCache | None = None):
        self._key = api_key
        self._model = model
        self._base = base_url.rstrip("/")
        self._json_mode = json_mode
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._limiter = limiter or RateLimiter()
        self._cache = cache

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***")

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        cache_key = (system, user)
        if self._cache is not None and (cached := self._cache.get(cache_key)) is not None:
            log.info("LLM %s answered from cache", self._model)
            return cached
        if not self._limiter.allow():
            raise LLMError("LLM rate limit reached (the team shares one budget), try again in a moment")

        payload: dict[str, Any] = {"model": self._model,
                                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self._json_mode:
            payload["response_format"] = {"type": "json_object"}
        started = time.monotonic()
        try:
            response = self._http.post(f"{self._base}/chat/completions", json=payload,
                                       headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM request failed ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            raise LLMError(f"LLM answered HTTP {response.status_code}: {self._scrub(response.text)[:200]}")
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM answer had an unexpected shape") from exc

        log.info("LLM %s ok in %d ms tokens=%s", self._model, (time.monotonic() - started) * 1000,
                 (data.get("usage") or {}).get("total_tokens"))
        result = extract_json(content or "")
        if self._cache is not None:
            self._cache.set(cache_key, result)
        return result
