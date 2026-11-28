#!/usr/bin/env python3
"""CLI for the modular Sixt offer-to-stylized-image pipeline."""
from __future__ import annotations

import argparse
import json

from pipeline import run_pipeline


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pickup", help="Pickup location query")
    parser.add_argument("return_location", help="Return location query")
    parser.add_argument("date", help="Rental date (YYYY-MM-DD)")
    parser.add_argument("--pickup-time", default="10:00")
    parser.add_argument("--return-time", default="18:00")
    parser.add_argument("--output", default="output.png")
    args = parser.parse_args()
    result = run_pipeline(args.pickup, args.return_location, args.date,
                          args.pickup_time, args.return_time, args.output)
    offer = result["offer"]
    print(json.dumps({
        "offer_id": offer.get("offer_id"),
        "title": offer.get("title"),
        "group": offer.get("group_type"),
        "price": offer.get("price_total", {}).get("display_amount", {}),
        "image": result["image"],
    }, indent=2))


if __name__ == "__main__":
    main()
