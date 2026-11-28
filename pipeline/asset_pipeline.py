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

from PIL import Image, ImageDraw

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
    alpha_mask: str | None = None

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


def _apply_alpha_mask(path: Path, mask_name: str | None) -> None:
    """Apply asset-specific transparency after generation.

    Image models sometimes render a checkerboard to depict transparency. For
    the isolated circular spin button, an explicit geometric alpha mask is
    more reliable than trying to infer the checkerboard pixels.
    """
    if mask_name == "window":
        _strip_checkerboard(path)
        _cut_window(path)
        return
    if mask_name != "circle":
        return
    image = Image.open(path).convert("RGBA")
    width, height = image.size
    diameter = min(width, height) - 8
    left = (width - diameter) // 2
    top = (height - diameter) // 2
    alpha = Image.new("L", image.size, 0)
    ImageDraw.Draw(alpha).ellipse((left, top, left + diameter, top + diameter), fill=255)
    image.putalpha(alpha)
    image.save(path, optimize=True)


def _strip_checkerboard(path: Path) -> None:
    """Make the fake checkerboard 'transparency' around an object transparent.

    Flood-fills inwards from the image border across bright, neutral (grey/white)
    pixels; the object's dark outline stops the fill.
    """
    from collections import deque

    image = Image.open(path).convert("RGBA")
    width, height = image.size
    px = image.load()

    def is_bg(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        return a > 0 and min(r, g, b) > 205 and max(r, g, b) - min(r, g, b) < 14

    queue = deque()
    seen = set()
    for x in range(width):
        queue.extend([(x, 0), (x, height - 1)])
    for y in range(height):
        queue.extend([(0, y), (width - 1, y)])
    while queue:
        x, y = queue.popleft()
        if (x, y) in seen or not (0 <= x < width and 0 <= y < height) or not is_bg(x, y):
            continue
        seen.add((x, y))
        px[x, y] = (0, 0, 0, 0)
        queue.extend([(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)])
    image.save(path, optimize=True)


def _cut_window(path: Path) -> None:
    """Make the flat white central window transparent and record its bounds.

    Flood-fills near-white pixels outward from the image centre, so white
    highlights elsewhere on the frame are left alone. Writes
    ``<name>.window.json`` with the window bounds as fractions of the image.
    """
    from collections import deque

    image = Image.open(path).convert("RGBA")
    width, height = image.size
    px = image.load()

    def is_white(x: int, y: int) -> bool:
        r, g, b, a = px[x, y]
        return a > 0 and r > 235 and g > 235 and b > 235

    start = (width // 2, height // 2)
    if not is_white(*start):
        raise RuntimeError("Centre of the frame is not white; window cutout failed")
    seen = {start}
    queue = deque([start])
    min_x = max_x = start[0]
    min_y = max_y = start[1]
    while queue:
        x, y = queue.popleft()
        px[x, y] = (0, 0, 0, 0)
        min_x, max_x, min_y, max_y = min(min_x, x), max(max_x, x), min(min_y, y), max(max_y, y)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in seen and is_white(nx, ny):
                seen.add((nx, ny))
                queue.append((nx, ny))
    image.save(path, optimize=True)
    bounds = {
        "image_size": [width, height],
        "left": min_x / width, "top": min_y / height,
        "right": (max_x + 1) / width, "bottom": (max_y + 1) / height,
    }
    path.with_suffix(".window.json").write_text(json.dumps(bounds, indent=2) + "\n", encoding="utf-8")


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
        _apply_alpha_mask(output, asset.alpha_mask)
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


def generate_pulled_lever_variant(source: str | Path, output: str | Path,
                                  region: tuple[int, int, int, int],
                                  prompt: str) -> Path:
    """Create a variant of ``source`` that differs only inside ``region``.

    The whole image is sent to the image-edit endpoint, but only the pixels in
    ``region`` (left, top, right, bottom) are pasted back onto the untouched
    original, so everything else stays pixel-identical.
    """
    import base64
    import os
    import tempfile

    import requests

    source, output = Path(source), Path(output)
    api_key = os.environ.get("SIXT_IMAGE_API_KEY") or os.environ.get("SIXT_IMAGE_KEY")
    if not api_key:
        raise RuntimeError("Missing SIXT_IMAGE_API_KEY/SIXT_IMAGE_KEY")
    original = Image.open(source).convert("RGBA")
    # The edit endpoint returns an opaque image; flatten onto white first so the
    # model sees the same flat backdrop we strip afterwards.
    flat = Image.new("RGBA", original.size, (255, 255, 255, 255))
    flat.alpha_composite(original)
    with tempfile.TemporaryDirectory() as tmp:
        flat_path = Path(tmp) / "flat.png"
        flat.convert("RGB").save(flat_path)
        with flat_path.open("rb") as stream:
            response = requests.post(
                "https://llm.orange.sixt.com/v1/images/edits",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": ASSET_MODEL, "prompt": prompt,
                      "size": f"{original.width}x{original.height}"},
                files={"image": ("frame.png", stream, "image/png")},
                timeout=240,
            )
        response.raise_for_status()
        data = response.json()["data"][0]["b64_json"]
        edited_path = Path(tmp) / "edited.png"
        edited_path.write_bytes(base64.b64decode(data))
        _strip_checkerboard(edited_path)
        edited = Image.open(edited_path).convert("RGBA")
    if edited.size != original.size:
        edited = edited.resize(original.size, Image.LANCZOS)
    result = original.copy()
    result.paste(edited.crop(region), region[:2])
    output.parent.mkdir(parents=True, exist_ok=True)
    result.save(output, optimize=True)
    return output


def generate_edge_continuation(source: str | Path, output: str | Path, prompt: str,
                               size: tuple[int, int] = (1024, 1536),
                               strip_source_rows: int = 240,
                               blend_rows: int = 36) -> Path:
    """Generate a backdrop that continues the bottom edge of ``source`` downward.

    The source's bottom ``strip_source_rows`` rows are scaled to the canvas width and
    placed at the top of a canvas; the image-edit endpoint fills the rest. The original
    strip is then pasted back (feathered over ``blend_rows``), so the first rows are
    identical to the source.
    """
    import base64
    import os
    import tempfile

    import requests

    source, output = Path(source), Path(output)
    api_key = os.environ.get("SIXT_IMAGE_API_KEY") or os.environ.get("SIXT_IMAGE_KEY")
    if not api_key:
        raise RuntimeError("Missing SIXT_IMAGE_API_KEY/SIXT_IMAGE_KEY")
    width, height = size
    src = Image.open(source).convert("RGB")
    strip = src.crop((0, src.height - strip_source_rows, src.width, src.height))
    strip_h = round(strip.height * width / strip.width)
    strip = strip.resize((width, strip_h), Image.LANCZOS)

    canvas = Image.new("RGB", size, (15, 17, 56))
    canvas.paste(strip, (0, 0))
    with tempfile.TemporaryDirectory() as tmp:
        canvas_path = Path(tmp) / "canvas.png"
        canvas.save(canvas_path)
        with canvas_path.open("rb") as stream:
            response = requests.post(
                "https://llm.orange.sixt.com/v1/images/edits",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": ASSET_MODEL, "prompt": prompt, "size": f"{width}x{height}"},
                files={"image": ("canvas.png", stream, "image/png")},
                timeout=300,
            )
        response.raise_for_status()
        edited_path = Path(tmp) / "edited.png"
        edited_path.write_bytes(base64.b64decode(response.json()["data"][0]["b64_json"]))
        edited = Image.open(edited_path).convert("RGB")
    if edited.size != size:
        edited = edited.resize(size, Image.LANCZOS)

    # Paste the untouched strip back, feathering its last rows into the generated area.
    mask = Image.new("L", size, 0)
    solid = strip_h - blend_rows
    for y in range(strip_h):
        mask.paste(255 if y < solid else round(255 * (strip_h - y) / blend_rows), (0, y, width, y + 1))
    result = Image.composite(canvas, edited, mask)
    result = _soften_seam(result, strip_h)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.save(output, optimize=True)
    return output


def _soften_seam(image: Image.Image, strip_h: int, fade_rows: int = 280) -> Image.Image:
    """Ease the generated area in from the strip's own bottom colours.

    The model tends to start with brighter colour right under the strip. Blend the
    first ``fade_rows`` rows below the strip toward a horizontally blurred copy of the
    strip's last rows, with the weight smoothly falling to zero.
    """
    from PIL import ImageFilter

    width, height = image.size
    anchor_row = max(0, strip_h - 12)
    bridge = image.crop((0, anchor_row, width, strip_h)).resize((width, 1), Image.BOX)
    bridge = bridge.filter(ImageFilter.GaussianBlur(40)).resize((width, fade_rows))
    base = image.crop((0, strip_h, width, strip_h + fade_rows))
    weights = Image.new("L", (width, fade_rows))
    for y in range(fade_rows):
        t = y / (fade_rows - 1)
        weights.paste(round(255 * (1 - t * t * (3 - 2 * t))), (0, y, width, y + 1))
    image = image.copy()
    image.paste(Image.composite(bridge, base, weights), (0, strip_h))
    return image


def progressive_blur_bottom(image: Image.Image, region_fraction: float = 0.24,
                            sigmas: tuple[float, ...] = (0, 3, 8, 18, 34, 60)) -> Image.Image:
    """Blur the lower part of ``image`` with a strength that grows toward the bottom edge.

    Rows above the region are untouched; the last row is blurred with the largest sigma,
    so its colours are smooth enough to continue into a soft gradient without a seam.
    The bottom is edge-padded before blurring so the blur does not pull in darkness.
    """
    import numpy as np
    from PIL import ImageFilter

    rgb = image.convert("RGB")
    width, height = rgb.size
    pad = int(max(sigmas) * 3)
    padded = Image.new("RGB", (width, height + pad))
    padded.paste(rgb, (0, 0))
    padded.paste(rgb.crop((0, height - 1, width, height)).resize((width, pad)), (0, height))
    levels = [np.asarray((padded if s == 0 else padded.filter(ImageFilter.GaussianBlur(s))).crop((0, 0, width, height)),
                         dtype=np.float32) for s in sigmas]
    out = levels[0].copy()
    y0 = int(height * (1 - region_fraction))
    for y in range(y0, height):
        f = ((y - y0) / (height - 1 - y0)) ** 1.1 * (len(sigmas) - 1)
        lo = min(int(f), len(sigmas) - 2)
        t = f - lo
        out[y] = levels[lo][y] * (1 - t) + levels[lo + 1][y] * t
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"), "RGB")


def build_soft_header_and_patch_backdrop(header: str | Path, soft_out: str | Path,
                                         backdrop: str | Path, strip_source_rows: int = 240) -> None:
    """Write a progressively blurred header and make the backdrop's top strip match it."""
    header, soft_out, backdrop = Path(header), Path(soft_out), Path(backdrop)
    soft = progressive_blur_bottom(Image.open(header))
    soft.save(soft_out, optimize=True)

    bd = Image.open(backdrop).convert("RGB")
    strip = soft.crop((0, soft.height - strip_source_rows, soft.width, soft.height))
    strip_h = round(strip.height * bd.width / strip.width)
    bd.paste(strip.resize((bd.width, strip_h), Image.LANCZOS), (0, 0))
    _soften_seam(bd, strip_h).save(backdrop, optimize=True)


def generate_edit_variant(source: str | Path, output: str | Path, prompt: str,
                          size: str = "1536x1024") -> Path:
    """Create a new asset by editing ``source`` with the image-edit endpoint (source is left untouched)."""
    import base64
    import os

    import requests

    source, output = Path(source), Path(output)
    api_key = os.environ.get("SIXT_IMAGE_API_KEY") or os.environ.get("SIXT_IMAGE_KEY")
    if not api_key:
        raise RuntimeError("Missing SIXT_IMAGE_API_KEY/SIXT_IMAGE_KEY")
    with source.open("rb") as stream:
        response = requests.post(
            "https://llm.orange.sixt.com/v1/images/edits",
            headers={"Authorization": f"Bearer {api_key}"},
            data={"model": ASSET_MODEL, "prompt": prompt, "size": size},
            files={"image": (source.name, stream, "image/png")},
            timeout=300,
        )
    response.raise_for_status()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(base64.b64decode(response.json()["data"][0]["b64_json"]))
    return output
