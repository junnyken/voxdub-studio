"""Render a reviewable multi-scene storyboard from approved local assets.

The renderer never discovers or reuses partner benchmark media. Every scene
must explicitly reference an asset under the approved Mắt Bão asset root.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class StoryboardRenderError(RuntimeError):
    pass


def _approved_asset(path: str, asset_root: str) -> str:
    root = Path(asset_root).resolve()
    candidate = Path(path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StoryboardRenderError(f"Asset nằm ngoài thư mục được duyệt: {path}") from exc
    if not candidate.is_file():
        raise StoryboardRenderError(f"Thiếu asset storyboard: {candidate}")
    return str(candidate)


def validate_storyboard_assets(storyboard: dict[str, Any], asset_root: str) -> list[str]:
    errors = []
    for scene in storyboard.get("scenes") or []:
        asset = scene.get("asset")
        if asset:
            try:
                _approved_asset(asset, asset_root)
            except StoryboardRenderError as exc:
                errors.append(str(exc))
        elif scene.get("source_assets_required"):
            errors.append(f"{scene.get('scene_id', '?')} yêu cầu asset nhưng chưa khai báo")
    return errors


def render_storyboard(storyboard_path: str, output_path: str, *, asset_root: str,
                      voice_path: str | None = None) -> dict[str, Any]:
    with open(storyboard_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    board = payload.get("storyboard") or payload
    errors = validate_storyboard_assets(board, asset_root)
    if errors:
        raise StoryboardRenderError("; ".join(errors))
    scenes = board.get("scenes") or []
    if not scenes:
        raise StoryboardRenderError("Storyboard không có scenes")
    # The first implementation intentionally emits a render plan. Actual FFmpeg
    # composition is added once approved scene assets are present.
    plan = {
        "schema": "voxdub.storyboard-render-plan.v1",
        "status": "ready_to_render",
        "output": str(Path(output_path).resolve()),
        "voice_path": str(Path(voice_path).resolve()) if voice_path else None,
        "scenes": [{"scene_id": s.get("scene_id"), "asset": s.get("asset"),
                    "duration_s": s.get("duration_s"), "voiceover": s.get("voiceover")}
                   for s in scenes],
        "requires_human_review": True,
    }
    return plan
