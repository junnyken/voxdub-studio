"""Content-addressed cache for external shot analysis."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

CACHE_VERSION = "rea-shot-cache-v1"


def file_sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def cache_key(video_path: str, *, rea_version: str, options: dict[str, Any]) -> str:
    payload = {"cache_version": CACHE_VERSION, "video_sha256": file_sha256(video_path),
               "rea_version": rea_version, "options": options}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def cached_breakdown(cache_dir: str, key: str) -> dict[str, Any] | None:
    path = Path(cache_dir) / key / "breakdown.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("shots"), list) else None
    except (OSError, json.JSONDecodeError):
        return None


def store_breakdown(cache_dir: str, key: str, breakdown: dict[str, Any]) -> str:
    target = Path(cache_dir) / key
    target.mkdir(parents=True, exist_ok=True)
    path = target / "breakdown.json"
    temp = target / "breakdown.json.tmp"
    temp.write_text(json.dumps(breakdown, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)
    return str(path)
