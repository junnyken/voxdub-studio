"""Capability and output verification helpers for the FFmpeg boundary.

The application intentionally keeps FFmpeg as an external executable.  This
module makes that boundary observable: it records the executable, version,
filters/codecs and basic output-stream facts instead of trusting exit code 0.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, asdict
from typing import Any

from autodub.ffmpeg_deps import duong_dan_ffmpeg, duong_dan_ffprobe


@dataclass(frozen=True)
class FfmpegCapabilities:
    available: bool
    executable: str = ""
    version: str = ""
    filters: tuple[str, ...] = ()
    encoders: tuple[str, ...] = ()
    missing_filters: tuple[str, ...] = ()
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _run_text(command: list[str], timeout: float = 30.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(command, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout)
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)


def _names_from_listing(text: str, marker: str) -> set[str]:
    names: set[str] = set()
    for line in text.splitlines():
        if marker not in line:
            continue
        # FFmpeg listings use: " TSC loudnorm ..." or " V h264_nvenc ...".
        parts = line.split()
        if len(parts) >= 2 and parts[0][0:1] in {"T", "V", "A", "S", "."}:
            names.add(parts[1])
    return names


def inspect_ffmpeg(required_filters: tuple[str, ...] =
                   ("loudnorm", "subtitles", "xfade", "drawtext")) -> FfmpegCapabilities:
    exe = duong_dan_ffmpeg()
    if not exe:
        return FfmpegCapabilities(False, error="FFmpeg chưa được tìm thấy")
    code, version_out, version_err = _run_text([exe, "-version"])
    if code != 0:
        return FfmpegCapabilities(False, executable=exe,
                                  error=(version_err or "Không chạy được FFmpeg").strip())
    version = version_out.splitlines()[0] if version_out else ""
    _, filters_out, filters_err = _run_text([exe, "-hide_banner", "-filters"])
    _, encoders_out, _ = _run_text([exe, "-hide_banner", "-encoders"])
    filters = _names_from_listing(filters_out, "")
    # Filter output has a three-character flags column; parse names conservatively.
    if not filters:
        filters = {line.split()[1] for line in filters_out.splitlines()
                   if len(line.split()) >= 2 and line.split()[1].isidentifier()}
    encoders = {line.split()[1] for line in encoders_out.splitlines()
                if len(line.split()) >= 2 and line.split()[1].replace("_", "").isalnum()}
    missing = tuple(name for name in required_filters if name not in filters_out)
    return FfmpegCapabilities(True, exe, version, tuple(sorted(filters)),
                              tuple(sorted(encoders)), missing,
                              filters_err.strip())


def _probe(path: str) -> dict[str, Any]:
    exe = duong_dan_ffprobe()
    if not exe:
        return {"ok": False, "error": "ffprobe chưa được tìm thấy"}
    code, out, err = _run_text([
        exe, "-v", "error", "-show_entries",
        "format=format_name,duration,size,start_time:stream=index,codec_type,codec_name,width,height,sample_rate,channels,duration,start_time,time_base,duration_ts,nb_frames,avg_frame_rate,r_frame_rate",
        "-of", "json", path,
    ])
    if code != 0:
        return {"ok": False, "error": err.strip() or "ffprobe thất bại"}
    try:
        data = json.loads(out)
    except json.JSONDecodeError as exc:
        return {"ok": False, "error": f"ffprobe trả JSON hỏng: {exc}"}
    return {"ok": True, **data}


def verify_render(path: str, *, expected_audio: bool = True,
                  expected_video: bool = True) -> dict[str, Any]:
    """Verify a rendered media file and return JSON-safe evidence.

    This is deliberately independent of the pipeline's business quality gate:
    a file with a perfect transcript can still have no audio or a zero duration.
    """
    result: dict[str, Any] = {"path": path, "exists": os.path.isfile(path)}
    if not result["exists"]:
        result.update(ok=False, error="Tệp output không tồn tại")
        return result
    result["size_bytes"] = os.path.getsize(path)
    probe = _probe(path)
    result["probe"] = probe
    if not probe.get("ok"):
        result.update(ok=False, error=probe.get("error", "Không đọc được output"))
        return result
    streams = probe.get("streams") or []
    types = {stream.get("codec_type") for stream in streams}
    duration = float((probe.get("format") or {}).get("duration") or 0)
    errors: list[str] = []
    if duration <= 0:
        errors.append("thời lượng output bằng 0")
    if expected_video and "video" not in types:
        errors.append("thiếu luồng video")
    if expected_audio and "audio" not in types:
        errors.append("thiếu luồng âm thanh")
    result.update(ok=not errors, duration_s=duration,
                  stream_types=sorted(t for t in types if t), errors=errors)
    return result
