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


def test_temperature_is_only_sent_when_set():
    client, seen = make(lambda r: answer("{}"))
    client.complete_json("s", "u")
    assert "temperature" not in json.loads(seen[0].content)  # manche Modelle lehnen den Parameter ab
    client, seen = make(lambda r: answer("{}"), temperature=0)
    client.complete_json("s", "u")
    assert json.loads(seen[0].content)["temperature"] == 0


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
    for name in ("LLM_PROVIDER", "LLM_MODEL", "LLM_BASE_URL", "LLM_TIMEOUT", "LLM_JSON_MODE", "LLM_TEMPERATURE",
                 "LLM_FALLBACK_MODEL", "LLM_FALLBACK_BASE_URL",
                 "SIXT_LLM_API_KEY", "SIXT_IMAGE_API_KEY", "SIXT_IMAGE_KEY", "LLM_API_KEY"):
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


# --- lokales Modell (zum Beispiel Ollama) -----------------------------------------------------

LOCAL = "http://localhost:11434/v1"


def test_a_local_model_needs_no_key(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "qwen2.5:3b")
    fresh_factory.setenv("LLM_BASE_URL", LOCAL)
    client = get_llm()
    assert isinstance(client, OpenAICompatClient) and client._base == LOCAL


def test_the_real_gateway_key_is_never_sent_to_a_local_server(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "qwen2.5:3b")
    fresh_factory.setenv("LLM_BASE_URL", LOCAL)
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)  # liegt in der Umgebung, soll aber nicht an localhost gehen
    assert get_llm()._key == "local"


@pytest.mark.parametrize("url", ["http://127.0.0.1:11434/v1", "http://localhost:8080/v1"])
def test_loopback_addresses_count_as_local(fresh_factory, url):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "m")
    fresh_factory.setenv("LLM_BASE_URL", url)
    assert get_llm()._key == "local"


def test_a_remote_server_still_needs_the_key(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "m")
    fresh_factory.setenv("LLM_BASE_URL", "https://llm.example.com/v1")
    assert get_llm() is None
    get_llm.cache_clear()
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    assert get_llm()._key == KEY


def test_a_hostname_that_only_starts_with_localhost_is_not_local(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "m")
    fresh_factory.setenv("LLM_BASE_URL", "https://localhost.evil.example/v1")
    assert get_llm() is None  # kein Key, und keine Ausnahme für diesen Namen


def test_the_timeout_comes_from_the_environment(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "m")
    fresh_factory.setenv("LLM_BASE_URL", LOCAL)
    fresh_factory.setenv("LLM_TIMEOUT", "90")
    assert get_llm()._http.timeout.read == 90.0
    get_llm.cache_clear()
    fresh_factory.setenv("LLM_TIMEOUT", "kaputt")
    assert get_llm()._http.timeout.read == 30.0


# --- Kette: erst das Gateway, dann das lokale Modell --------------------------------------------------

import threading  # noqa: E402

from app.llm.client import FallbackLLM, LLMUnavailable  # noqa: E402


class Stub:
    """Ein Modell, das antwortet oder einen Fehler wirft; zählt seine Aufrufe."""

    def __init__(self, model, answer=None, error=None):
        self.model, self.answer, self.error, self.calls = model, answer or {"from": model}, error, 0

    def complete_json(self, system, user):
        self.calls += 1
        if self.error:
            raise self.error
        return self.answer


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def chain(*clients, cooldown=60.0):
    clock = Clock()
    return FallbackLLM(list(clients), cooldown=cooldown, clock=clock), clock


def test_the_first_model_answers_when_it_works():
    a, b = Stub("gateway"), Stub("local")
    llm, _ = chain(a, b)
    assert llm.complete_json("s", "u") == {"from": "gateway"}
    assert (a.calls, b.calls) == (1, 0) and llm.model_used == "gateway"


def test_an_unavailable_model_falls_through_to_the_next():
    a, b = Stub("gateway", error=LLMUnavailable("HTTP 429 budget")), Stub("local")
    llm, _ = chain(a, b)
    assert llm.complete_json("s", "u") == {"from": "local"} and llm.model_used == "local"


def test_an_unavailable_model_is_skipped_for_a_while_then_tried_again():
    a, b = Stub("gateway", error=LLMUnavailable("HTTP 429")), Stub("local")
    llm, clock = chain(a, b, cooldown=60)
    llm.complete_json("s", "1")
    llm.complete_json("s", "2")
    assert a.calls == 1  # beim zweiten Mal übersprungen, niemand wartet noch auf den Fehler
    clock.now = 61
    a.error = None  # das Gateway ist wieder da
    llm.complete_json("s", "3")
    assert a.calls == 2 and llm.model_used == "gateway"


def test_an_unusable_answer_does_not_put_a_model_on_hold():
    a, b = Stub("gateway", error=LLMError("not json")), Stub("local")
    llm, _ = chain(a, b)
    llm.complete_json("s", "1")
    llm.complete_json("s", "2")
    assert a.calls == 2 and b.calls == 2  # ein einzelner Formatfehler sperrt das beste Modell nicht


def test_when_every_model_fails_the_last_error_is_raised():
    llm, _ = chain(Stub("a", error=LLMUnavailable("first")), Stub("b", error=LLMUnavailable("second")))
    with pytest.raises(LLMUnavailable, match="second"):
        llm.complete_json("s", "u")


def test_when_every_model_is_on_hold_they_are_tried_anyway():
    a, b = Stub("a", error=LLMUnavailable("x")), Stub("b", error=LLMUnavailable("y"))
    llm, _ = chain(a, b)
    for _ in range(2):
        with pytest.raises(LLMUnavailable):
            llm.complete_json("s", "u")
    assert (a.calls, b.calls) == (2, 2)  # nie dauerhaft "nichts probieren"


def test_an_empty_chain_is_an_error():
    llm, _ = chain()
    with pytest.raises(LLMError):
        llm.complete_json("s", "u")


def test_model_used_is_per_thread():
    llm, _ = chain(Stub("gateway"))
    seen = {}

    def work(name):
        llm.complete_json("s", name)
        seen[name] = llm.model_used

    threads = [threading.Thread(target=work, args=(n,)) for n in ("a", "b")]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert seen == {"a": "gateway", "b": "gateway"} and llm.model_used is None  # der Hauptthread hat nichts gesehen


def test_http_and_rate_limit_failures_are_unavailable_but_a_bad_format_is_not():
    for status in (401, 429, 500):
        client, _ = make(lambda r, s=status: httpx.Response(s, text="x"))
        with pytest.raises(LLMUnavailable):
            client.complete_json("s", "u")
    client, _ = make(lambda r: answer("no json here"))
    with pytest.raises(LLMError) as info:
        client.complete_json("s", "u")
    assert not isinstance(info.value, LLMUnavailable)
    client, _ = make(lambda r: answer("{}"), limiter=RateLimiter(max_calls=0))
    with pytest.raises(LLMUnavailable):
        client.complete_json("s", "u")


def test_the_client_knows_its_model_name():
    client, _ = make(lambda r: answer("{}"))
    assert client.model == "test-model"


# --- Kette aus der Umgebung --------------------------------------------------------------------------

def test_a_fallback_model_builds_a_chain_with_a_local_second_link(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "gpt-4.1-mini")
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    fresh_factory.setenv("LLM_FALLBACK_MODEL", "qwen2.5:3b")
    llm = get_llm()
    assert isinstance(llm, FallbackLLM)
    primary, local = llm._clients
    assert (primary.model, primary._key, primary._base) == ("gpt-4.1-mini", KEY, "https://llm.orange.sixt.com/v1")
    assert (local.model, local._key, local._base) == ("qwen2.5:3b", "local", "http://localhost:11434/v1")  # nie der echte Key


def test_without_a_key_the_chain_starts_with_the_local_model(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "gpt-4.1-mini")
    fresh_factory.setenv("LLM_FALLBACK_MODEL", "qwen2.5:3b")
    llm = get_llm()
    assert isinstance(llm, OpenAICompatClient) and llm.model == "qwen2.5:3b"


def test_the_fallback_address_can_be_changed(fresh_factory):
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "m")
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    fresh_factory.setenv("LLM_FALLBACK_MODEL", "other")
    fresh_factory.setenv("LLM_FALLBACK_BASE_URL", "http://127.0.0.1:8080/v1/")
    assert get_llm()._clients[1]._base == "http://127.0.0.1:8080/v1"


def test_the_chain_environment_is_cleaned_between_tests(fresh_factory):
    assert get_llm() is None


# --- Start: das Modell steht sofort im Log -----------------------------------------------------------------

def test_the_chain_is_announced_when_the_server_starts(fresh_factory, caplog):
    from fastapi.testclient import TestClient
    from app.main import app

    caplog.set_level(logging.INFO, logger="sixtskibidi")
    fresh_factory.setenv("LLM_PROVIDER", "gateway")
    fresh_factory.setenv("LLM_MODEL", "gpt-4.1-mini")
    fresh_factory.setenv("SIXT_LLM_API_KEY", KEY)
    fresh_factory.setenv("LLM_FALLBACK_MODEL", "qwen2.5:3b")
    with TestClient(app):  # "with" startet den Lebenszyklus der App, genau wie uvicorn beim Start
        pass
    assert "LLM enabled: gpt-4.1-mini -> qwen2.5:3b (local)" in caplog.text
    assert KEY not in caplog.text


def test_the_start_says_so_when_no_model_is_configured(fresh_factory, caplog):
    from fastapi.testclient import TestClient
    from app.main import app

    caplog.set_level(logging.INFO, logger="sixtskibidi")
    with TestClient(app):
        pass
    assert "No language model configured" in caplog.text and "ai: false" in caplog.text


def test_plain_test_clients_do_not_trigger_the_start(fresh_factory):
    from fastapi.testclient import TestClient
    from app.main import app

    get_llm.cache_clear()
    TestClient(app).get("/health")  # ohne "with": kein Lebenszyklus, die Tests bleiben unabhängig vom Start
    assert get_llm.cache_info().currsize == 0
