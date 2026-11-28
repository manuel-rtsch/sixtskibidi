from __future__ import annotations

import logging
from functools import lru_cache
from urllib.parse import urlparse

from ..cache import TTLCache
from ..config import (llm_api_key, llm_base_url, llm_fallback_base_url, llm_fallback_model, llm_json_mode, llm_model,
                      llm_provider, llm_temperature, llm_timeout)
from .client import FallbackLLM, LLMClient, OpenAICompatClient

log = logging.getLogger("sixtskibidi.llm")

CACHE_SECONDS = 10 * 60
LOCAL_KEY = "local"  # Platzhalter: lokale Server (zum Beispiel Ollama) prüfen den Key nicht


def is_local(base_url: str) -> bool:
    return urlparse(base_url).hostname in ("localhost", "127.0.0.1", "::1")


def _client(base: str, model: str | None) -> OpenAICompatClient | None:
    # Ein lokales Modell braucht keinen Key. Ein Key aus der Umgebung wird dann bewusst NICHT mitgeschickt.
    key = LOCAL_KEY if is_local(base) else llm_api_key()
    if not key or not model:
        return None
    return OpenAICompatClient(key, model, base, timeout=llm_timeout(), json_mode=llm_json_mode(),
                              temperature=llm_temperature(), cache=TTLCache(CACHE_SECONDS))


@lru_cache(maxsize=1)
def get_llm() -> LLMClient | None:
    """Das konfigurierte Modell (oder die Kette aus zwei Modellen), oder None: dann gilt die Regel-Auswertung."""
    if llm_provider() != "gateway":
        return None
    primary = _client(llm_base_url(), llm_model())
    fallback = _client(llm_fallback_base_url(), llm_fallback_model()) if llm_fallback_model() else None
    if primary is None and llm_model():
        log.warning("LLM_MODEL is set, but there is no key for %s: skipping that model", llm_base_url())
    chain = [c for c in (primary, fallback) if c is not None]
    if not chain:
        log.warning("LLM_PROVIDER=gateway, but the key or LLM_MODEL is missing: using the rule-based fallback")
        return None
    log.info("LLM enabled: %s", " -> ".join(f"{c.model}{' (local)' if is_local(c._base) else ''}" for c in chain))
    return chain[0] if len(chain) == 1 else FallbackLLM(chain)
