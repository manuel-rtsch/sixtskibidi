from __future__ import annotations

import logging
from functools import lru_cache

from ..cache import TTLCache
from ..config import llm_api_key, llm_base_url, llm_json_mode, llm_model, llm_provider
from .client import LLMClient, OpenAICompatClient

log = logging.getLogger("sixtskibidi.llm")

CACHE_SECONDS = 10 * 60


@lru_cache(maxsize=1)
def get_llm() -> LLMClient | None:
    """Das konfigurierte Modell, oder None: dann arbeiten die Dienste mit ihrer Regel-Auswertung (ohne KI)."""
    if llm_provider() != "gateway":
        return None
    key, model = llm_api_key(), llm_model()
    if not key or not model:
        log.warning("LLM_PROVIDER=gateway, but the key or LLM_MODEL is missing: using the rule-based fallback")
        return None
    log.info("LLM enabled: model=%s base=%s", model, llm_base_url())
    return OpenAICompatClient(key, model, llm_base_url(), json_mode=llm_json_mode(), cache=TTLCache(CACHE_SECONDS))
