#!/usr/bin/env python3
"""Generate the five coherent mobile bottom-navigation icons."""
from __future__ import annotations

import argparse
from pathlib import Path

from pipeline.core import generate_prompt_image
from pipeline.prompts.nav_asset_library import ASSETS, prompt_for


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="apps/web/public/assets/nav")
    parser.add_argument("--model", default="gpt-image-2")
    parser.add_argument("--asset", choices=["all", *ASSETS], default="all")
    args = parser.parse_args()
    names = ASSETS if args.asset == "all" else {args.asset: ASSETS[args.asset]}
    output_dir = Path(args.output_dir)
    for name in names:
        output = output_dir / f"{name}.png"
        print(f"Generating {name} -> {output}")
        generate_prompt_image(prompt_for(name), output, model=args.model)
        print(f"Saved {output}")


if __name__ == "__main__":
    main()
