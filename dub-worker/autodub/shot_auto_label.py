"""Automatic shot-boundary suggestions from independent FFmpeg evidence.

This is an annotation assistant, not ground truth. It combines rea-video's
prediction with FFmpeg scene-change evidence and labels agreement/conflict so
an annotator reviews only uncertain boundaries.
"""
from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


_PTS_RE = re.compile(r"pts_time:(\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class BoundarySuggestion:
    time_s: float
    confidence: str  # high_confidence | review | rea_only | ffmpeg_only
    rea_time_s: float | None = None
    ffmpeg_time_s: float | None = None
    delta_s: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def ffmpeg_boundaries(video_path: str, threshold: float = 0.30,
                      timeout_s: int = 900) -> list[float]:
    if not 0 < threshold < 1:
        raise ValueError("scene threshold phải nằm trong (0,1)")
    vf = f"select='gt(scene,{threshold})',showinfo"
    proc = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", video_path, "-an", "-vf", vf,
        "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout_s)
    # showinfo is emitted on stderr. A non-zero exit is a real failure.
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg scene detection lỗi: {proc.stderr[-800:]}")
    return [float(x) for x in _PTS_RE.findall(proc.stderr)]


def _nearest(value: float, values: list[float], tolerance_s: float) -> tuple[float, float] | None:
    if not values:
        return None
    candidate = min(values, key=lambda x: abs(x - value))
    delta = abs(candidate - value)
    return (candidate, delta) if delta <= tolerance_s else None


def fuse_boundaries(rea: list[float], ffmpeg: list[float],
                    tolerance_s: float = 0.75) -> list[BoundarySuggestion]:
    if tolerance_s <= 0:
        raise ValueError("tolerance_s phải > 0")
    rea = sorted(rea)
    ffmpeg = sorted(ffmpeg)
    used_ffmpeg: set[int] = set()
    result: list[BoundarySuggestion] = []
    for rea_time in rea:
        candidates = [(abs(x - rea_time), i, x) for i, x in enumerate(ffmpeg)
                      if i not in used_ffmpeg and abs(x - rea_time) <= tolerance_s]
        if candidates:
            delta, index, ff_time = min(candidates)
            used_ffmpeg.add(index)
            result.append(BoundarySuggestion(
                round((rea_time + ff_time) / 2, 3), "high_confidence",
                rea_time, ff_time, round(delta, 3)))
        else:
            result.append(BoundarySuggestion(round(rea_time, 3), "rea_only",
                                             rea_time_s=rea_time))
    for index, ff_time in enumerate(ffmpeg):
        if index not in used_ffmpeg:
            result.append(BoundarySuggestion(round(ff_time, 3), "ffmpeg_only",
                                             ffmpeg_time_s=ff_time))
    return sorted(result, key=lambda item: item.time_s)


def build_suggestions(video_path: str, rea_boundaries: list[float], *,
                      threshold: float = 0.30, tolerance_s: float = 0.75,
                      timeout_s: int = 900) -> dict[str, Any]:
    ffmpeg = ffmpeg_boundaries(video_path, threshold, timeout_s)
    suggestions = fuse_boundaries(rea_boundaries, ffmpeg, tolerance_s)
    return {
        "schema": "voxdub.shot-auto-label-suggestions.v1",
        "ground_truth": False,
        "video": str(Path(video_path).resolve()),
        "method": {"rea_video": True, "ffmpeg_scene_threshold": threshold,
                   "agreement_tolerance_s": tolerance_s},
        "rea_boundaries_s": rea_boundaries,
        "ffmpeg_boundaries_s": ffmpeg,
        "suggestions": [item.to_dict() for item in suggestions],
        "counts": {
            "high_confidence": sum(x.confidence == "high_confidence" for x in suggestions),
            "rea_only": sum(x.confidence == "rea_only" for x in suggestions),
            "ffmpeg_only": sum(x.confidence == "ffmpeg_only" for x in suggestions),
        },
    }
