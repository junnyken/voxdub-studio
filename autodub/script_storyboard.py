"""Preserve selected script content; block rather than silently rewrite to fit."""
from __future__ import annotations

from copy import deepcopy
import math
from typing import Any


def _inspect(lines: list[dict[str, Any]]) -> tuple[list[str], float]:
    errors = []
    total = 0.0
    if not lines:
        errors.append("Script has no lines")
    for index, line in enumerate(lines):
        if not isinstance(line, dict):
            errors.append(f"Invalid line {index}")
            continue
        if not isinstance(line.get("text"), str) or not line["text"].strip() or not line.get("role"):
            errors.append(f"Missing text or role at line {index}")
        duration = line.get("duration_s")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
            errors.append(f"Invalid duration at line {index}; timing required")
        else:
            total += duration
    return errors, total


def compress_script(brief: dict[str, Any], variant: dict[str, Any],
                    max_duration_s: float = 30.0) -> dict[str, Any]:
    """Compatibility entry point: preserve all lines, requiring explicit edits to fit."""
    if isinstance(max_duration_s, bool) or not isinstance(max_duration_s, (int, float)) or not math.isfinite(max_duration_s) or max_duration_s <= 0:
        raise ValueError("max_duration_s must be positive and finite")
    lines = deepcopy(variant.get("lines") or [])
    errors, total = _inspect(lines)
    if variant.get("status") != "ready_for_review":
        errors.append("Input script is blocked or has no reviewable status")
    if (variant.get("validation") or {}).get("errors"):
        errors.append("Input script has validation errors")
    if total > max_duration_s:
        errors.append("Duration exceeds limit; explicit human edit required (no truncation performed)")
    validation = deepcopy(variant.get("validation") or {})
    validation.update({"errors": list(validation.get("errors") or []) + errors,
                       "requires_human_review": True})
    validation.setdefault("invented_proof", None)
    validation.setdefault("copy_source_wording", None)
    validation.setdefault("copied_source_wording", None)
    validation.setdefault("uses_source_assets", False)
    validation.setdefault("proof_check", {"status": "NOT_CHECKED"})
    validation.setdefault("source_wording_check", {"status": "NOT_CHECKED"})
    return {
        "schema": "voxdub.short-product-script.v1",
        "variant": variant.get("variant"), "product": brief["product_name"],
        "duration_s": total, "max_duration_s": max_duration_s,
        "status": "blocked" if validation["errors"] else "ready_for_review",
        "source_structure_only": variant.get("source_structure_only", True),
        "requires_human_review": True,
        "lines": lines, "omitted_source_lines": [],
        "compression": "PRESERVED_NO_TRUNCATION",
        "validation": validation,
    }


def build_storyboard(short_script: dict[str, Any]) -> dict[str, Any]:
    lines = short_script.get("lines") or []
    errors, total = _inspect(lines)
    if short_script.get("status") != "ready_for_review":
        errors.append("Input script is blocked or has no reviewable status")
    validation = deepcopy(short_script.get("validation") or {})
    errors = list(validation.get("errors") or []) + errors
    validation.update({"errors": errors, "requires_human_review": True})
    scenes = []
    for index, line in enumerate(lines, 1):
        if not isinstance(line, dict):
            continue
        scenes.append({
            "scene_id": f"scene_{index:03d}", "role": line.get("role"),
            "duration_s": line.get("duration_s"),
            "voiceover": line.get("text"), "on_screen_text": line.get("text"),
            "visual_brief": "Minh họa phù hợp với lời thoại; chỉ dùng tài sản được cấp phép."
                if line.get("role") != "proof" else "Hiển thị nguyên văn thông tin do người dùng cung cấp; cần người duyệt kiểm chứng.",
            "source_assets_required": False,
        })
    return {
        "schema": "voxdub.product-storyboard.v1",
        "status": "blocked" if errors else "ready_for_review",
        "requires_human_review": True, "source_assets_required": False,
        "duration_s": total, "scenes": scenes, "validation": validation,
    }
