# Sixt pipeline

The pipeline is split into stages:

- `core.py` — MCP client, prompt loading, offer pricing, and image API calls.
- `runner.py` — booking-offer orchestration.
- `asset_pipeline.py` — stable shared-brand + asset prompt generation with manifests.
- `prompts/` — editable branding and asset-specific prompt library.
- `cli.py` — thin command-line entry point.

## Booking pipeline

```bash
set -a; source .env; set +a
python3 -m pipeline.cli "Munich Flughafen" "Frankfurt Flughafen" 2026-11-29 \
  --pickup-time 10:00 --return-time 18:00 --output assets/pipeline-output.png
```

## Asset pipeline

`generate_assets()` always uses the fixed model `gpt-image-2`. It combines one shared
branding prompt with each asset brief, generates each file, and writes an adjacent
`manifest.json` containing the complete composed prompt, model, size, timestamp, and
SHA-256 checksum for every asset.

Generate the navigation set:

```bash
set -a; source .env; set +a
python3 tooling/generate_assets.py --asset all
```

Generated files and trace manifest:

```text
apps/web/public/assets/nav/*.png
apps/web/public/assets/nav/manifest.json
```

Generate one asset without losing the existing manifest records:

```bash
python3 tooling/generate_assets.py --asset lucky-spin
```
