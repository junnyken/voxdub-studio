"""Classify reusable narrative formulas from S1 evidence.

The classifier describes structure, not copied wording or creative ownership.
Unknown is preferable to an overconfident formula label.
"""
from __future__ import annotations

from collections import Counter
from typing import Any


def _role_counts(analysis: dict[str, Any]) -> Counter:
    return Counter((analysis.get("summary") or {}).get("roles") or {})


def classify_formula(analysis: dict[str, Any]) -> dict[str, Any]:
    summary = analysis.get("summary") or {}
    roles = _role_counts(analysis)
    transcript = bool(analysis.get("transcript_available"))
    segments = int(summary.get("segments", 0) or 0)
    shots = int(summary.get("shots", 0) or 0)
    cuts = float(summary.get("shot_cuts_per_minute", 0) or 0)
    hook = roles.get("hook", 0)
    proof = roles.get("proof", 0)
    problem = roles.get("problem", 0)
    cta = roles.get("cta", 0)
    explanation = roles.get("explanation", 0)

    candidates: list[tuple[str, float, str]] = []
    if not transcript:
        candidates.append(("timeline_only", 0.35,
                           "Thiếu transcript; chỉ có thể phân loại nhịp hình."))
    elif hook and cta and (proof or explanation):
        candidates.append(("hook-explanation-cta", 0.82,
                           "Có hook đầu, phần giải thích/chứng minh và CTA."))
    elif hook and problem and (proof or explanation):
        candidates.append(("hook-problem-proof", 0.78,
                           "Có hook, tín hiệu vấn đề và phần giải thích/chứng minh."))
    elif hook and explanation:
        candidates.append(("hook-explanation", 0.68,
                           "Có hook và phần triển khai nội dung."))
    elif cta:
        candidates.append(("direct-message-cta", 0.58,
                           "Có tín hiệu CTA nhưng chưa đủ evidence cho công thức đầy đủ."))
    else:
        candidates.append(("demonstration-or-visual-sequence", 0.45,
                           "Nhịp hình có thể cho thấy trình diễn/chuỗi cảnh; cần review nội dung."))

    if cuts >= 30:
        pacing = "fast_cut"
    elif cuts >= 15:
        pacing = "medium_cut"
    else:
        pacing = "slow_cut"
    formula, confidence, reason = max(candidates, key=lambda item: item[1])
    return {
        "schema": "voxdub.script-formula.v1",
        "formula": formula,
        "confidence": confidence,
        "reason": reason,
        "evidence": {
            "transcript_available": transcript,
            "segments": segments,
            "shots": shots,
            "role_counts": dict(roles),
            "pacing": pacing,
            "cuts_per_minute": cuts,
        },
        "reuse_policy": {
            "allowed": ["structure", "pacing", "role_order", "cta_position"],
            "forbidden": ["source wording", "source logo", "source footage", "source audio",
                           "source claims", "identifiable characters"],
        },
    }


def classify_report(report: dict[str, Any]) -> dict[str, Any]:
    analysis = report.get("script_analysis") if "script_analysis" in report else report
    return classify_formula(analysis or {})
