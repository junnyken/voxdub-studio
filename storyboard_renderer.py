"""Render a reviewable multi-scene storyboard from approved local assets.

The renderer never discovers or reuses partner benchmark media. Every scene
must explicitly reference an asset under the approved Mắt Bão asset root.
"""
from __future__ import annotations

import json
import math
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
        asset = scene.get("asset") or scene.get("source_video")
        if asset:
            try:
                _approved_asset(asset, asset_root)
            except StoryboardRenderError as exc:
                errors.append(str(exc))
        elif scene.get("source_assets_required"):
            errors.append(f"{scene.get('scene_id', '?')} yêu cầu asset nhưng chưa khai báo")
    return errors


# [ĐỀ XUẤT — chờ duyệt] Shared validation error copy.
INVALID_TIMING = "{scene} duration/clip không hợp lệ"


def validate_storyboard_timing(board: dict[str, Any]) -> None:
    """Shared editor/renderer validation, before saving or creating outputs."""
    scenes = board.get("scenes") or []
    if not scenes:
        raise StoryboardRenderError("Storyboard không có scenes")
    for index, scene in enumerate(scenes, 1):
        try:
            duration = float(scene.get("duration_s", 0))
            start = float(scene.get("clip_start_s") or 0)
            end = scene.get("clip_end_s")
            end = float(end) if end is not None else None
            valid = (math.isfinite(duration) and duration > 0
                     and math.isfinite(start) and start >= 0
                     and (end is None or (math.isfinite(end) and end > start)))
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            raise StoryboardRenderError(INVALID_TIMING.format(scene=scene.get("scene_id", index)))


def render_storyboard(storyboard_path: str, output_path: str, *, asset_root: str,
                      voice_path: str | None = None, width: int = 1080,
                      height: int = 1080, ffmpeg_path: str = "ffmpeg",
                      timeout_s: float | None = None) -> dict[str, Any]:
    run_options = {"timeout": timeout_s} if timeout_s is not None else {}
    with open(storyboard_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    board = payload.get("storyboard") or payload
    validate_storyboard_timing(board)
    errors = validate_storyboard_assets(board, asset_root)
    if errors:
        raise StoryboardRenderError("; ".join(errors))
    scenes = board.get("scenes") or []
    if not scenes:
        raise StoryboardRenderError("Storyboard không có scenes")
    work = Path(output_path).resolve().parent / (Path(output_path).stem + ".scenes")
    work.mkdir(parents=True, exist_ok=True)
    clips: list[Path] = []
    for index, scene in enumerate(scenes, 1):
        source = scene.get("asset") or scene.get("source_video")
        if not source:
            raise StoryboardRenderError(f"{scene.get('scene_id', index)} thiếu asset/source_video")
        source = _approved_asset(source, asset_root)
        clip = work / f"{index:03d}.mp4"
        duration = float(scene.get("duration_s") or 0)
        if duration <= 0:
            raise StoryboardRenderError(f"{scene.get('scene_id', index)} duration không hợp lệ")
        start = float(scene.get("clip_start_s") or 0)
        vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
              f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p")
        subprocess.run([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", str(start), "-i", source, "-t", str(duration),
                        "-map", "0:v:0", "-vf", vf, "-an", "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                        str(clip)], check=True, **run_options)
        clips.append(clip)
    concat = work / "concat.txt"
    concat.write_text("".join(f"file '{p}'\n" for p in clips), encoding="utf-8")
    visual = work / "visual.mp4"
    subprocess.run([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                    "-safe", "0", "-i", str(concat), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                    str(visual)], check=True, **run_options)
    if voice_path:
        voice_candidate = Path(voice_path).resolve()
        if voice_candidate.is_file():
            voice_for_command = str(voice_candidate)
        else:
            voice_for_command = _approved_asset(voice_path, asset_root)
    else:
        voice_for_command = None
    command = [ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-i", str(visual)]
    if voice_for_command:
        command += ["-i", voice_for_command]
    command += ["-map", "0:v:0"]
    if voice_for_command:
        command += ["-map", "1:a:0"]
    command += ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", output_path]
    subprocess.run(command, check=True, **run_options)
    return {
        "schema": "voxdub.storyboard-render-result.v1",
        "status": "ready_for_review",
        "output": str(Path(output_path).resolve()),
        "voice_path": str(Path(voice_path).resolve()) if voice_path else None,
        "scenes": len(scenes),
        "duration_s": sum(float(s.get("duration_s") or 0) for s in scenes),
        "requires_human_review": True,
    }
