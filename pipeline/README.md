# Sixt pipeline

The pipeline is intentionally split into stages:

- `core.py` — MCP client, prompt loading, offer pricing, and image generation.
- `runner.py` — orchestration and stage boundaries.
- `prompts/image_stylized_prompt.txt` — editable image prompt template.
- `../sixt_pipeline.py` — thin command-line entry point.

Add future stages in `runner.py` or separate modules (for example, booking configuration) and keep API details in `core.py`.

## Run

```bash
set -a; source .env; set +a
python3 sixt_pipeline.py "Munich Flughafen" "Frankfurt Flughafen" 2026-11-29 \
  --pickup-time 10:00 --return-time 18:00 --output assets/pipeline-output.png
```

The image prompt accepts `{car_title}` and `{car_group}` placeholders.
