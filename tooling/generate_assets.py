#!/usr/bin/env python3
"""Generate any registered SIXTSKIBIDI image assets.

All assets use pipeline.asset_pipeline, the fixed model, and a trace manifest.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Allow execution directly as `python3 tooling/generate_assets.py`.
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.asset_pipeline import AssetSpec, generate_assets
from pipeline.prompts.nav_asset_library import ASSETS, BANNER_PROMPT, CAR_ASSETS, CAR_RARITY_ASSETS, GAME_ASSETS, STYLE

REGISTRY = {
    **{name: ("nav", prompt, "1024x1024") for name, prompt in ASSETS.items()},
    **{name: ("game", prompt, "1024x1024") for name, prompt in GAME_ASSETS.items()},
    **{name: ("cars/orange", prompt, "1024x1024") for name, prompt in CAR_ASSETS.items()},
    **{name: ("cars/rarity", prompt, "1024x1024") for name, prompt in CAR_RARITY_ASSETS.items()},
    "sixtskibidi-banner": ("brand", "Transparent-background brand banner asset.", "1536x1024"),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset", choices=["all", *REGISTRY], default="all")
    parser.add_argument("--output-root", default="apps/web/public/assets")
    args = parser.parse_args()
    selected = REGISTRY if args.asset == "all" else {args.asset: REGISTRY[args.asset]}
    by_dir = {}
    for name, (directory, prompt, size) in selected.items():
        by_dir.setdefault(directory, []).append(AssetSpec(name=name, prompt=prompt, size=size,
                                                           output_name=f"{name}.png"))
    for directory, specs in by_dir.items():
        branding = BANNER_PROMPT if directory == "brand" else STYLE
        manifest = generate_assets(branding, specs, Path(args.output_root) / directory)
        print(f"Manifest written to {manifest}")


if __name__ == "__main__":
    main()
