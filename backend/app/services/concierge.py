"""Concierge: aus einem Satz eine geprüfte Suche machen.

Ein Sprachmodell (falls konfiguriert) liest den Satz und liefert **nur, was gesucht wird**: Ort, Daten,
Filter und einen erklärenden Satz. Es entscheidet nie über Preise, Autos oder Rabatte. Alles, was es
liefert, wird gegen ein festes Schema geprüft, Orte lösen wir selbst über die Standortsuche auf, und
Daten werden korrigiert, wenn sie nicht passen.

Ohne Modell, bei einem Fehler oder bei Unbrauchbarem greift eine Regel-Auswertung (`rules_parse`). Die ist
keine KI, und die Antwort sagt das ehrlich mit `ai: false`.
"""
from __future__ import annotations

import json
import logging
import re
import unicodedata
from datetime import date, timedelta
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from ..llm.client import LLMClient, LLMError
from ..schemas import Location
from ..schemas_concierge import ConciergeResponse, ConciergeSearch, SearchIntent
from .locations import LocationService

log = logging.getLogger("sixtskibidi.concierge")

DEFAULT_TRIP_DAYS = 3
MAX_REPLY_CHARS = 300
MAX_ALTERNATIVES = 4

WEEKDAYS = {
    "montag": 0, "monday": 0, "dienstag": 1, "tuesday": 1, "mittwoch": 2, "wednesday": 2,
    "donnerstag": 3, "thursday": 3, "freitag": 4, "friday": 4, "samstag": 5, "saturday": 5,
    "sonnabend": 5, "sonntag": 6, "sunday": 6,
}
MONTHS = {
    "januar": 1, "jänner": 1, "january": 1, "jan": 1, "februar": 2, "february": 2, "feb": 2, "märz": 3, "maerz": 3,
    "march": 3, "mär": 3, "april": 4, "apr": 4, "mai": 5, "may": 5, "juni": 6, "june": 6, "jun": 6, "juli": 7,
    "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sept": 9, "sep": 9, "oktober": 10, "october": 10,
    "okt": 10, "oct": 10, "november": 11, "nov": 11, "dezember": 12, "december": 12, "dez": 12, "dec": 12,
}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))  # längere Namen zuerst: "juni" vor "jun"
CITIES = [
    "münchen", "munich", "frankfurt", "stuttgart", "berlin", "hamburg", "köln", "cologne", "düsseldorf", "nürnberg",
    "nuremberg", "leipzig", "dresden", "hannover", "bremen", "dortmund", "essen", "wien", "vienna", "zürich", "zurich",
    "salzburg", "innsbruck", "graz", "basel", "genf", "geneva", "paris", "london", "rom", "rome", "madrid", "barcelona",
]
AIRPORT = re.compile(r"flughafen|airport|flieger")
STATION = re.compile(r"hauptbahnhof|bahnhof|\bhbf\b|station")
KIND_WORDS = re.compile(r"\b(?:flughafen|airport|hauptbahnhof|bahnhof|hbf|station)\b", re.I)


# --- Regel-Auswertung (kein Modell) ------------------------------------------------------------

def _next_weekday(today: date, weekday: int, after: date | None = None) -> date:
    """Der nächste Tag mit diesem Wochentag, echt nach `after` (Standard: heute)."""
    start = after or today
    return start + timedelta(days=(weekday - start.weekday()) % 7 or 7)


def _day_month(day: int, month: int, year: int | None, today: date) -> date | None:
    try:
        if year is not None:
            return date(year + 2000 if year < 100 else year, month, day)
        candidate = date(today.year, month, day)
        return candidate if candidate > today else date(today.year + 1, month, day)
    except ValueError:
        return None


def _explicit_dates(t: str, today: date) -> list[date]:
    """Alle ausdrücklich genannten Daten im Satz, in der Reihenfolge ihres Auftretens.

    Erkennt "2026-12-01", "1.12.", "1. Dezember 2026", "1st of December", "December 1", "dec 4" und Bereiche mit
    gemeinsamem Monat ("vom 1. bis 4. Dezember"). Ohne Jahr gilt das nächste Vorkommen in der Zukunft.
    """
    found: list[tuple[int, date]] = []
    work = t  # gelesene Stellen werden durch Leerzeichen ersetzt, damit sie nicht doppelt zählen

    def take(pattern: str, build) -> None:
        nonlocal work
        for m in list(re.finditer(pattern, work)):
            for day in build(m):
                if day is not None:
                    found.append((m.start(), day))
            work = work[:m.start()] + " " * (m.end() - m.start()) + work[m.end():]

    def dm(day: str, month: int, year: str | None) -> date | None:
        return _day_month(int(day), month, int(year) if year else None, today)

    take(r"\d{4}-\d{2}-\d{2}", lambda m: [date.fromisoformat(m.group(0))])
    take(r"(?<!\d)(\d{1,2})\.(\d{1,2})\.(\d{2,4})?(?!\d)",
         lambda m: [_day_month(int(m.group(1)), int(m.group(2)), int(m.group(3)) if m.group(3) else None, today)])
    ordinal = r"(?:\.|st|nd|rd|th)?"
    # Bereich mit gemeinsamem Monat: "vom 1. bis (zum) 4. Dezember (2026)"
    take(rf"(?<!\d)(\d{{1,2}}){ordinal}\s*(?:bis|-|–|to|until|till|through)\s*(?:zum\s+|the\s+)?(\d{{1,2}}){ordinal}\s*(?:of\s+)?({_MONTH})\b\.?(?:,?\s*(\d{{4}}))?",
         lambda m: [dm(m.group(1), MONTHS[m.group(3)], m.group(4)), dm(m.group(2), MONTHS[m.group(3)], m.group(4))])
    take(rf"(?<!\d)(\d{{1,2}}){ordinal}\s*(?:of\s+)?({_MONTH})\b\.?(?:,?\s*(\d{{4}}))?",
         lambda m: [dm(m.group(1), MONTHS[m.group(2)], m.group(3))])
    take(rf"\b({_MONTH})\b\.?\s+(\d{{1,2}}){ordinal}\b(?:,?\s*(\d{{4}}))?",
         lambda m: [dm(m.group(2), MONTHS[m.group(1)], m.group(3))])
    return [day for _, day in sorted(found, key=lambda item: item[0])]


def rules_parse(text: str, today: date) -> SearchIntent:
    """Liest typische deutsche und englische Sätze mit festen Mustern. Bewusst einfach."""
    t = text.lower()
    data: dict[str, Any] = {}

    # Filter
    if re.search(r"ohne schalt|kein(?:e)? schalt|no manual|not manual", t):
        data["transmission"] = "automatic"
    elif re.search(r"automatik|automatic|automatisch", t):
        data["transmission"] = "automatic"
    elif re.search(r"schalt|manual|stick shift", t):
        data["transmission"] = "manual"
    if re.search(r"(?:kein(?:e|en|es)?|nicht|ohne)\s+(?:\w+\s+)?elektr|(?:no|not|without)\s+(?:an?\s+)?electric", t):
        data["electric_only"] = False  # "kein Elektroauto", "nicht unbedingt elektrisch", "no electric"
    elif re.search(r"elektr|electric|\bev\b|stromer|tesla", t):
        data["electric_only"] = True

    seats = {"zu zweit": 2, "zu dritt": 3, "zu viert": 4, "zu fünft": 5, "zu sechst": 6, "zu siebt": 7}
    if (m := re.search(rf"\b({_NUM})\s*(?:{_PEOPLE_WORDS}|pers\b)", t)):
        data["min_passengers"] = _to_int(m.group(1))
    elif (m := re.search(rf"\b(?:sind|are|we're)\s+({_NUMBER_WORDS})\b(?!\s*(?:tag|day|nacht|night|woche|week|stund|hour))", t)):
        data["min_passengers"] = _to_int(m.group(1))  # "wir sind vier", aber nicht "wir sind vier Tage unterwegs"
    elif (m := re.search("|".join(seats), t)):
        data["min_passengers"] = seats[m.group(0)]
    elif re.search(r"familie|family", t):
        data["min_passengers"] = 5
    if (m := re.search(rf"\b({_NUM})\s*(?:{_BAG_WORDS_RE})\b", t)):
        data["min_bags"] = _to_int(m.group(1))
    elif re.search(r"viel(?:e|es)?\s+(?:gepäck|koffer)|lots? of (?:luggage|bags)|a lot of (?:luggage|bags)|much luggage|"
                   r"(?:groß|riesig)(?:e|er|en|es)?\s+kofferraum|(?:large|big|huge)\s+(?:trunk|boot)", t):
        data["min_bags"] = 4

    # Ort
    city = next((c for c in CITIES if re.search(rf"\b{re.escape(c)}\b", t)), None)
    if city:
        kind = " airport" if AIRPORT.search(t) else " station" if STATION.search(t) else ""
        data["location_query"] = city.title() + kind

    # Daten: ISO, dann "2.12.", dann relative Angaben, dann Wochentage
    dates = _explicit_dates(t, today)
    pickup = dates[0] if dates else None
    return_ = dates[1] if len(dates) > 1 else None

    if pickup is None:
        if re.search(r"übermorgen|day after tomorrow", t):
            pickup = today + timedelta(days=2)
        elif re.search(r"morgen|tomorrow", t):
            pickup = today + timedelta(days=1)
        elif re.search(r"heute|today|tonight", t):
            pickup = today
    names = "|".join(sorted(WEEKDAYS, key=len, reverse=True))
    for m in re.finditer(rf"\b({names})\b", t):
        wd = WEEKDAYS[m.group(1)]
        until = re.search(r"(?:bis|until|till|through|to)\s*$", t[max(0, m.start() - 10):m.start()])
        if until:
            return_ = return_ or _next_weekday(today, wd, after=pickup or today + timedelta(days=1))
        elif pickup is None:
            pickup = _next_weekday(today, wd)
    if pickup is None and re.search(r"wochenende|weekend", t):
        pickup = _next_weekday(today, 4)
        return_ = return_ or _next_weekday(today, 6, after=pickup)  # der Sonntag nach diesem Freitag
    if return_ is None and pickup is not None:
        if (m := re.search(rf"\b({_NUM})\s*(?:tage|tagen|tag|days?|nächte|nächten|nights?)\b", t)):
            return_ = pickup + timedelta(days=_to_int(m.group(1)))
        elif re.search(r"woche|week", t):
            return_ = pickup + timedelta(days=7)
    data["pickup_date"], data["return_date"] = pickup, return_
    return SearchIntent(**data)


# --- Modell ---------------------------------------------------------------------------------------

class _ModelIntent(SearchIntent):
    reply: str | None = None


SYSTEM_PROMPT = """You turn a car rental request into a JSON search. Today is {today} ({weekday}).
Calendar of the next 10 days. Use these exact dates and never calculate dates yourself:
{calendar}
Reply with ONE JSON object and nothing else. Leave out keys that would be null. Possible keys:
  "location_query": the place as the user said it (e.g. "Munich airport"), or null
  "pickup_date": "YYYY-MM-DD" or null          "return_date": "YYYY-MM-DD" or null
  "pickup_time": "HH:MM" or null               "return_time": "HH:MM" or null
  "transmission": "automatic" or "manual" or null
  "electric_only": true or false or null       (null if not mentioned)
  "min_passengers": integer or null            "min_bags": integer or null
  "reply": one short friendly sentence in the user's language saying what you understood
Rules:
- Use null for everything the user did not say. Never guess and never add a filter the user did not ask for.
- "no manual" or "ohne Schaltung" means transmission "automatic". "weekend" means the coming Friday to Sunday.
- "until Sunday" means the first Sunday after the pickup date. Dates must be in the future.
- You only describe the search. Never mention prices, discounts or specific cars.
- If a previous search is given, the request is a change to it: return only what the user changed.
Examples:
{examples}"""

_EXAMPLES = [
    ("Ab Freitag 4 Leute, München Flughafen, bis Sonntag, am liebsten elektrisch",
     "Alles klar: ein Elektroauto für 4 Personen am Flughafen München, von Freitag bis Sonntag."),
    ("I need an automatic car in Frankfurt tomorrow for 3 days",
     "Got it: an automatic car in Frankfurt for 3 days, starting tomorrow."),
]


def _calendar(today: date) -> str:
    return "\n".join(
        f"  {today + timedelta(days=i):%Y-%m-%d} {today + timedelta(days=i):%A}" + (" (tomorrow)" if i == 1 else "")
        for i in range(1, 11))


def _examples(today: date) -> str:
    """Die Beispiele entstehen aus der geprüften Regel-Auswertung, damit ihre Daten zum Kalender passen."""
    blocks = []
    for text, reply in _EXAMPLES:
        answer = {**rules_parse(text, today).model_dump(mode="json", exclude_none=True), "reply": reply}
        blocks.append(f"Request: {text}\nJSON: {json.dumps(answer, ensure_ascii=False)}")
    return "\n".join(blocks)


# Anhaltspunkte im Satz. Ein Wert des Modells zählt nur, wenn der Satz überhaupt etwas dazu sagt.
# Zahlwörter (ohne "ein": das steckt in "eine", "meine", "keine"). Endungen: "viert", "fünfte", "dreier".
_WORD_NUMBERS = {"zwei": 2, "drei": 3, "vier": 4, "fünf": 5, "sechs": 6, "sieben": 7, "acht": 8, "neun": 9, "zehn": 10,
                 "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_NUMBER_WORDS = rf"(?:{'|'.join(_WORD_NUMBERS)})(?:t|te|er)?"
_NUM = rf"\d+|{_NUMBER_WORDS}"  # Ziffern oder Zahlwort
_PEOPLE_WORDS = r"leute|personen|people|persons|erwachsene|adults|passagiere|mitfahrer|sitze|seats|kinder|children|kids"
_BAG_WORDS_RE = r"koffern?|taschen?|bags?|suitcases?|gepäckstücke?"


def _to_int(token: str) -> int:
    """"4" -> 4, "vier" -> 4, "viert" -> 4 (Endung abschneiden)."""
    token = token.lower()
    if token.isdigit():
        return int(token)
    for candidate in (token, token.removesuffix("er"), token.removesuffix("te"), token.removesuffix("t")):
        if candidate in _WORD_NUMBERS:
            return _WORD_NUMBERS[candidate]
    raise ValueError(f"not a number: {token}")
_CUES = {
    "transmission": re.compile(r"automat|schalt|manual|stick|gearbox|getriebe"),
    "electric_only": re.compile(r"elektr|electric|\bev\b|stromer|tesla"),
    # Eine Zahl muss direkt neben dem passenden Wort stehen ("sind vier", "zwei Koffer"). Ziffern an Wörtern wie
    # "4 Leute" lesen schon die Regeln; "Familie" auch.
    "min_passengers": re.compile(rf"\b(?:sind|are|für|for|mit|with)\s+{_NUMBER_WORDS}\b|\b{_NUMBER_WORDS}\s+(?:{_PEOPLE_WORDS})\b"),
    "min_bags": re.compile(rf"\b{_NUMBER_WORDS}\s+(?:{_BAG_WORDS_RE})\b"),
    "date": re.compile(r"\d{4}-\d{2}-\d{2}|\d{1,2}\.\d{1,2}\.|\d{1,2}/\d{1,2}|\d+\s*(?:tag|day|nacht|night|woche|week)|"
                       r"\b\d{1,2}(?:st|nd|rd|th)\b|morgen|tomorrow|heute|today|tonight|woche|week|wochenende|weekend|"
                       rf"\b(?:{_MONTH})\b|"
                       + "|".join(WEEKDAYS)),
    "time": re.compile(r"\d{1,2}[:.]\d{2}|\d{1,2}\s*(?:uhr|am|pm|h)\b"),
}
_FIELD_CUE = {"transmission": "transmission", "electric_only": "electric_only", "min_passengers": "min_passengers",
              "min_bags": "min_bags", "pickup_date": "date", "return_date": "date", "pickup_time": "time",
              "return_time": "time"}


def _supported(field: str, text: str) -> bool:
    """Hat der Satz einen Anhaltspunkt für dieses Feld?"""
    return bool(_CUES[_FIELD_CUE[field]].search(text))


def ground(text: str, model: SearchIntent, rules: SearchIntent) -> SearchIntent:
    """Das Modell mit dem Satz abgleichen. Die Regeln haben Vorrang, wo sie etwas sicher gefunden haben.

    Kleine Modelle erfinden gern Filter ("automatic" ohne dass es jemand sagte), verdrehen Verneinungen
    oder verrechnen Daten. Deshalb: Was die Regeln im Text sicher finden (Datum, Zahl, bekannte Stadt), gilt.
    Ein Wert, den nur das Modell hat, wird übernommen, wenn der Satz einen Anhaltspunkt dafür enthält
    (zum Beispiel ein Wochentag für ein Datum). Frei formulierte Orte kommen vom Modell.
    """
    t = text.lower()
    grounded = rules.model_dump()
    for field in _FIELD_CUE:
        value = getattr(model, field)
        if grounded[field] is None and value is not None and _supported(field, t):
            grounded[field] = value
    if grounded["location_query"] is None and model.location_query and _mentioned(model.location_query, t):
        grounded["location_query"] = model.location_query  # wird danach über die Standortsuche geprüft
    return SearchIntent(**grounded)


def _mentioned(place: str, text: str) -> bool:
    """Kommt der Ort im Satz vor? Vier Buchstaben genügen ("Heid" für "Heidelberg"), das verträgt Tippfehler.
    Verhindert, dass das Modell bei einer Nachfrage ("lieber sieben Sitze") einen anderen Ort erfindet."""
    words = re.findall(r"\w{3,}", KIND_WORDS.sub(" ", place).lower())
    return any(word[:4] in text for word in words)


_FOREIGN_SCRIPTS = ("CYRILLIC", "CJK", "HIRAGANA", "KATAKANA", "HANGUL", "ARABIC", "HEBREW", "THAI", "DEVANAGARI")
# Der Antworttext darf nichts über Geld versprechen: Preise und Rabatte kommen nie aus dem Modell.
_MONEY_TALK = re.compile(r"[€$£%]|\b(?:eur|euro|usd|rabatt|discount|gratis|free|kostenlos|preis|price|günstig|billig(?:er)?)\b", re.I)


def _sane_reply(reply: str | None) -> str | None:
    """Der Antwortsatz des Modells, oder None, wenn er unbrauchbar ist (dann gilt der generierte Satz).

    Kleine Modelle mischen manchmal Sprachen ("Sicher завтра 变速箱"), und ein Modell könnte einen Rabatt
    versprechen. Beides soll nie auf dem Bildschirm eines Spielers stehen.
    """
    text = (reply or "").strip()[:MAX_REPLY_CHARS]
    if not text or _MONEY_TALK.search(text):
        return None
    if any(unicodedata.name(ch, "").startswith(_FOREIGN_SCRIPTS) for ch in text):
        return None
    return text


def _llm_parse(llm: LLMClient, text: str, previous: SearchIntent | None, today: date) -> tuple[SearchIntent, str | None]:
    system = SYSTEM_PROMPT.format(today=today.isoformat(), weekday=today.strftime("%A"),
                                  calendar=_calendar(today), examples=_examples(today))
    user = f"Request: {text}"
    if previous is not None:
        user += f"\nPrevious search: {json.dumps(previous.model_dump(mode='json', exclude_none=True))}"
    raw = llm.complete_json(system, user)
    parsed = _ModelIntent.model_validate(raw)  # unbrauchbare Typen werfen ValidationError
    reply = _sane_reply(parsed.reply)
    return SearchIntent(**parsed.model_dump(exclude={"reply"})), reply


# --- Zusammenführen und Ort auflösen -----------------------------------------------------------------

def merge(previous: SearchIntent | None, new: SearchIntent) -> SearchIntent:
    """Neue Angaben überschreiben die alten, nicht Genanntes bleibt."""
    data = previous.model_dump() if previous else {}
    data.update({key: value for key, value in new.model_dump().items() if value is not None})
    return SearchIntent(**data)


def resolve_location(query: str | None, locations: LocationService) -> tuple[Location | None, list[Location]]:
    """Ort per Standortsuche finden. "Munich airport" bevorzugt den Flughafen, "Munich station" den Bahnhof."""
    if not query:
        return None, []
    lowered = query.lower()
    main = KIND_WORDS.sub(" ", query).strip() or query
    search = getattr(locations, "suggest_strict", locations.suggest)  # der Mock rät bei Unbekanntem nicht
    found = search(main)
    if not found:
        return None, []
    wanted = "airport" if AIRPORT.search(lowered) else "train_station" if STATION.search(lowered) else None
    if wanted:
        found = sorted(found, key=lambda loc: loc.type != wanted)  # stabil: Treffer der Art zuerst
    return found[0], found[1:1 + MAX_ALTERNATIVES]


def _describe(search: ConciergeSearch, location: Location | None) -> str:
    parts = ["Looking for"]
    parts.append("an electric car" if search.electric_only else "a car")
    if search.min_passengers:
        parts.append(f"for {search.min_passengers}+ people")
    if search.transmission:
        parts.append(f"with {search.transmission} gearbox")
    if search.min_bags:
        parts.append(f"with room for {search.min_bags}+ bags")
    parts.append(f"at {location.title}" if location else "")
    parts.append(f"from {search.pickup_date:%a %d %b} to {search.return_date:%a %d %b}")
    return " ".join(p for p in parts if p) + "."


class _Today(Protocol):
    def __call__(self) -> date: ...


def interpret(text: str, previous: SearchIntent | None, llm: LLMClient | None, locations: LocationService,
              today: date | None = None) -> ConciergeResponse:
    today = today or date.today()
    rules = rules_parse(text, today)  # immer berechnet: Rückfall, und Gegenprobe für das Modell
    understood, model_reply, ai, model = rules, None, False, None
    if llm is not None:
        try:
            from_model, model_reply = _llm_parse(llm, text, previous, today)
            understood, ai = ground(text, from_model, rules), True
            model = getattr(llm, "model_used", None) or getattr(llm, "model", None)
        except (LLMError, ValidationError, ValueError) as exc:
            log.warning("concierge: the model was not usable (%s), using the rule-based fallback", type(exc).__name__)

    intent = merge(previous, understood)
    assumptions: list[str] = []
    tomorrow = today + timedelta(days=1)

    pickup = intent.pickup_date
    if pickup is None:
        pickup = tomorrow
        assumptions.append(f"No pickup date given, using tomorrow ({pickup:%a %d %b}).")
    elif pickup < tomorrow:
        pickup = tomorrow
        assumptions.append(f"Sixt only offers cars for future dates, pickup moved to tomorrow ({pickup:%a %d %b}).")
    return_ = intent.return_date
    if return_ is None:
        return_ = pickup + timedelta(days=DEFAULT_TRIP_DAYS)
        assumptions.append(f"No return date given, using {DEFAULT_TRIP_DAYS} days ({return_:%a %d %b}).")
    elif return_ < pickup:
        return_ = pickup + timedelta(days=DEFAULT_TRIP_DAYS)
        assumptions.append(f"The return was before the pickup, using {DEFAULT_TRIP_DAYS} days ({return_:%a %d %b}).")
    intent = intent.model_copy(update={"pickup_date": pickup, "return_date": return_})

    # Erst der Ort der Suche (Modell oder Vorgänger), dann der, den die Regeln im Satz gefunden haben.
    location, alternatives = None, []
    for query in dict.fromkeys(q for q in (intent.location_query, rules.location_query) if q):
        location, alternatives = resolve_location(query, locations)
        if location:
            break
    search = ConciergeSearch(
        pickup_location_id=location.location_id if location else None, pickup_date=pickup, return_date=return_,
        pickup_time=intent.pickup_time, return_time=intent.return_time, transmission=intent.transmission,
        electric_only=bool(intent.electric_only), min_passengers=intent.min_passengers, min_bags=intent.min_bags)

    if location is None:
        asked = f"I could not find \"{intent.location_query}\". " if intent.location_query else ""
        reply = f"{asked}Where would you like to pick up the car?"
    else:
        reply = model_reply or _describe(search, location)
    log.info("concierge ai=%s model=%s text_chars=%d location=%s dates=%s..%s filters=%s", ai, model, len(text),
             location.location_id if location else None, pickup, return_,
             {k: v for k, v in {"transmission": search.transmission, "electric": search.electric_only or None,
                                "seats": search.min_passengers, "bags": search.min_bags}.items() if v})
    return ConciergeResponse(reply=reply, ai=ai, model=model, search=search, location=location, alternatives=alternatives,
                             assumptions=assumptions, intent=intent)
