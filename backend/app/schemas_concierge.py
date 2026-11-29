"""Vertrag der Concierge: aus einem Satz wird eine geprüfte Suche."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .schemas import TIME_PATTERN, Car, Location


class SearchIntent(BaseModel):
    """Was der Spieler will. Alles ist optional: was fehlt, wird ergänzt oder nachgefragt."""

    location_query: str | None = Field(None, description='der Ort, wie gesagt, z. B. "Munich airport"')
    pickup_date: date | None = None
    return_date: date | None = None
    pickup_time: str | None = Field(None, pattern=TIME_PATTERN)
    return_time: str | None = Field(None, pattern=TIME_PATTERN)
    transmission: Literal["automatic", "manual"] | None = None
    electric_only: bool | None = None
    min_passengers: int | None = Field(None, ge=1, le=12)
    min_bags: int | None = Field(None, ge=0, le=10)


class ConciergeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500, description='z. B. "Freitag vier Leute, München Flughafen"')
    previous: SearchIntent | None = Field(None, description="die aktuelle Suche: dann ist der Text eine Änderung daran")


class ConciergeSearch(BaseModel):
    """Die fertige Suche, genau die Parameter von GET /api/offers."""

    pickup_location_id: str | None  # None: der Ort fehlt oder wurde nicht gefunden
    pickup_date: date
    return_date: date
    pickup_time: str | None = None
    return_time: str | None = None
    transmission: Literal["automatic", "manual"] | None = None
    electric_only: bool = False
    min_passengers: int | None = None
    min_bags: int | None = None


class TicketRequest(BaseModel):
    """Ein Foto, Screenshot oder eine Buchungsbestätigung eines Flugs als Bild (Base64)."""

    image_base64: str = Field(min_length=100, max_length=9_000_000, description="der Bildinhalt, Base64-kodiert")
    mime_type: Literal["image/png", "image/jpeg", "image/webp"]
    purpose: Literal["arrival", "return"] = Field(
        "arrival", description="arrival: der Hinflug legt Ort und Abholzeit fest. return: der Rückflug legt die Rückgabe fest")
    previous: SearchIntent | None = Field(None, description="bei purpose=return: die bisherige Suche, die ergänzt wird")


class TicketSummary(BaseModel):
    """Was aus dem Ticket gelesen wurde und wie die Abholzeit daraus entstand."""

    flight_number: str | None = None
    arrival_airport: str
    arrival_date: date
    arrival_time: str  # Landezeit, HH:MM
    terminal: str | None = None
    pickup_time: str  # Landezeit plus Puffer fürs Gepäck, HH:MM
    buffer_minutes: int


class ReturnSummary(BaseModel):
    """Was aus dem Rückflug-Ticket gelesen wurde und wie die Rückgabezeit daraus entstand."""

    flight_number: str | None = None
    departure_airport: str | None = None
    departure_date: date
    departure_time: str  # Abflugzeit, HH:MM
    return_time: str  # Abflug minus Puffer (Auto zurückgeben, Weg zum Check-in), HH:MM
    buffer_minutes: int


class ConciergeResponse(BaseModel):
    reply: str  # ein bis zwei Sätze für den Spieler
    ai: bool  # True: ein Sprachmodell hat es verstanden. False: die Regel-Auswertung (keine KI).
    model: str | None = None  # welches Modell geantwortet hat (nur bei ai: true), zum Beispiel "gpt-4.1-mini"
    search: ConciergeSearch
    location: Location | None
    alternatives: list[Location]  # weitere Treffer zum Ort, zum Umentscheiden
    assumptions: list[str]  # was wir ergänzt haben, weil es fehlte
    intent: SearchIntent  # das Verstandene; für Nachfragen als `previous` zurückschicken
    ticket: TicketSummary | None = None  # nur wenn die Suche aus einem Flugticket entstand
    return_ticket: ReturnSummary | None = None  # nur wenn ein Rückflug-Ticket die Rückgabe gesetzt hat


# --- KI-Kurator: aus den echten Angeboten die passendsten wählen ---------------------------------------------

class CurateRequest(BaseModel):
    """Die aktuelle Suche (wie bei /api/offers) plus die Wünsche des Spielers in eigenen Worten."""

    pickup_location_id: str = Field(min_length=1)
    return_location_id: str | None = None
    pickup_date: date
    return_date: date
    pickup_time: str | None = Field(None, pattern=TIME_PATTERN)
    return_time: str | None = Field(None, pattern=TIME_PATTERN)
    transmission: Literal["automatic", "manual"] | None = None
    electric_only: bool = False
    min_passengers: int | None = Field(None, ge=1, le=12)
    min_bags: int | None = Field(None, ge=0, le=12)
    wish: str = Field(min_length=1, max_length=300, description='z. B. "mit Kindern, viel Gepäck, bequem"')


class CuratePick(BaseModel):
    car: Car
    reason: str | None  # ein Satz, warum das Auto zu den Wünschen passt; None, wenn die Prüfung ihn verworfen hat


class CurateResponse(BaseModel):
    ai: bool
    model: str | None = None
    picks: list[CuratePick]  # höchstens 3, nur Autos aus der Angebotsliste dieser Suche
    offer_matrix_id: str  # für CreateBooking, wie bei /api/slot
