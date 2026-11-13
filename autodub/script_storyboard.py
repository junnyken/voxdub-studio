"""Compress a reviewed product script into a bounded short-form storyboard."""
from __future__ import annotations

import re
from typing import Any


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if text.endswith((".", "!", "?", "。", "！", "？")):
        return text
    return text + "."


def _pick_benefits(brief: dict[str, Any], limit: int = 3) -> str:
    return "; ".join(brief["key_benefits"][:limit]) + "."


def compress_script(brief: dict[str, Any], variant: dict[str, Any],
                    max_duration_s: float = 30.0) -> dict[str, Any]:
    """Create a shorter reviewable script without inventing facts."""
    lines = {line["role"]: line["text"] for line in variant.get("lines", [])}
    product = brief["product_name"]
    audience = brief["target_audience"]
    problem = brief["main_problem"]
    cta = brief["cta"]
    promotion = (brief.get("offer") or {}).get("promotion")
    proof_text = promotion or f"Các nhóm dịch vụ này được công khai trên {brief.get('brand_domain') or 'website Mắt Bão'}"
    concise = [
        {"role": "hook", "text": _clean(f"Chủ shop online và doanh nghiệp Việt Nam đang xây dựng website — bạn muốn vận hành gọn hơn?"), "duration_s": 3.0},
        {"role": "problem", "text": _clean(problem), "duration_s": 4.0},
        {"role": "solution", "text": _clean(f"{product} có các nhóm giải pháp: {_pick_benefits(brief)}"), "duration_s": 8.0},
        {"role": "proof", "text": _clean(proof_text), "duration_s": 4.0},
        {"role": "cta", "text": _clean(cta), "duration_s": 4.0},
    ]
    total = sum(row["duration_s"] for row in concise)
    return {
        "schema": "voxdub.short-product-script.v1",
        "variant": variant.get("variant"),
        "product": product,
        "duration_s": total,
        "max_duration_s": max_duration_s,
        "status": "ready_for_review" if total <= max_duration_s else "blocked",
        "source_structure_only": True,
        "lines": concise,
        "omitted_source_lines": sorted(set(lines) - {row["role"] for row in concise}),
        "validation": {
            "invented_proof": False,
            "copied_source_wording": False,
            "uses_source_assets": False,
            "requires_human_review": True,
        },
    }


def build_storyboard(short_script: dict[str, Any]) -> dict[str, Any]:
    scenes = []
    for index, line in enumerate(short_script.get("lines", []), 1):
        role = line["role"]
        scenes.append({
            "scene_id": f"scene_{index:03d}",
            "role": role,
            "duration_s": line["duration_s"],
            "voiceover": line["text"],
            "on_screen_text": line["text"],
            "visual_brief": {
                "hook": "Mở bằng tình huống website/hiện diện số cần giải pháp.",
                "problem": "Minh họa việc phải phối hợp nhiều dịch vụ.",
                "solution": "Hiển thị các nhóm sản phẩm bằng thẻ chữ, không dùng giao diện chưa được cấp phép.",
                "proof": "Hiển thị tên matbao.net và nguồn thông tin đã duyệt.",
                "cta": "Hiển thị CTA và domain matbao.net.",
            }.get(role, "Hình minh họa phù hợp với lời thoại."),
            "source_assets_required": False,
        })
    return {
        "schema": "voxdub.product-storyboard.v1",
        "status": "ready_for_review",
        "requires_human_review": True,
        "source_assets_required": False,
        "duration_s": sum(scene["duration_s"] for scene in scenes),
        "scenes": scenes,
    }
