"""Reusable clients and helpers for the Sixt pipeline."""
from __future__ import annotations

import base64
import os
from pathlib import Path
from typing import Any

import requests

MCP_URL = "https://hackatum26-mcp-stage.goorange.sixt.com/customer/mcp"
IMAGE_API_URL = "https://llm.orange.sixt.com/v1/images/generations"
ROOT = Path(__file__).resolve().parent.parent
PROMPT_PATH = ROOT / "pipeline" / "prompts" / "image_stylized_prompt.txt"


class MCPClient:
    def __init__(self, url: str = MCP_URL):
        self.url = url
        self.session = requests.Session()
        self.initialized = False

    def call(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        if not self.initialized:
            response = self.session.post(self.url, json={
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "sixt-pipeline", "version": "1.0"}},
            }, timeout=60)
            response.raise_for_status()
            self.initialized = True
        # MCP tools are invoked through the JSON-RPC tools/call method; the
        # tool name belongs in params rather than being used as the RPC method.
        response = self.session.post(self.url, json={
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": method, "arguments": params},
        }, headers={"Accept": "application/json, text/event-stream"}, timeout=60)
        response.raise_for_status()
        body = response.json()
        if body.get("error"):
            raise RuntimeError(f"MCP {method} failed: {body['error']}")
        result = body.get("result", {})
        # The server puts the machine-readable tool result in structuredContent.
        if result.get("structuredContent") is not None:
            return result["structuredContent"]
        # Keep compatibility with servers that only return a JSON text content.
        for item in result.get("content", []):
            if item.get("type") == "text":
                try:
                    return __import__("json").loads(item["text"])
                except (TypeError, ValueError):
                    break
        return result


def read_prompt(car_title: str, car_group: str, path: Path = PROMPT_PATH) -> str:
    return path.read_text(encoding="utf-8").format(car_title=car_title, car_group=car_group).strip()


def offer_price(offer: dict[str, Any]) -> float:
    return float(offer.get("price_total", {}).get("display_amount", {}).get("value", 0))


def generate_prompt_image(prompt: str, output_path: str | Path,
                          model: str = "gpt-image-2", size: str = "1024x1024") -> Path:
    """Generate one image from an already-rendered prompt template."""
    api_key = os.environ.get("SIXT_IMAGE_API_KEY") or os.environ.get("SIXT_IMAGE_KEY")
    if not api_key:
        raise RuntimeError("Missing SIXT_IMAGE_API_KEY/SIXT_IMAGE_KEY")
    response = requests.post(IMAGE_API_URL, headers={"Authorization": f"Bearer {api_key}"}, json={
        "model": model, "prompt": prompt, "n": 1, "size": size,
    }, timeout=180)
    response.raise_for_status()
    data = response.json().get("data", [{}])[0].get("b64_json")
    if not data:
        raise RuntimeError("Image API returned no b64_json image")
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(base64.b64decode(data))
    return path


def generate_image(car_title: str, car_group: str, output_path: str | Path, model: str = "gpt-image-2") -> Path:
    return generate_prompt_image(read_prompt(car_title, car_group), output_path, model=model,
                                 size="1536x1024")
