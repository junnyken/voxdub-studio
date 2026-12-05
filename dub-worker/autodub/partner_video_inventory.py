"""Inventory local partner videos without copying or uploading them."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def _probe(path: str) -> dict:
    proc = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size:stream=index,codec_type,codec_name,width,height",
        "-of", "json", path,
    ], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe lỗi với {path}: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def _sha256(path: str, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def inventory(directory: str) -> list[dict]:
    root = Path(directory)
    if not root.is_dir():
        raise NotADirectoryError(directory)
    rows = []
    for path in sorted(root.iterdir()):
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTENSIONS:
            continue
        probe = _probe(str(path))
        fmt = probe.get("format") or {}
        streams = probe.get("streams") or []
        rows.append({
            "file": path.name,
            "path": str(path.resolve()),
            "sha256": _sha256(str(path)),
            "size_bytes": path.stat().st_size,
            "duration_s": round(float(fmt.get("duration") or 0), 3),
            "streams": streams,
        })
    return rows


def write_inventory(directory: str, output: str) -> None:
    rows = inventory(directory)
    Path(output).write_text(json.dumps({
        "schema": "voxdub.partner-video-inventory.v1",
        "source_directory": str(Path(directory).resolve()),
        "videos": rows,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
