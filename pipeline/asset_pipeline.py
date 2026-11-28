"""Stable, traceable image-asset generation pipeline.

Every asset is generated with one fixed model and records the exact composed
prompt, model, size, and output checksum in a manifest beside the assets.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .core import generate_prompt_image

ASSET_MODEL = "gpt-image-2"
DEFAULT_SIZE = "1024x1024"
MANIFEST_NAME = "manifest.json"


@dataclass(frozen=True)
class AssetSpec:
    """One asset-specific prompt layered onto the shared brand prompt."""

    name: str
    prompt: str
    size: str = DEFAULT_SIZE
    output_name: str | None = None

    @property
    def filename(self) -> str:
        return self.output_name or f"{self.name}.png"


def compose_prompt(branding_prompt: str, asset_prompt: str) -> str:
    """Compose prompts in a stable, inspectable order."""
    return f"{branding_prompt.strip()}\n\nASSET-SPECIFIC BRIEF:\n{asset_prompt.strip()}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def generate_assets(branding_prompt: str, assets: Iterable[AssetSpec],
                    output_dir: str | Path, manifest_path: str | Path | None = None) -> Path:
    """Generate assets with the fixed model and write an auditable manifest."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest = Path(manifest_path) if manifest_path else output_dir / MANIFEST_NAME
    records = []

    for asset in assets:
        prompt = compose_prompt(branding_prompt, asset.prompt)
        output = output_dir / asset.filename
        generate_prompt_image(prompt, output, model=ASSET_MODEL, size=asset.size)
        records.append({
            "name": asset.name,
            "file": str(output),
            "prompt": prompt,
            "model": ASSET_MODEL,
            "size": asset.size,
            "sha256": _sha256(output),
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        })

    manifest.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pipeline": "sixtskibidi-asset-pipeline",
        "model": ASSET_MODEL,
        "assets": records,
    }
    # Keep previous entries when generating a single asset into an existing
    # directory, while replacing records for files regenerated in this run.
    if manifest.exists():
        try:
            previous = json.loads(manifest.read_text(encoding="utf-8"))
            old = {item["name"]: item for item in previous.get("assets", [])}
            old.update({item["name"]: item for item in records})
            payload["assets"] = list(old.values())
        except (OSError, json.JSONDecodeError, KeyError, TypeError):
            pass
    manifest.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return manifest
