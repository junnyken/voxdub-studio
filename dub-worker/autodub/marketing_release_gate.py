"""Release gate for a branded marketing preview."""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any


def release_check(*, video_path: str, quality_path: str, metadata_path: str,
                  approved_by: str = "", review_note: str = "") -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not os.path.isfile(video_path):
        errors.append("video preview không tồn tại")
    try:
        quality = json.loads(Path(quality_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        errors.append("thiếu preview quality report")
        quality = {}
    if quality.get("ready_for_release") is not True:
        errors.append("technical quality gate chưa pass")
    try:
        metadata = json.loads(Path(metadata_path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        errors.append("thiếu preview metadata")
        metadata = {}
    if metadata.get("source_partner_assets_used") is not False:
        errors.append("preview khai báo đã dùng asset đối tác")
    for required in ("offer_used", "requires_review"):
        if required not in metadata:
            errors.append(f"metadata thiếu {required}")
    if not approved_by.strip():
        warnings.append("chưa có người duyệt Marketing/Brand")
    if not review_note.strip():
        warnings.append("chưa có ghi chú duyệt nội dung")
    ready = not errors and bool(approved_by.strip()) and bool(review_note.strip())
    return {
        "schema": "voxdub.marketing-release-gate.v1",
        "status": "passed" if ready else "blocked",
        "ready_for_release": ready,
        "checked_at": date.today().isoformat(),
        "approved_by": approved_by.strip(),
        "review_note": review_note.strip(),
        "errors": errors,
        "warnings": warnings,
        "technical_quality_passed": quality.get("ready_for_release") is True,
    }
