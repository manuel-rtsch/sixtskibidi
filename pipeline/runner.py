"""Pipeline orchestration. Add future stages here without expanding the CLI."""
from __future__ import annotations

from typing import Any

from .core import MCPClient, generate_image, offer_price


def suggest_and_select(client: MCPClient, query: str, purpose: int) -> str:
    result = client.call("SuggestLocations", {"query": query})
    suggestions = result.get("suggestions", [])
    if not suggestions:
        raise RuntimeError(f"No locations found for {query!r}")
    # Demo pipeline chooses the first match; production UX should present all
    # matches and let the customer choose.
    location_id = suggestions[0]["location"]["location_id"]
    selected = client.call("SelectLocation", {
        "location_id": location_id, "location_purpose": purpose, "vehicle_type": 1,
    })
    selection_id = selected.get("location_selection_id")
    if not selection_id:
        raise RuntimeError(f"SelectLocation returned no selection id for {query!r}")
    return selection_id


def get_offers(client: MCPClient, pickup_id: str, return_id: str, date: str,
               pickup_time: str, return_time: str) -> dict[str, Any]:
    return client.call("GetOffers", {
        "pickup_location_selection_id": pickup_id,
        "return_location_selection_id": return_id,
        "pickup_date": date,
        "return_date": date,
        "pickup_time": pickup_time,
        "return_time": return_time,
        "language": "en",
        "show_most_expensive": True,
    })


def run_pipeline(pickup: str, return_location: str, date: str,
                 pickup_time: str = "10:00", return_time: str = "18:00",
                 output: str = "output.png") -> dict[str, Any]:
    """Run location lookup, offer selection, and image generation."""
    client = MCPClient()
    pickup_selection = suggest_and_select(client, pickup, 1)
    return_selection = suggest_and_select(client, return_location, 2)
    offer_response = get_offers(client, pickup_selection, return_selection, date, pickup_time, return_time)
    offers = offer_response.get("offers", [])
    if not offers:
        raise RuntimeError("No offers found")
    offer = max(offers, key=offer_price)
    image = generate_image(offer.get("title", "Car"), offer.get("group_type", "UNKNOWN"), output)
    return {"offer": offer, "image": str(image), "offer_matrix_id": offer_response.get("offer_matrix_id")}
