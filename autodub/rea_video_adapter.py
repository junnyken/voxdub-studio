"""Optional adapter for the external rea-video analysis tool.

rea-video is intentionally not a runtime dependency of VoxDub.  It has a
separate dependency/model footprint and its Apache-2.0 package evolves
independently.  This adapter invokes its documented CLI in a user-selected
virtual environment and only consumes the generated JSON/report directory.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


from autodub.shot_cache import cached_breakdown, cache_key, store_breakdown


class ReaVideoUnavailable(RuntimeError):
    """The optional rea-video CLI is not installed or cannot be started."""


@dataclass(frozen=True)
class ReaVideoResult:
    output_dir: str
    breakdown_json: str | None
    command: tuple[str, ...]
    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        return self.returncode == 0 and bool(self.breakdown_json)

    def to_dict(self) -> dict:
        return {
            "output_dir": self.output_dir,
            "breakdown_json": self.breakdown_json,
            "command": list(self.command),
            "returncode": self.returncode,
            "ok": self.ok,
            "stdout": self.stdout[-2000:],
            "stderr": self.stderr[-2000:],
        }


def _find_cli(explicit: str | None = None) -> str:
    candidates = [explicit, os.environ.get("REA_VIDEO_BIN"), "rea-video"]
    for candidate in candidates:
        if not candidate:
            continue
        found = shutil.which(candidate) or (candidate if os.path.isfile(candidate) else "")
        if found:
            return found
    raise ReaVideoUnavailable(
        "Chưa cài rea-video. Đây là tính năng tuỳ chọn; cài trong venv riêng "
        "(.venv-rea), rồi cấu hình REA_VIDEO_BIN hoặc truyền --rea-video-bin.")


def _breakdown_path(output_dir: str) -> str | None:
    root = Path(output_dir)
    for name in ("breakdown.json", "breakdown.yaml"):
        path = root / name
        if path.is_file() and path.stat().st_size:
            return str(path)
    return None


def analyze(video_path: str, output_dir: str, *, cli: str | None = None,
            language: str = "vi", no_vlm: bool = True,
            timeout_s: int = 3600, cache_dir: str | None = None,
            rea_version: str = "unknown") -> ReaVideoResult:
    """Run rea-video's shot analysis without executing shell strings.

    ``no_vlm`` defaults to true: analysis stays local/deterministic unless the
    user explicitly opts into an external vision provider.
    """
    video_path = os.path.abspath(video_path)
    output_dir = os.path.abspath(output_dir)
    if not os.path.isfile(video_path):
        raise FileNotFoundError(video_path)
    os.makedirs(output_dir, exist_ok=True)
    executable = _find_cli(cli)
    if language not in {"vi", "zh", "en"}:
        raise ValueError("language phải là vi/zh/en")
    options = {"language": language, "no_vlm": no_vlm}
    if cache_dir:
        key = cache_key(video_path, rea_version=rea_version, options=options)
        cached = cached_breakdown(cache_dir, key)
        if cached is not None:
            cache_output = Path(output_dir) / "breakdown.json"
            cache_output.write_text(json.dumps(cached, ensure_ascii=False, indent=2) + "\n",
                                    encoding="utf-8")
            return ReaVideoResult(output_dir, str(cache_output), ("cache", key), 0,
                                  stdout="rea-video cache hit")
    upstream_language = "zh" if language == "vi" else language
    command = [executable, "decompose", video_path, "-o", output_dir,
               "--lang", upstream_language, "--no-packaging"]
    if no_vlm:
        command.append("--no-vlm")
    else:
        command.append("--vlm")
    try:
        proc = subprocess.run(command, cwd=output_dir, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout_s)
    except subprocess.TimeoutExpired as exc:
        raise ReaVideoUnavailable(
            f"rea-video quá thời gian {timeout_s}s; output giữ tại {output_dir}") from exc
    result = ReaVideoResult(output_dir, _breakdown_path(output_dir), tuple(command),
                            proc.returncode, proc.stdout, proc.stderr)
    if result.ok and cache_dir:
        try:
            with open(result.breakdown_json, encoding="utf-8") as handle:
                store_breakdown(cache_dir, key, json.load(handle))
        except (OSError, json.JSONDecodeError):
            pass
    return result


def load_breakdown(result: ReaVideoResult) -> dict:
    """Load only a successful JSON breakdown; never silently return empty data."""
    if not result.breakdown_json:
        raise ReaVideoUnavailable(
            "rea-video không sinh breakdown.json; kiểm tra stderr trong kết quả.")
    with open(result.breakdown_json, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("rea-video breakdown.json không phải object JSON")
    return data
