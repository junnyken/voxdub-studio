"""Safe product-script generation from a validated brief and source formula.

Deterministic templates use user-declared brief content, which is not verified.
Keyword screening is limited; source wording and effectiveness are not checked.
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
    r"(?<!\w)(chữa khỏi|trị khỏi|tốt nhất|100%|cam kết|giảm cân thần tốc|đảm bảo|"
    r"best|guaranteed|cure|miracle)(?!\w)", re.I)


def _proof_text(brief: dict[str, Any]) -> str:
    points = brief["proof_points"]
    return "Bằng chứng do người dùng cung cấp: " + "; ".join(points)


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
        hook = f"Bạn đang gặp {problem}? Tìm hiểu về {product}."
    else:
        hook = f"Cùng tìm hiểu {product} dành cho {audience}."
    lines = [
        ScriptLine("hook", hook, 3.0),
        ScriptLine("problem", problem, 4.0),
        ScriptLine("solution", f"{product} tập trung vào các lợi ích: {benefits}.", 5.0),
        *([ScriptLine("proof", proof, 5.0)] if brief["proof_points"] else []),
        ScriptLine("cta", cta, 3.0),
    ]
    if formula == "hook-explanation-cta":
        lines = [line for line in lines if line.role != "problem"]
        lines = [ScriptLine("explanation", line.text, line.duration_s)
                 if line.role == "solution" else line for line in lines]
    return lines


def _validate_lines(lines: list[ScriptLine], brief: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    forbidden = [str(x).lower() for x in brief["forbidden_claims"]]
    for line in lines:
        if not line.text.strip():
            errors.append(f"Dòng {line.role} rỗng")
        if _FORBIDDEN_MARKERS.search(line.text):
            errors.append(f"Dòng {line.role} chứa claim rủi ro")
        if any(marker and marker in line.text.lower() for marker in forbidden):
            errors.append(f"Dòng {line.role} chạm forbidden_claims")
    return errors


def generate_scripts(brief_input: dict[str, Any], formula: dict[str, Any]) -> dict[str, Any]:
    brief = normalize_product_brief(brief_input)
    formula_name = str(formula.get("formula") or "unknown")
    supported = {"hook-explanation-cta", "hook-problem-solution-proof-cta"}
    applied = formula_name if formula_name in supported else "hook-problem-solution-proof-cta"
    variants = []
    for name in ("safe", "balanced", "strong_hook"):
        lines = _make_variant(brief, applied, name)
        errors = _validate_lines(lines, brief)
        variants.append({
            "variant": name,
            "formula_source": formula_name,
            "formula_application": {
                "status": "applied" if formula_name in supported else "template_fallback",
                "applied_formula": applied,
                "roles": [line.role for line in lines],
                "proof_role_omitted": not bool(brief["proof_points"]),
            },
            "requires_human_review": True,
            "status": "blocked" if errors else "ready_for_review",
            "lines": [line.to_dict() for line in lines],
            "validation": {"errors": errors, "copy_source_wording": None,
                           "invented_proof": None,
                           "source_wording_check": {"status": "NOT_CHECKED", "reason": "SourceText not supplied"},
                           "proof_check": {"status": "USER_DECLARED_NOT_VERIFIED",
                                           "supplied_points": list(brief["proof_points"]),
                                           "emitted_points": list(brief["proof_points"])},
                           "claim_check": "KEYWORD_SCREEN_ONLY",
                           "effectiveness_check": "NOT_CHECKED"},
        })
    return {
        "schema": "voxdub.product-scripts.v1",
        "product": brief["product_name"],
        "source_structure_only": True,
        "requires_human_review": True,
        "variants": variants,
    }
