import json
import logging

import httpx
import pytest

from app.cache import TTLCache
from app.llm.client import LLMError, OpenAICompatClient, RateLimiter, extract_json
from app.llm.factory import get_llm

KEY = "sk-test-geheim-12345"


def make(handler, **kwargs) -> tuple[OpenAICompatClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    client = OpenAICompatClient(KEY, "test-model", "https://gateway.test/v1/", transport=httpx.MockTransport(wrapped), **kwargs)
    return client, seen


def answer(content: str, **extra) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}], **extra})


# --- JSON aus Modellantworten -----------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ('{"a": 1}', {"a": 1}),
    ('```json\n{"a": 1}\n```', {"a": 1}),
    ('Sure! Here you go:\n{"a": {"b": [1, 2]}}\nAnything else?', {"a": {"b": [1, 2]}}),
    ('  \n {"text": "mit } Klammer"}  ', {"text": "mit } Klammer"}),
])
def test_extract_json(text, expected):
    assert extract_json(text) == expected


@pytest.mark.parametrize("text", ["", "no json here", "{not json}", "[1, 2, 3]", '"text"'])
def test_extract_json_rejects_everything_else(text):
    with pytest.raises(LLMError):
        extract_json(text)


# --- Request ---------------------------------------------------------------------------------

def test_the_request_has_the_openai_shape_and_only_the_necessary_fields():
    client, seen = make(lambda r: answer('{"ok": true}'))
    assert client.complete_json("system text", "user text") == {"ok": True}
    request = seen[0]
    assert str(request.url) == "https://gateway.test/v1/chat/completions"  # Schrägstrich am Ende wird bereinigt
    assert request.headers["authorization"] == f"Bearer {KEY}"
    body = json.loads(request.content)
    assert body == {"model": "test-model", "messages": [
        {"role": "system", "content": "system text"}, {"role": "user", "content": "user text"}]}
    # kein temperature/max_tokens: manche Modelle lehnen sie ab


def test_json_mode_is_opt_in():
    client, seen = make(lambda r: answer("{}"), json_mode=True)
    client.complete_json("s", "u")
    assert json.loads(seen[0].content)["response_format"] == {"type": "json_object"}


# --- Fehler ---------------------------------------------------------------------------------

@pytest.mark.parametrize("status", [400, 401, 429, 500])
def test_http_errors_become_llm_errors_without_the_key(status):
    client, _ = make(lambda r: httpx.Response(status, text=f"denied for key {KEY}"))
    with pytest.raises(LLMError) as info:
        client.complete_json("s", "u")
    assert str(status) in str(info.value) and KEY not in str(info.value)


def test_network_errors_become_llm_errors():
    def boom(request):
        raise httpx.ConnectTimeout("timed out")

    client, _ = make(boom)
    with pytest.raises(LLMError, match="ConnectTimeout"):
        client.complete_json("s", "u")


@pytest.mark.parametrize("response", [
    httpx.Response(200, text="not json"),
    httpx.Response(200, json={"choices": []}),
    httpx.Response(200, json={"nothing": 1}),
    answer("I cannot help with that"),
])
def test_unusable_answers_become_llm_errors(response):
    client, _ = make(lambda r: response)
    with pytest.raises(LLMError):
        client.complete_json("s", "u")


# --- Kontingent schützen ----------------------------------------------------------------------

def test_the_rate_limiter_blocks_the_call_over_the_limit_without_sending_it():
    client, seen = make(lambda r: answer("{}"), limiter=RateLimiter(max_calls=2, per_seconds=60))
    client.complete_json("s", "1")
    client.complete_json("s", "2")
    with pytest.raises(LLMError, match="rate limit"):
        client.complete_json("s", "3")
    assert len(seen) == 2


def test_rate_limiter_window_slides():
    now = [0.0]
    limiter = RateLimiter(max_calls=1, per_seconds=10, clock=lambda: now[0])
    assert limiter.allow() and not limiter.allow()
    now[0] = 10.0
    assert limiter.allow()


def test_the_same_question_is_asked_once():
    client, seen = make(lambda r: answer('{"n": 1}'), cache=TTLCache(600))
    assert client.complete_json("s", "u") == client.complete_json("s", "u")
    assert len(seen) == 1
    client.complete_json("s", "anders")
    assert len(seen) == 2


def test_failures_are_not_cached():
    replies = iter([httpx.Response(500, text="x"), answer('{"n": 1}')])
    client, seen = make(lambda r: next(replies), cache=TTLCache(600))
    with pytest.raises(LLMError):
        client.complete_json("s", "u")
    assert client.complete_json("s", "u") == {"n": 1}
    assert len(seen) == 2


# --- Log: nie Key, nie Inhalt ----------------------------------------------------------------

def test_the_log_has_neither_key_nor_prompt(caplog):
    caplog.set_level(logging.DEBUG, logger="sixtskibidi")
    client, _ = make(lambda r: answer('{"ok": 1}', usage={"total_tokens": 321}))
    client.complete_json("sehr geheimer system prompt", "geheime nutzereingabe")
    assert "tokens=321" in caplog.text and "test-model" in caplog.text
    for secret in (KEY, "geheimer system prompt", "geheime nutzereingabe"):
        assert secret not in caplog.text


# --- Auswahl über die Umgebung ---------------------------------------------------------------

@pytest.fixture
def fresh_factory(monkeypatch):
    for name in ("LLM_PROVIDER", "LLM_MODEL", "SIXT_LLM_API_KEY", "SIXT_IMAGE_API_KEY", "SIXT_IMAGE_KEY", "LLM_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    get_llm.cache_clear()
    yield monkeypatch
    get_llm.cache_clear()


def test_without_configuration_there_is_no_llm(fresh_factory):
    assert get_llm() is None


def test_gateway_needs_key_and_model(fresh_factory, caplog):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    assert get_llm() is None  # weder Key noch Modell
    get_llm.cache_clear()
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    assert get_llm() is None  # Modell fehlt
    assert KEY not in caplog.text


def test_gateway_with_key_and_model_gives_a_client(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "some-model")
    fresh_factory.setenv("SIXT_IMAGE_API_KEY", KEY)  # der Key der Bildpipeline gilt auch
    assert isinstance(get_llm(), OpenAICompatClient)


def test_a_key_alone_never_switches_the_llm_on(fresh_factory):
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    fresh_factory.setenv("LLM_MODEL", "some-model")
    assert get_llm() is None  # LLM_PROVIDER fehlt: Standard bleibt "mock"
