"""Technical quality gate for a rendered marketing preview."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any


_LOUDNESS = re.compile(r"Integrated loudness:\s+I:\s+(-?\d+(?:\.\d+)?) LUFS", re.I)
_TRUE_PEAK = re.compile(r"(?:True peak|Peak):\s+(?:P:\s+)?(-?\d+(?:\.\d+)?)\s+dB(?:TP|FS)", re.I)


def _probe(path: str) -> dict[str, Any]:
    proc = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=codec_type,codec_name,width,height,sample_rate,channels",
        "-of", "json", path,
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-500:])
    return json.loads(proc.stdout)


def _measure_loudness(path: str) -> tuple[float | None, float | None, str]:
    proc = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", path, "-map", "0:a:0",
        "-af", "ebur128=peak=true:framelog=verbose", "-f", "null", "-",
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    text = proc.stderr
    loudness = _LOUDNESS.findall(text)
    peaks = _TRUE_PEAK.findall(text)
    return (float(loudness[-1]) if loudness else None,
            float(peaks[-1]) if peaks else None, text[-1200:])


def quality_gate(path: str, *, expected_duration_s: float | None = None,
                 target_lufs: float = -16.0, lufs_tolerance: float = 3.0,
                 max_true_peak_dbtp: float = -1.0) -> dict[str, Any]:
    if not os.path.isfile(path):
        return {"status": "blocked", "ready_for_release": False,
                "errors": ["output không tồn tại"], "path": path}
    probe = _probe(path)
    streams = probe.get("streams") or []
    types = {stream.get("codec_type") for stream in streams}
    errors: list[str] = []
    if "video" not in types:
        errors.append("thiếu video stream")
    if "audio" not in types:
        errors.append("thiếu audio stream")
    duration = float((probe.get("format") or {}).get("duration") or 0)
    if duration <= 0:
        errors.append("duration bằng 0")
    if expected_duration_s is not None and abs(duration - expected_duration_s) > 0.25:
        errors.append(f"duration lệch {duration:.3f}s so với {expected_duration_s:.3f}s")
    lufs = peak = None
    raw = ""
    if "audio" in types:
        lufs, peak, raw = _measure_loudness(path)
        if lufs is None:
            errors.append("không đo được integrated loudness")
        elif abs(lufs - target_lufs) > lufs_tolerance:
            errors.append(f"loudness {lufs:.2f} LUFS ngoài khoảng mục tiêu")
        if peak is None:
            errors.append("không đo được true peak")
        elif peak > max_true_peak_dbtp:
            errors.append(f"true peak {peak:.2f} dBTP vượt trần")
    return {
        "schema": "voxdub.preview-quality.v1",
        "status": "passed" if not errors else "blocked",
        "ready_for_release": not errors,
        "path": path,
        "duration_s": duration,
        "stream_types": sorted(types),
        "loudness_lufs": lufs,
        "true_peak_dbtp": peak,
        "target_lufs": target_lufs,
        "errors": errors,
        "probe": probe,
        "measurement_tail": raw,
    }
