"""Create a blank human-label manifest from local video files.

This intentionally writes empty boundaries. It is a data-collection helper, not
an annotation oracle; annotators must watch each video and fill the boundaries.
"""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path


def duration_s(path: str) -> float:
    proc = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", path,
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"Không đo được duration {path}: {proc.stderr.strip()}")
    value = float(proc.stdout.strip())
    if value <= 0:
        raise ValueError(f"duration không hợp lệ: {path}")
    return value


def create_manifest(paths: list[str], output: str) -> None:
    videos = []
    for path in paths:
        absolute = os.path.abspath(path)
        if not os.path.isfile(absolute):
            raise FileNotFoundError(absolute)
        videos.append({"path": absolute, "duration_s": round(duration_s(absolute), 3),
                       "boundaries_s": []})
    Path(output).write_text(json.dumps({
        "schema": "voxdub.shot-ground-truth.v1",
        "instructions": "Điền boundaries_s sau khi người duyệt xem video; không copy prediction.",
        "tolerance_s": 0.5,
        "videos": videos,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
