"""Safe product-script generation from a validated brief and source formula.

The generator is deterministic and template-based for now. It never invents
proof, pricing, performance numbers, testimonials, or medical/financial claims.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from typing import Any

from autodub.product_brief import normalize_product_brief


@dataclass(frozen=True)
class ScriptLine:
    role: str
    text: str
    duration_s: float
    source_structure_only: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_FORBIDDEN_MARKERS = re.compile(
    r"\b(chữa khỏi|trị khỏi|tốt nhất|100%|cam kết|giảm cân thần tốc|đảm bảo|"
    r"best|guaranteed|cure|miracle)\b", re.I)


def _proof_text(brief: dict[str, Any]) -> str:
    points = brief["proof_points"]
    return "Bằng chứng được cung cấp: " + "; ".join(points) + "."


def _benefit_text(brief: dict[str, Any]) -> str:
    return ", ".join(brief["key_benefits"])


def _make_variant(brief: dict[str, Any], formula: str, variant: str) -> list[ScriptLine]:
    product = brief["product_name"]
    audience = brief["target_audience"]
    problem = brief["main_problem"]
    benefits = _benefit_text(brief)
    proof = _proof_text(brief)
    cta = brief["cta"]
    if variant == "safe":
        hook = f"Nếu bạn là {audience}, đây là điều đáng xem về {product}."
    elif variant == "strong_hook":
        hook = f"Bạn đang gặp {problem}? Hãy xem {product} giải quyết vấn đề này như thế nào."
    else:
        hook = f"Một cách tiếp cận đơn giản hơn cho {problem}: {product}."
    return [
        ScriptLine("hook", hook, 3.0),
        ScriptLine("problem", f"Nhiều người gặp tình huống: {problem}.", 4.0),
        ScriptLine("solution", f"{product} tập trung vào các lợi ích: {benefits}.", 5.0),
        ScriptLine("proof", proof, 5.0),
        ScriptLine("cta", cta, 3.0),
    ]


def _validate_lines(lines: list[ScriptLine], brief: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    forbidden = [str(x).lower() for x in brief["forbidden_claims"]]
    source_text = ""  # source wording is never passed into this generator
    for line in lines:
        if not line.text.strip():
            errors.append(f"Dòng {line.role} rỗng")
        if _FORBIDDEN_MARKERS.search(line.text):
            errors.append(f"Dòng {line.role} chứa claim rủi ro")
        if any(marker and marker in line.text.lower() for marker in forbidden):
            errors.append(f"Dòng {line.role} chạm forbidden_claims")
        if source_text and line.text.lower() in source_text:
            errors.append(f"Dòng {line.role} trùng source wording")
    return errors


def generate_scripts(brief_input: dict[str, Any], formula: dict[str, Any]) -> dict[str, Any]:
    brief = normalize_product_brief(brief_input)
    formula_name = str(formula.get("formula") or "unknown")
    variants = []
    for name in ("safe", "balanced", "strong_hook"):
        lines = _make_variant(brief, formula_name, name)
        errors = _validate_lines(lines, brief)
        variants.append({
            "variant": name,
            "formula_source": formula_name,
            "status": "blocked" if errors else "ready_for_review",
            "lines": [line.to_dict() for line in lines],
            "validation": {"errors": errors, "copy_source_wording": False,
                           "invented_proof": False},
        })
    return {
        "schema": "voxdub.product-scripts.v1",
        "product": brief["product_name"],
        "source_structure_only": True,
        "requires_human_review": True,
        "variants": variants,
    }
