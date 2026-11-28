#!/usr/bin/env python3
"""Generate the SIXTSKIBIDI brand banner asset."""
from pathlib import Path

from pipeline.core import generate_prompt_image
from pipeline.prompts.nav_asset_library import BANNER_PROMPT


if __name__ == "__main__":
    output = Path("apps/web/public/assets/sixtskibidi-banner.png")
    print(f"Generating banner -> {output}")
    generate_prompt_image(BANNER_PROMPT, output, size="1536x1024")
    print(f"Saved {output}")
