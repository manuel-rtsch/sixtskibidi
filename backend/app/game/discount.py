"""Spielbonus (Variante B): ein simulierter Nachlass nach einem Gewinn am Slot.

Ehrlich gesagt: Sixts API kennt keine Rabatte. Der Preis, den Sixt bestätigt (`total_price`), bleibt unverändert.
Der Bonus ist eine eigene, klar benannte Zeile in unserer Zusammenfassung und gilt als Gutschrift, die am Schalter
verrechnet würde. Dafür braucht ein echtes Produkt einen Gutschein- oder Promo-Mechanismus bei Sixt.

Regeln:
1. Die Höhe hängt nur von der Seltenheit des gewonnenen Autos ab (BONUS_PERCENT), nie von einem Sprachmodell.
2. Es gibt eine feste Obergrenze (MAX_BONUS), und der Bonus ist nie höher als der Preis des Autos.
3. Der Gewinn wird beim Spin vom Server signiert (HMAC-SHA256). Beim Buchen prüft der Server die Signatur, die Frist
   und das Auto. So kann sich niemand einen Bonus per Hand schicken oder auf ein anderes Auto übertragen.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass

from ..config import game_secret
from .rarity import Rarity

# Prozent vom Preis des gewonnenen Autos.
BONUS_PERCENT: dict[Rarity, int] = {Rarity.COMMON: 5, Rarity.RARE: 10, Rarity.EPIC: 20}
MAX_BONUS = 50.0  # in der Währung des Angebots; hartes Dach, egal wie teuer das Auto ist
VALID_MINUTES = 60  # so lange gilt ein Gewinn (passend zum Buchungsentwurf bei Sixt)


class InvalidProof(ValueError):
    """Der Gewinnnachweis ist gefälscht, abgelaufen oder gehört zu einem anderen Auto."""


@dataclass(frozen=True)
class GameBonus:
    offer_id: str
    rarity: str
    percent: int
    amount: float
    currency: str
    expires_at: int  # Unix-Zeit


def bonus_amount(rarity: Rarity, price: float) -> float:
    """Bonus in Währungseinheiten: Prozent vom Preis, gedeckelt, nie über dem Preis, auf Cent gerundet."""
    amount = price * BONUS_PERCENT[rarity] / 100
    return round(max(0.0, min(amount, MAX_BONUS, price)), 2)


def _mac(body: bytes) -> str:
    return hmac.new(game_secret().encode(), body, hashlib.sha256).hexdigest()


def sign_win(offer_id: str, rarity: Rarity, price: float, currency: str, now: float | None = None) -> tuple[GameBonus, str]:
    """Der Bonus zu einem Gewinn und der signierte Nachweis, den das Frontend beim Buchen mitschickt."""
    bonus = GameBonus(offer_id=offer_id, rarity=rarity.value, percent=BONUS_PERCENT[rarity],
                      amount=bonus_amount(rarity, price), currency=currency,
                      expires_at=int((now if now is not None else time.time()) + VALID_MINUTES * 60))
    body = json.dumps(bonus.__dict__, sort_keys=True).encode()
    return bonus, f"{base64.urlsafe_b64encode(body).decode()}.{_mac(body)}"


def verify(proof: str, offer_id: str, now: float | None = None) -> GameBonus:
    """Prüft Signatur, Frist und Auto. Wirft InvalidProof mit einer Meldung für den Spieler."""
    try:
        encoded, mac = proof.rsplit(".", 1)
        body = base64.urlsafe_b64decode(encoded.encode())
        bonus = GameBonus(**json.loads(body))
    except Exception as exc:  # kaputter Text, falsche Felder: alles dasselbe für den Spieler
        raise InvalidProof("The game bonus is not valid") from exc
    if not hmac.compare_digest(mac, _mac(body)):
        raise InvalidProof("The game bonus is not valid")
    if (now if now is not None else time.time()) > bonus.expires_at:
        raise InvalidProof("The game bonus has expired. Spin again to win a new one")
    if bonus.offer_id != offer_id:
        raise InvalidProof("The game bonus belongs to a different car")
    return bonus
