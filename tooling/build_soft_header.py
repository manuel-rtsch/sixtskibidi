#!/usr/bin/env python3
"""Make spin-header-soft.png (bottom progressively blurred) and patch spin-backdrop.png to match.

No image generation: pure post-processing of existing assets.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline.asset_pipeline import build_soft_header_and_patch_backdrop

GAME = ROOT / "apps/web/public/assets/game"

if __name__ == "__main__":
    build_soft_header_and_patch_backdrop(GAME / "spin-header.png", GAME / "spin-header-soft.png", GAME / "spin-backdrop.png")
    print("Wrote spin-header-soft.png and patched spin-backdrop.png")
