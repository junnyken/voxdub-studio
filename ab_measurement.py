"""A/B measurement manifest: record real observations, never invent metrics."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def create_ab_manifest(output: str, variants: list[dict[str, Any]], *, campaign: str,
                       platform: str) -> dict[str, Any]:
    data = {
        "schema": "voxdub.ab-measurement.v1",
        "campaign": campaign,
        "platform": platform,
        "status": "awaiting_observations",
        "metrics": ["impressions", "views", "watch_time_s", "completion_rate", "ctr", "conversions"],
        "variants": [{
            "id": item["id"], "hook": item.get("hook", ""),
            "video_path": item.get("video_path", ""), "observations": None,
        } for item in variants],
        "notes": "Điền số liệu từ platform sau khi phát hành; không dùng số giả từ preview local.",
    }
    Path(output).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return data
