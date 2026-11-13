"""Build a renderable Mắt Bão storyboard using approved demo-video clips."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_demo_storyboard(brief: dict[str, Any], source_video: str, clips: dict[str, Any],
                          short_script: dict[str, Any]) -> dict[str, Any]:
    by_role = {clip["role"]: clip for clip in clips["clips"]}
    scenes = []
    for line in short_script["lines"]:
        role = line["role"]
        clip = by_role.get(role) or by_role.get("solution")
        scenes.append({
            "scene_id": f"scene_{len(scenes)+1:03d}",
            "role": role,
            "duration_s": line["duration_s"],
            "voiceover": line["text"],
            "source_video": source_video,
            "clip_start_s": clip["start_s"] if clip else None,
            "clip_end_s": clip["end_s"] if clip else None,
            "asset_approved": True,
            "source_assets_required": True,
        })
    return {
        "schema": "voxdub.mata-bao-demo-storyboard.v1",
        "status": "ready_for_review",
        "requires_human_review": True,
        "source_video_allowed": True,
        "source_assets_used": True,
        "scenes": scenes,
        "duration_s": sum(s["duration_s"] for s in scenes),
    }
