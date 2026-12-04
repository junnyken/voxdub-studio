"""Product brief validation for safe script generation."""
from __future__ import annotations

from typing import Any

REQUIRED = ("product_name", "category", "target_audience", "main_problem",
            "key_benefits", "proof_points", "campaign_goal", "cta",
            "forbidden_claims")


def validate_product_brief(brief: dict[str, Any]) -> list[str]:
    errors = []
    for field in REQUIRED:
        value = brief.get(field)
        if value is None or value == "" or (value == [] and field not in ("proof_points", "forbidden_claims")):
            errors.append(f"Thiếu trường bắt buộc: {field}")
    if not isinstance(brief.get("key_benefits"), list):
        errors.append("key_benefits phải là mảng")
    if not isinstance(brief.get("proof_points"), list):
        errors.append("proof_points phải là mảng")
    if not isinstance(brief.get("forbidden_claims"), list):
        errors.append("forbidden_claims phải là mảng")
    return errors


def normalize_product_brief(brief: dict[str, Any]) -> dict[str, Any]:
    errors = validate_product_brief(brief)
    if errors:
        raise ValueError("; ".join(errors))
    return {
        "schema": "voxdub.product-brief.v1",
        "product_name": str(brief["product_name"]).strip(),
        "category": str(brief["category"]).strip(),
        "brand_name": str(brief.get("brand_name") or "").strip(),
        "brand_domain": str(brief.get("brand_domain") or "").strip(),
        "target_audience": str(brief["target_audience"]).strip(),
        "main_problem": str(brief["main_problem"]).strip(),
        "key_benefits": [str(x).strip() for x in brief["key_benefits"] if str(x).strip()],
        "proof_points": [str(x) for x in brief["proof_points"] if str(x).strip()],
        "offer": brief.get("offer") or {},
        "brand_voice": brief.get("brand_voice") or [],
        "campaign_goal": str(brief["campaign_goal"]).strip(),
        "cta": str(brief["cta"]).strip(),
        "forbidden_claims": [str(x).strip() for x in brief["forbidden_claims"] if str(x).strip()],
        "available_assets": brief.get("available_assets") or [],
        "platform": str(brief.get("platform") or "").strip(),
        "desired_video_length_s": brief.get("desired_video_length_s"),
    }
