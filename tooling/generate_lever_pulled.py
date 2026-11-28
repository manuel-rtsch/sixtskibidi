#!/usr/bin/env python3
"""Create slot-machine-frame-pulled.png from slot-machine-frame.png (lever pulled down).

Uses the image-edit endpoint, then pastes back only the lever region so the rest
of the asset stays pixel-identical to the original frame.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.asset_pipeline import generate_pulled_lever_variant
from pipeline.prompts.nav_asset_library import LEVER_PULLED_PROMPT, LEVER_REGION

GAME = ROOT / "apps/web/public/assets/game"

if __name__ == "__main__":
    out = generate_pulled_lever_variant(GAME / "slot-machine-frame.png",
                                        GAME / "slot-machine-frame-pulled.png",
                                        LEVER_REGION, LEVER_PULLED_PROMPT)
    print(f"Wrote {out}")
