"""Prüfungen, die mehrere Endpunkte teilen."""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException


def check_period(pickup_date: date, return_date: date,
                 pickup_time: str | None, return_time: str | None) -> None:
    """Rückgabe nicht vor der Abholung; am selben Tag muss die Rückgabezeit später liegen."""
    if return_date < pickup_date:
        raise HTTPException(status_code=422, detail="return_date must not be before pickup_date")
    if (return_date == pickup_date and pickup_time and return_time
            and return_time <= pickup_time):  # "HH:MM" lässt sich als Text vergleichen
        raise HTTPException(status_code=422, detail="return_time must be after pickup_time")
