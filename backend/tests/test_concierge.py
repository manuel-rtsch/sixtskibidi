import logging
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.concierge import get_llm_client
from app.llm.client import LLMError
from app.main import app
from app.schemas_concierge import SearchIntent
from app.services.concierge import interpret, merge, resolve_location, rules_parse
from app.services.locations import MockLocationService

client = TestClient(app)
LOCATIONS = MockLocationService()
TODAY = date(2026, 11, 28)  # ein Samstag


def d(text: str) -> date:
    return date.fromisoformat(text)


class FakeLLM:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def complete_json(self, system, user):
        self.calls.append((system, user))
        if self.error:
            raise self.error
        return self.answer


# --- Regel-Auswertung -------------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Ich brauche ab Freitag ein Auto für 4 Leute, München Flughafen, bis Sonntag, am liebsten elektrisch",
     dict(location_query="München airport", pickup_date=d("2026-12-04"), return_date=d("2026-12-06"),
          min_passengers=4, electric_only=True)),
    ("tomorrow for 3 days automatic Frankfurt",
     dict(location_query="Frankfurt", pickup_date=d("2026-11-29"), return_date=d("2026-12-02"), transmission="automatic")),
    ("2.12. bis 5.12. Stuttgart Hauptbahnhof",
     dict(location_query="Stuttgart station", pickup_date=d("2026-12-02"), return_date=d("2026-12-05"))),
    ("2026-12-10 until 2026-12-12 in Berlin",
     dict(location_query="Berlin", pickup_date=d("2026-12-10"), return_date=d("2026-12-12"))),
    ("Übermorgen eine Woche Berlin", dict(location_query="Berlin", pickup_date=d("2026-11-30"), return_date=d("2026-12-07"))),
    ("ohne Schaltung, zu fünft, viel Gepäck", dict(transmission="automatic", min_passengers=5, min_bags=4)),
    ("a manual car for 2 suitcases", dict(transmission="manual", min_bags=2)),
    ("Familie, Tesla", dict(min_passengers=5, electric_only=True)),
    ("Wochenende München", dict(location_query="München", pickup_date=d("2026-12-04"), return_date=d("2026-12-06"))),
    ("Freitag", dict(pickup_date=d("2026-12-04"))),
    ("friday until sunday Munich airport",
     dict(location_query="Munich airport", pickup_date=d("2026-12-04"), return_date=d("2026-12-06"))),
    ("asdf qwertz", {}),
])
def test_rules_parse(text, expected):
    parsed = rules_parse(text, TODAY)
    assert parsed.model_dump(exclude_none=True) == expected


def test_a_weekday_that_is_today_means_next_week():
    assert rules_parse("Samstag", TODAY).pickup_date == d("2026-12-05")  # heute ist Samstag


def test_the_return_weekday_comes_after_the_pickup():
    parsed = rules_parse("von Mittwoch bis Dienstag", TODAY)
    assert parsed.pickup_date == d("2026-12-02") and parsed.return_date == d("2026-12-08")


def test_an_impossible_date_is_ignored_not_a_crash():
    assert rules_parse("31.2. Berlin", TODAY).pickup_date is None


# --- Ort auflösen -----------------------------------------------------------------------------

def test_airport_is_preferred_when_asked_for():
    location, others = resolve_location("Munich airport", LOCATIONS)
    assert location.location_id == "BRANCH:11" and location.type == "airport"
    assert len(others) == 4 and location not in others


def test_station_is_preferred_when_asked_for():
    location, _ = resolve_location("Munich station", LOCATIONS)
    assert location.type == "train_station"


def test_an_unknown_place_is_not_guessed():
    assert resolve_location("Atlantis", LOCATIONS) == (None, [])
    assert resolve_location(None, LOCATIONS) == (None, [])


# --- Zusammenführen ---------------------------------------------------------------------------

def test_new_values_override_old_ones_and_the_rest_stays():
    previous = SearchIntent(location_query="Munich", pickup_date=d("2026-12-04"), min_passengers=4, electric_only=True)
    merged = merge(previous, SearchIntent(min_passengers=7, electric_only=False))
    assert (merged.location_query, merged.pickup_date, merged.min_passengers, merged.electric_only) == ("Munich", d("2026-12-04"), 7, False)


# --- Ganzer Ablauf ----------------------------------------------------------------------------

def run(text, previous=None, llm=None):
    return interpret(text, previous, llm, LOCATIONS, today=TODAY)


def test_without_a_model_the_rule_based_parser_answers_and_says_so():
    r = run("Ab Freitag 4 Leute, München Flughafen, bis Sonntag, elektrisch")
    assert r.ai is False
    assert r.location.location_id == "BRANCH:11" and r.search.pickup_location_id == "BRANCH:11"
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-04"), d("2026-12-06"))
    assert r.search.electric_only is True and r.search.min_passengers == 4
    assert r.assumptions == []
    assert "electric car" in r.reply and "4+ people" in r.reply and "München Flughafen" in r.reply


def test_missing_dates_are_filled_in_and_the_player_is_told():
    r = run("München Flughafen")
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-11-29"), d("2026-12-02"))
    assert len(r.assumptions) == 2 and "tomorrow" in r.assumptions[0] and "3 days" in r.assumptions[1]


def test_past_dates_are_moved_to_tomorrow():
    r = run("2026-11-01 bis 2026-11-03 Munich")
    assert r.search.pickup_date == d("2026-11-29") and any("future" in a for a in r.assumptions)
    assert r.search.return_date >= r.search.pickup_date


def test_a_return_before_the_pickup_is_corrected():
    r = run("von 2026-12-10 bis 2026-12-08 Munich")
    assert r.search.return_date == d("2026-12-13") and any("before the pickup" in a for a in r.assumptions)


def test_without_a_place_the_concierge_asks():
    r = run("nächsten Freitag zwei Tage")
    assert r.location is None and r.search.pickup_location_id is None
    assert r.reply.endswith("Where would you like to pick up the car?")


def test_an_unknown_place_is_named_in_the_question():
    # Ein Modell versteht auch Orte, die die Regeln nicht kennen; findet Sixt sie nicht, fragen wir nach.
    r = run("Freitag Atlantis", llm=FakeLLM({**GOOD_ANSWER, "location_query": "Atlantis", "reply": None}))
    assert r.search.pickup_location_id is None and r.location is None
    assert r.reply == 'I could not find "Atlantis". Where would you like to pick up the car?'


def test_a_follow_up_changes_only_what_was_said():
    first = run("Freitag bis Sonntag München Flughafen 4 Leute")
    second = run("lieber elektrisch", previous=first.intent)
    assert second.search.electric_only is True
    assert second.search.pickup_location_id == "BRANCH:11" and second.search.min_passengers == 4
    assert (second.search.pickup_date, second.search.return_date) == (first.search.pickup_date, first.search.return_date)


# --- mit Modell -------------------------------------------------------------------------------

GOOD_ANSWER = {"location_query": "Munich airport", "pickup_date": "2026-12-04", "return_date": "2026-12-06",
               "pickup_time": None, "return_time": None, "transmission": None, "electric_only": True,
               "min_passengers": 4, "min_bags": None, "reply": "Gerne, ein Elektroauto für vier ab Freitag."}


def test_the_model_answer_is_used_and_marked_as_ai():
    llm = FakeLLM(GOOD_ANSWER)
    r = run("Freitag vier Leute München Flughafen bis Sonntag elektrisch", llm=llm)
    assert r.ai is True and r.reply == "Gerne, ein Elektroauto für vier ab Freitag."
    assert r.search.pickup_location_id == "BRANCH:11" and r.search.electric_only is True
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-04"), d("2026-12-06"))


def test_the_prompt_carries_today_the_text_and_forbids_prices():
    llm = FakeLLM(GOOD_ANSWER)
    run("irgendein Satz", previous=SearchIntent(min_passengers=3), llm=llm)
    system, user = llm.calls[0]
    assert "2026-11-28" in system and "Saturday" in system
    assert "Never mention prices" in system
    assert "irgendein Satz" in user and '"min_passengers": 3' in user


def test_the_prompt_has_a_calendar_so_the_model_need_not_calculate_dates():
    llm = FakeLLM(GOOD_ANSWER)
    run("x", llm=llm)
    system = llm.calls[0][0]
    assert "2026-11-29 Sunday (tomorrow)" in system and "2026-12-04 Friday" in system and "2026-12-08 Tuesday" in system
    assert "2026-12-09" not in system  # nur 10 Tage: ein kurzer Prompt ist auf der CPU viel schneller
    assert "2026-11-28 Saturday" not in system  # heute ist nicht buchbar


def test_the_prompt_examples_are_made_by_the_checked_rules_and_match_the_calendar():
    llm = FakeLLM(GOOD_ANSWER)
    run("x", llm=llm)
    system = llm.calls[0][0]
    assert '"pickup_date": "2026-12-04", "return_date": "2026-12-06"' in system  # Freitag bis Sonntag
    assert '"pickup_date": "2026-11-29", "return_date": "2026-12-02"' in system  # morgen, 3 Tage


def test_the_model_cannot_set_anything_outside_the_schema():
    llm = FakeLLM({**GOOD_ANSWER, "price": 1, "discount_percent": 99, "offer_id": "X"})
    r = run("x", llm=llm)
    assert r.ai is True and not hasattr(r.search, "discount_percent") and not hasattr(r.search, "price")


@pytest.mark.parametrize("answer", [
    {"min_passengers": "many"}, {"min_passengers": 99}, {"pickup_date": "next friday"},
    {"transmission": "cvt"}, {"pickup_time": "25:99"},
])
def test_unusable_model_values_fall_back_to_the_rules(answer):
    r = run("Freitag Munich", llm=FakeLLM({**GOOD_ANSWER, **answer}))
    assert r.ai is False and r.search.pickup_date == d("2026-12-04")  # die Regeln haben es gelesen


def test_a_failing_model_falls_back_to_the_rules():
    r = run("Freitag Munich Flughafen", llm=FakeLLM(error=LLMError("rate limit")))
    assert r.ai is False and r.search.pickup_location_id == "BRANCH:11"


def test_a_very_long_model_reply_is_cut():
    r = run("x Munich", llm=FakeLLM({**GOOD_ANSWER, "reply": "A" * 1000}))
    assert len(r.reply) == 300


def test_an_empty_model_reply_gets_a_generated_one():
    r = run("Freitag Munich airport", llm=FakeLLM({**GOOD_ANSWER, "reply": "  "}))
    assert r.ai is True and r.reply.startswith("Looking for") and "München Flughafen" in r.reply


def test_a_model_that_returns_dates_in_the_past_is_corrected():
    # "woche" ist ein Anhaltspunkt für ein Datum, die Daten des Modells werden also übernommen, dann korrigiert.
    r = run("Anfang der Woche München", llm=FakeLLM({**GOOD_ANSWER, "location_query": "München",
                                                    "pickup_date": "2026-11-01", "return_date": "2026-11-03"}))
    assert r.search.pickup_date == d("2026-11-29") and any("future" in a for a in r.assumptions)


# --- API ---------------------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clear():
    yield
    app.dependency_overrides.clear()


def test_api_without_a_model_answers_with_the_rules():
    data = client.post("/api/concierge", json={"text": "Freitag München Flughafen 4 Leute"}).json()
    assert data["ai"] is False and data["search"]["pickup_location_id"] == "BRANCH:11"
    assert data["location"]["title"] == "München Flughafen" and data["intent"]["min_passengers"] == 4
    assert date.fromisoformat(data["search"]["pickup_date"]) > date.today()


def test_api_with_a_model_says_ai_true():
    app.dependency_overrides[get_llm_client] = lambda: FakeLLM(GOOD_ANSWER)
    assert client.post("/api/concierge", json={"text": "x"}).json()["ai"] is True


def test_api_the_answer_can_go_straight_into_offers():
    data = client.post("/api/concierge", json={"text": "Munich Airport, elektrisch"}).json()
    s = data["search"]
    offers = client.get("/api/offers", params={
        "pickup_location_id": s["pickup_location_id"], "pickup_date": s["pickup_date"], "return_date": s["return_date"],
        "electric_only": s["electric_only"]})
    assert offers.status_code == 200 and all(o["is_electric"] for o in offers.json()["offers"])


def test_api_follow_up_with_the_returned_intent():
    first = client.post("/api/concierge", json={"text": "Freitag Munich airport"}).json()
    second = client.post("/api/concierge", json={"text": "7 Personen", "previous": first["intent"]}).json()
    assert second["search"]["min_passengers"] == 7 and second["search"]["pickup_location_id"] == "BRANCH:11"


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": "x" * 501}, {"text": "x", "previous": {"min_passengers": 99}}])
def test_api_rejects_bad_input(body):
    assert client.post("/api/concierge", json=body).status_code == 422


def test_api_never_logs_what_the_player_typed(caplog):
    caplog.set_level(logging.DEBUG, logger="sixtskibidi")
    client.post("/api/concierge", json={"text": "mein geheimer Wunsch für München"})
    assert "concierge ai=False" in caplog.text
    assert "geheimer Wunsch" not in caplog.text


def test_the_intent_schema_rejects_nonsense():
    with pytest.raises(ValidationError):
        SearchIntent(min_passengers=0)


# --- Grounding: das Modell darf nichts erfinden --------------------------------------------------

def model_says(**fields):
    return FakeLLM({k: None for k in GOOD_ANSWER} | {"reply": "ok"} | fields)


class FakeLocations:
    """Kennt nur die angegebenen Orte, so dass sich "Orte, die nur das Modell kennt" testen lassen."""

    def __init__(self, *titles):
        from app.schemas import Location
        self.known = {t.lower(): Location(location_id=f"BRANCH:{i}", title=t, type="car_rental", is_branch=True)
                      for i, t in enumerate(titles, 1)}

    def suggest(self, query, purpose=None):
        return [loc for key, loc in self.known.items() if query.lower() in key]


def run_with(text, llm, locations=LOCATIONS, previous=None):
    return interpret(text, previous, llm, locations, today=TODAY)


def test_an_invented_filter_is_dropped():
    # Das 3B-Modell erfand "automatic", obwohl niemand etwas zum Getriebe sagte.
    r = run_with("Freitag München Flughafen", model_says(location_query="München", transmission="automatic"))
    assert r.ai is True and r.search.transmission is None


@pytest.mark.parametrize("text,model_value,expected", [
    ("I need a cheap car in Frankfurt, no manual please", "manual", "automatic"),   # Verneinung nicht umdrehen
    ("ohne Schaltung bitte, München", "manual", "automatic"),
    ("manual gearbox in Munich", "automatic", "manual"),
])
def test_the_rules_win_over_the_model_when_they_found_the_transmission(text, model_value, expected):
    assert run_with(text, model_says(transmission=model_value)).search.transmission == expected


@pytest.mark.parametrize("text,expected", [("kein Elektroauto, München", False), ("no electric please, Munich", False),
                                           ("nicht unbedingt elektrisch", False), ("elektrisch, München", True)])
def test_electric_negation_is_understood(text, expected):
    assert rules_parse(text, TODAY).electric_only is expected


def test_a_model_electric_wish_without_a_cue_is_dropped():
    assert run_with("Freitag München", model_says(electric_only=True)).search.electric_only is False


def test_dates_from_the_model_need_a_cue_in_the_sentence():
    r = run_with("München Flughafen", model_says(location_query="München", pickup_date="2026-12-10", return_date="2026-12-12"))
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-11-29"), d("2026-12-02"))  # Standard, nicht erfunden
    assert len(r.assumptions) == 2


def test_dates_from_the_model_are_used_when_the_sentence_has_a_cue():
    r = run_with("München Flughafen irgendwann nächste Woche", model_says(location_query="München", pickup_date="2026-12-02", return_date="2026-12-04"))
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-02"), d("2026-12-04"))


def test_the_dates_in_the_sentence_beat_wrong_dates_from_the_model():
    wrong = model_says(location_query="München", pickup_date="2026-11-29", return_date="2026-12-02")
    r = run_with("ab Freitag bis Sonntag München Flughafen", wrong)
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-04"), d("2026-12-06"))


def test_numbers_need_a_cue_too():
    r = run_with("München Flughafen", model_says(location_query="München", min_passengers=4, min_bags=5))
    assert r.search.min_passengers is None and r.search.min_bags is None
    r = run_with("wir sind vier und haben viel Gepäck, München", model_says(location_query="München", min_passengers=4, min_bags=3))
    assert r.search.min_passengers == 4 and r.search.min_bags == 4  # Regeln: "viel Gepäck" = 4, sie haben Vorrang


def test_a_place_only_the_model_knows_is_taken_and_checked_by_the_location_search():
    locations = FakeLocations("Heidelberg Hauptbahnhof")
    r = run_with("Freitag in Heidelberg", model_says(location_query="Heidelberg", reply="Heidelberg, Freitag."), locations)
    assert r.location.title == "Heidelberg Hauptbahnhof" and r.reply == "Heidelberg, Freitag."


def test_a_model_place_that_sixt_does_not_know_falls_back_to_the_city_in_the_sentence():
    r = run_with("ich möchte nach Stuttgart", model_says(location_query="Stuttgartt Airportt"))
    assert r.location is not None and "Stuttgart" in r.location.title


def test_the_city_in_the_sentence_beats_a_different_city_from_the_model():
    r = run_with("ein Auto in Frankfurt", model_says(location_query="Berlin"))
    assert r.location.title.startswith("Frankfurt")


def test_a_follow_up_keeps_everything_the_model_invented_nothing_about():
    first = run("Freitag bis Sonntag München Flughafen 4 Leute elektrisch")
    # Das Modell meldet bei "sieben Sitze" fälschlich neue Daten, Ort und Filter: nichts davon hat einen Anhaltspunkt.
    noisy = model_says(location_query="Berlin", pickup_date="2026-11-30", return_date="2026-11-30", electric_only=False,
                       min_passengers=7, min_bags=5)
    second = run_with("lieber sieben Sitze", noisy, previous=first.intent)
    assert second.search.min_passengers == 7
    assert (second.search.pickup_date, second.search.return_date) == (first.search.pickup_date, first.search.return_date)
    assert second.search.electric_only is True and second.search.min_bags is None
    assert second.location.location_id == first.location.location_id


def test_the_model_reply_is_kept_even_though_the_facts_come_from_the_checks():
    r = run_with("Freitag München Flughafen", model_says(location_query="München", reply="Alles klar, Freitag am Flughafen!"))
    assert r.ai is True and r.reply == "Alles klar, Freitag am Flughafen!"


@pytest.mark.parametrize("text,model_place,kept", [
    ("lieber sieben Sitze", "Berlin", False),           # der Ort kommt im Satz nicht vor: erfunden
    ("wir sind zu viert", "Hamburg Flughafen", False),
    ("Freitag in Heidelberg", "Heidelberg", True),
    ("Freitag in Heidelberg", "Heidelberg Hauptbahnhof", True),
    ("Freitag in Heidlberg", "Heidelberg", True),       # Tippfehler im Satz, die ersten vier Buchstaben stimmen
])
def test_a_model_place_must_appear_in_the_sentence(text, model_place, kept):
    rules = rules_parse(text, TODAY)
    from app.services.concierge import ground
    grounded = ground(text, SearchIntent(location_query=model_place), rules)
    assert (grounded.location_query == model_place) is kept


@pytest.mark.parametrize("text,model_bags,expected", [
    ("wir brauchen Platz für Koffer, München", 7, None),          # ein Gepäckwort, aber keine Zahl: erfunden
    ("wir haben zwei Koffer, München", 2, 2),                      # Gepäckwort und Zahlwort
    ("wir sind 4 Leute, München", 3, None),                        # eine Zahl, aber kein Gepäckwort
    ("München", 5, None),
])
def test_a_bag_count_needs_both_a_bag_word_and_a_number(text, model_bags, expected):
    r = run_with(text, model_says(location_query="München", min_bags=model_bags))
    assert r.search.min_bags == expected


def test_family_is_left_to_the_rules_not_to_a_made_up_number():
    r = run_with("wir sind eine Familie in München", model_says(location_query="München", min_passengers=9))
    assert r.search.min_passengers == 5  # die Regel "Familie = 5" hat Vorrang vor der Zahl des Modells


def test_the_prompt_examples_leave_out_empty_keys():
    llm = FakeLLM(GOOD_ANSWER)
    run("x", llm=llm)
    assert '"transmission": null' not in llm.calls[0][0].split("Examples:")[1]


def test_the_sentence_that_produced_an_invented_bag_count():
    # "eine Woche" enthält "ein": das hatte das Zahlwort-Muster fälschlich als Zahl gelesen (min_bags 7 vom 3B-Modell).
    text = "hey ich will mit meiner familie nach stuttgart, ab übermorgen eine woche, brauchen platz für koffer"
    r = run_with(text, model_says(location_query="Stuttgart", min_bags=7, min_passengers=9))
    assert r.search.min_bags is None
    assert r.search.min_passengers == 5  # "Familie" gilt, die 9 des Modells nicht
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-11-30"), d("2026-12-07"))
    assert r.location.title.startswith("Stuttgart")


@pytest.mark.parametrize("text,model_seats,expected", [
    ("wir brauchen ein Auto für vier Personen, München", 4, 4),      # Zahlwort neben "Personen"
    ("we are four people, Munich", 4, 4),
    ("wir sind vier, München", 4, 4),                                # "sind vier"
    ("am 5.12. in München", 5, None),                                # eine Zahl im Datum ist keine Personenzahl
    ("Freitag bis Sonntag München, ruhig vier Tage", 4, None),       # "vier Tage" sind keine vier Personen
])
def test_a_seat_count_needs_a_number_next_to_a_people_word(text, model_seats, expected):
    r = run_with(text, model_says(location_query="München", min_passengers=model_seats))
    assert r.search.min_passengers == expected


# --- Zahlwörter in den Regeln ----------------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("Wir sind zu fünft mit zwei Koffern, Hamburg Hauptbahnhof, ab Montag drei Tage",
     dict(location_query="Hamburg station", pickup_date=d("2026-11-30"), return_date=d("2026-12-03"), min_passengers=5, min_bags=2)),
    ("vier Personen, drei suitcases", dict(min_passengers=4, min_bags=3)),
    ("we are four people", dict(min_passengers=4)),
    ("wir sind vier", dict(min_passengers=4)),
    ("wir sind vier Tage unterwegs, München", dict(location_query="München")),     # Tage sind keine Personen
    ("we are two days in Berlin", dict(location_query="Berlin")),
    ("Freitag für fünf Nächte", dict(pickup_date=d("2026-12-04"), return_date=d("2026-12-09"))),
    ("meine Familie, eine Woche, Freitag", dict(min_passengers=5, pickup_date=d("2026-12-04"), return_date=d("2026-12-11"))),
])
def test_rules_understand_number_words(text, expected):
    assert rules_parse(text, TODAY).model_dump(exclude_none=True) == expected


# --- Antworttext des Modells prüfen -------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    "Sicherстначалом завтрашним воскресеньем без ручного变速箱",   # echtes Beispiel des lokalen 3B-Modells
    "好的，我会帮你找车",
    "こんにちは",
    "Ich besorge dir 90% Rabatt!",
    "Gratis Upgrade inklusive",
    "Great price: 49 EUR per day",
    "Cheaper than ever, a discount for you",
    "Das kostet nur 30 €",
    "",
    "   ",
])
def test_a_reply_that_mixes_scripts_or_talks_about_money_is_replaced(bad):
    r = run_with("Freitag München Flughafen", model_says(location_query="München", reply=bad))
    assert r.ai is True
    assert r.reply.startswith("Looking for") and "München Flughafen" in r.reply  # der generierte Satz


@pytest.mark.parametrize("good", [
    "Alles klar: ein Elektroauto für vier, Freitag bis Sonntag am Münchner Flughafen. 🚗",
    "Got it: an automatic car in Frankfurt for the weekend.",
    "Okay, siete posti e cambio automatico.",   # andere lateinische Sprachen sind in Ordnung
    "Très bien, une voiture électrique pour quatre.",
])
def test_normal_replies_in_latin_script_are_kept(good):
    r = run_with("Freitag München Flughafen", model_says(location_query="München", reply=good))
    assert r.reply == good


# --- welches Modell geantwortet hat --------------------------------------------------------------------

class NamedLLM(FakeLLM):
    def __init__(self, model, answer):
        super().__init__(answer)
        self.model = model


def test_the_response_names_the_model_that_answered():
    r = run_with("Freitag München", NamedLLM("gpt-4.1-mini", GOOD_ANSWER))
    assert r.ai is True and r.model == "gpt-4.1-mini"


def test_a_chain_reports_the_link_that_actually_answered():
    class Chain(FakeLLM):
        model_used = "qwen2.5:3b"  # das lokale Modell hat übernommen
    r = run_with("Freitag München", Chain(GOOD_ANSWER))
    assert r.model == "qwen2.5:3b"


def test_without_a_model_there_is_no_model_name():
    assert run_with("Freitag München", None).model is None
    assert run_with("Freitag München", FakeLLM(error=LLMError("x"))).model is None  # Rückfall auf die Regeln


def test_a_model_without_a_name_is_still_ai():
    r = run_with("Freitag München", FakeLLM(GOOD_ANSWER))
    assert r.ai is True and r.model is None


def test_api_includes_the_model_name():
    app.dependency_overrides[get_llm_client] = lambda: NamedLLM("claude-haiku-5.5", GOOD_ANSWER)
    assert client.post("/api/concierge", json={"text": "Freitag München"}).json()["model"] == "claude-haiku-5.5"


# --- ausgeschriebene Daten (Fehlerbericht: "vom 1. Dezember 2026 bis zum 4. Dezember 2026" wurde ignoriert) -----------

BUG_REPORT = ("ich brauche ein familienauto für 4 personen vom 1. dezember 2026 bis zum 4. dezember 2026. "
              "abholung in stuttgart flughafen mit einem großen kofferraum")


def test_the_sentence_from_the_bug_report():
    parsed = rules_parse(BUG_REPORT, TODAY)
    assert parsed.model_dump(exclude_none=True) == dict(
        location_query="Stuttgart airport", pickup_date=d("2026-12-01"), return_date=d("2026-12-04"),
        min_passengers=4, min_bags=4)  # "Familienauto" + "4 Personen": die genannte Zahl gilt, nicht die 5 der Familie


def test_the_bug_report_sentence_no_longer_produces_assumptions():
    r = run(BUG_REPORT)
    assert r.assumptions == []
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-01"), d("2026-12-04"))
    assert r.location.title == "Stuttgart Flughafen"


@pytest.mark.parametrize("text,pickup,return_", [
    ("vom 1. bis 4. Dezember Stuttgart", "2026-12-01", "2026-12-04"),                 # gemeinsamer Monat
    ("vom 1. bis zum 4. Dezember 2026", "2026-12-01", "2026-12-04"),
    ("1. Dezember bis 4. Dezember", "2026-12-01", "2026-12-04"),
    ("from December 1st to December 4th in Munich", "2026-12-01", "2026-12-04"),
    ("from 1st of December until the 4th of December", "2026-12-01", "2026-12-04"),
    ("Dec 10 until Dec 12", "2026-12-10", "2026-12-12"),
    ("10 dez - 12 dez", "2026-12-10", "2026-12-12"),
    ("am 24.12. bis 27.12. München", "2026-12-24", "2026-12-27"),
    ("1. januar bis 3. januar", "2027-01-01", "2027-01-03"),                          # ohne Jahr: das nächste Vorkommen
    ("vom 30. Dezember 2026 bis 2. Januar 2027", "2026-12-30", "2027-01-02"),         # Jahreswechsel
    ("3. März 2027 bis 5. März 2027", "2027-03-03", "2027-03-05"),
])
def test_written_out_dates(text, pickup, return_):
    parsed = rules_parse(text, TODAY)
    assert (parsed.pickup_date, parsed.return_date) == (d(pickup), d(return_))


def test_a_pickup_date_in_words_plus_a_duration():
    parsed = rules_parse("ab 1. Dezember drei Tage Stuttgart", TODAY)
    assert (parsed.pickup_date, parsed.return_date) == (d("2026-12-01"), d("2026-12-04"))


@pytest.mark.parametrize("text", ["31. Februar bis 3. März", "ich bin im mai 4 personen"])
def test_impossible_or_incomplete_dates_do_not_crash(text):
    rules_parse(text, TODAY)  # darf nicht abstürzen (31. Februar gibt es nicht)


def test_a_number_before_a_people_word_is_not_a_date():
    parsed = rules_parse("4 personen, 2 koffer", TODAY)
    assert parsed.pickup_date is None and parsed.min_passengers == 4 and parsed.min_bags == 2


@pytest.mark.parametrize("text", ["großer Kofferraum", "einen großen Kofferraum bitte", "a car with a large trunk", "big boot"])
def test_a_big_trunk_means_a_lot_of_luggage(text):
    assert rules_parse(text, TODAY).min_bags == 4


def test_a_month_name_is_a_cue_for_dates_of_the_model():
    # "irgendwann im Dezember" nennt keinen Tag; die Regeln finden nichts, das Modell schon. Der Monat genügt als Anhaltspunkt.
    model = model_says(location_query="München", pickup_date="2026-12-10", return_date="2026-12-12")
    r = run_with("irgendwann im Dezember in München", model)
    assert (r.search.pickup_date, r.search.return_date) == (d("2026-12-10"), d("2026-12-12"))
