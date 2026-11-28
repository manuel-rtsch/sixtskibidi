#!/usr/bin/env python3
"""Create spin-header-v2.png from spin-header.png (new layout). Does not touch the original."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.asset_pipeline import generate_edit_variant
from pipeline.prompts.nav_asset_library import SPIN_HEADER_V2_PROMPT

GAME = ROOT / "apps/web/public/assets/game"

if __name__ == "__main__":
    print(f"Wrote {generate_edit_variant(GAME / 'spin-header.png', GAME / 'spin-header-v2.png', SPIN_HEADER_V2_PROMPT)}")
