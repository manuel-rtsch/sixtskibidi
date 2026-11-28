#!/usr/bin/env python3
"""Create spin-backdrop.png: a page backdrop continuing the bottom edge of spin-header.png."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.asset_pipeline import generate_edge_continuation
from pipeline.prompts.nav_asset_library import SPIN_BACKDROP_PROMPT

GAME = ROOT / "apps/web/public/assets/game"

if __name__ == "__main__":
    print(f"Wrote {generate_edge_continuation(GAME / 'spin-header.png', GAME / 'spin-backdrop.png', SPIN_BACKDROP_PROMPT)}")
