"""Kleiner Client für ein OpenAI-kompatibles Chat-Gateway (POST {base}/chat/completions).

Bewusst schlicht: Der Request enthält nur `model` und `messages` (und optional `response_format`), weil
Modelle unterschiedliche Parameter vertragen (manche lehnen `temperature` oder `max_tokens` ab).

Schutz für das geteilte Team-Kontingent (60 Anfragen/Minute, 25 $): eigenes Limit weit darunter und ein
Zwischenspeicher gegen doppelte Anfragen. Der Key steht nie in einer Fehlermeldung oder im Log.
"""
from __future__ import annotations

import base64
import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from ..cache import TTLCache
from ..config import DEFAULT_LLM_BASE_URL

log = logging.getLogger("sixtskibidi.llm")


class LLMError(Exception):
    """Das Modell hat etwas Unbrauchbares geliefert oder ist nicht erreichbar."""


class LLMUnavailable(LLMError):
    """Das Modell ist nicht erreichbar oder lehnt ab (Netz, HTTP-Fehler, Budget, Limit).

    Anders als ein Formatfehler ("kein JSON") ist das ein Grund, das Modell kurz zu überspringen.
    """


class LLMClient(Protocol):
    def complete_json(self, system: str, user: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ImageInput:
    """Ein Bild für ein Modell mit Bildverständnis (zum Beispiel ein Flugticket)."""

    mime: str  # "image/png", "image/jpeg" oder "image/webp"
    data: bytes

    def as_data_url(self) -> str:
        return f"data:{self.mime};base64,{base64.b64encode(self.data).decode()}"


def _is_local(base_url: str) -> bool:
    return urlparse(base_url).hostname in ("localhost", "127.0.0.1", "::1")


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
                 json_mode: bool = False, temperature: float | None = None,
                 transport: httpx.BaseTransport | None = None,
                 limiter: RateLimiter | None = None, cache: TTLCache | None = None):
        self._key = api_key
        self._model = model
        self._base = base_url.rstrip("/")
        self._json_mode = json_mode
        self._temperature = temperature
        self._http = httpx.Client(timeout=timeout, transport=transport)
        self._limiter = limiter or RateLimiter()
        self._cache = cache

    @property
    def model(self) -> str:
        return self._model

    def _scrub(self, text: str) -> str:
        return text.replace(self._key, "***")

    @property
    def supports_images(self) -> bool:
        """Kann dieses Modell Bilder lesen? Das kleine lokale Modell nicht, die Gateway-Modelle (z. B. gpt-4.1-mini) schon."""
        return not _is_local(self._base)

    def _send(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        """Eine Anfrage an das Gateway. Prüft das Limit, schickt sie ab und liest das JSON der Antwort."""
        if not self._limiter.allow():
            raise LLMUnavailable("LLM rate limit reached (the team shares one budget), try again in a moment")
        payload: dict[str, Any] = {"model": self._model, "messages": messages}
        if self._json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        started = time.monotonic()
        try:
            response = self._http.post(f"{self._base}/chat/completions", json=payload,
                                       headers={"Authorization": f"Bearer {self._key}"})
        except httpx.HTTPError as exc:
            raise LLMUnavailable(f"LLM request failed ({type(exc).__name__})") from exc
        if response.status_code >= 400:
            raise LLMUnavailable(f"LLM answered HTTP {response.status_code}: {self._scrub(response.text)[:200]}")
        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("LLM answer had an unexpected shape") from exc
        log.info("LLM %s ok in %d ms tokens=%s", self._model, (time.monotonic() - started) * 1000,
                 (data.get("usage") or {}).get("total_tokens"))
        return extract_json(content or "")

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        cache_key = (system, user)
        if self._cache is not None and (cached := self._cache.get(cache_key)) is not None:
            log.info("LLM %s answered from cache", self._model)
            return cached
        result = self._send([{"role": "system", "content": system}, {"role": "user", "content": user}])
        if self._cache is not None:
            self._cache.set(cache_key, result)
        return result

    def complete_json_with_images(self, system: str, user: str, images: list[ImageInput]) -> dict[str, Any]:
        """Wie complete_json, aber mit Bildern. Bewusst ohne Zwischenspeicher: ein Ticket enthält persönliche Daten."""
        if not self.supports_images:
            raise LLMUnavailable("this model cannot read images")
        content: list[dict[str, Any]] = [{"type": "text", "text": user}]
        content += [{"type": "image_url", "image_url": {"url": image.as_data_url()}} for image in images]
        return self._send([{"role": "system", "content": system}, {"role": "user", "content": content}])


class FallbackLLM:
    """Probiert mehrere Modelle der Reihe nach (zum Beispiel Gateway, dann lokales Modell).

    Fällt ein Modell aus (`LLMUnavailable`), wird es `cooldown` Sekunden lang übersprungen, damit nicht jede
    Anfrage erst auf den Fehler wartet. Liefert ein Modell nur etwas Unbrauchbares (`LLMError`), wird das nächste
    probiert, das Modell bleibt aber im Rennen. Sind alle fehlgeschlagen, wird der letzte Fehler geworfen.
    """

    def __init__(self, clients: list[Any], cooldown: float = 60.0, clock: Callable[[], float] = time.monotonic):
        self._clients = list(clients)
        self._down_until: dict[int, float] = {}
        self._cooldown = cooldown
        self._clock = clock
        self._seen = threading.local()  # welches Modell auf diesem Thread zuletzt geantwortet hat

    @property
    def model_used(self) -> str | None:
        return getattr(self._seen, "model", None)

    def _run(self, call: Callable[[Any], dict[str, Any]], usable: Callable[[Any], bool] = lambda client: True) -> dict[str, Any]:
        now = self._clock()
        candidates = [i for i in range(len(self._clients)) if usable(self._clients[i])]
        order = [i for i in candidates if self._down_until.get(i, 0.0) <= now]
        order = order or candidates  # alle gerade "aus": trotzdem versuchen
        last_error: LLMError | None = None
        for i in order:
            client = self._clients[i]
            try:
                result = call(client)
            except LLMUnavailable as exc:
                self._down_until[i] = self._clock() + self._cooldown
                log.warning("LLM %s unavailable (%s), skipping it for %d s", getattr(client, "model", "?"), exc, self._cooldown)
                last_error = exc
            except LLMError as exc:
                log.warning("LLM %s gave an unusable answer (%s), trying the next one", getattr(client, "model", "?"), exc)
                last_error = exc
            else:
                self._seen.model = getattr(client, "model", None)
                return result
        raise last_error or LLMUnavailable("no suitable LLM configured")

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        return self._run(lambda client: client.complete_json(system, user))

    @property
    def supports_images(self) -> bool:
        return any(getattr(client, "supports_images", False) for client in self._clients)

    def complete_json_with_images(self, system: str, user: str, images: list[ImageInput]) -> dict[str, Any]:
        """Nur Modelle mit Bildverständnis kommen infrage (das lokale 3B-Modell wird übersprungen)."""
        return self._run(lambda client: client.complete_json_with_images(system, user, images),
                         usable=lambda client: getattr(client, "supports_images", False))
