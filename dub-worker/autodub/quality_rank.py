"""Xếp hạng câu đáng sửa nhất trong quality_report (mini-spec V64).

Trang Báo cáo chất lượng đang liệt kê MỌI câu có vấn đề — video 300 câu có
thể ra 40 dòng, và người dùng không biết bắt đầu từ đâu. Thứ họ cần là "sửa
5 câu này trước".

Hàm thuần, tách hẳn khỏi GUI: quy tắc xếp hạng là thứ đáng test kỹ và đáng
chỉnh về sau, không nên chôn trong code dựng bảng.

Thang điểm CỐ Ý thô và giải thích được — không phải công thức tinh vi mà
không ai kiểm chứng nổi. Ba loại lỗi, xếp theo mức khó chịu khi XEM:

1. Chồng tiếng: hai câu nói đè lên nhau — nghe là biết ngay, tệ nhất.
2. Đọc nhanh (atempo): giọng bị ép tăng tốc để vừa chỗ; >1.3 là nghe rõ méo.
3. Dài quá chỗ trống: chỉ ảnh hưởng nếu câu bị cắt/đọc vội, nhẹ nhất.
"""
from __future__ import annotations

#: Trọng số mỗi loại lỗi — số nào lớn hơn nghĩa là "khó chịu hơn khi xem".
W_OVERLAP = 10.0        # mỗi giây chồng tiếng
W_ATEMPO = 8.0          # mỗi 0.1 vượt mức 1.0
W_OVER_BUDGET = 0.05    # mỗi ký tự vượt


def severity(segment: dict) -> float:
    """Điểm "đáng sửa" của một câu. Càng cao càng nên sửa trước."""
    score = 0.0

    overlap = segment.get("overlap_prev_s")
    if isinstance(overlap, (int, float)) and overlap > 0:
        score += float(overlap) * W_OVERLAP

    atempo = segment.get("atempo")
    if isinstance(atempo, (int, float)) and atempo > 1.0:
        score += (float(atempo) - 1.0) * 10 * W_ATEMPO

    over = segment.get("over_budget_chars")
    if isinstance(over, (int, float)) and over > 0:
        score += float(over) * W_OVER_BUDGET

    return round(score, 3)


def describe(segment: dict) -> str:
    """Một câu tiếng Việt nói rõ câu này bị gì — để người dùng quyết có sửa không."""
    parts = []
    overlap = segment.get("overlap_prev_s")
    if isinstance(overlap, (int, float)) and overlap > 0:
        parts.append(f"chồng tiếng {overlap:.2f}s")
    atempo = segment.get("atempo")
    if isinstance(atempo, (int, float)) and atempo > 1.0:
        parts.append(f"đọc nhanh ×{atempo:.2f}")
    over = segment.get("over_budget_chars")
    if isinstance(over, (int, float)) and over > 0:
        parts.append(f"dài hơn chỗ trống {int(over)} ký tự")
    return ", ".join(parts) or "không rõ"


def worst_segments(segments: list[dict], limit: int = 5) -> list[dict]:
    """``limit`` câu đáng sửa nhất, kèm ``severity``/``issue`` đã tính sẵn.

    Câu KHÔNG có lỗi nào (điểm 0) bị loại hẳn — đưa vào danh sách "đáng sửa
    nhất" một câu không có gì để sửa là làm người dùng mất thời gian vô ích.

    Thứ tự ổn định: cùng điểm thì theo số câu tăng dần, để hai lần mở cùng
    một báo cáo không ra hai thứ tự khác nhau.
    """
    scored = []
    for seg in segments:
        score = severity(seg)
        if score <= 0:
            continue
        scored.append({**seg, "severity": score, "issue": describe(seg)})
    scored.sort(key=lambda s: (-s["severity"], _seg_id(s)))
    return scored[:limit]


def _seg_id(segment: dict) -> float:
    raw = segment.get("id")
    try:
        return float(raw)
    except (TypeError, ValueError):
        return float("inf")


def exception_queue(report: object, verdict=None, *, thresholds=None,
                    require_measurement_evidence: bool = False) -> dict:
    """Pure, unwired adapter for the current issue-only report contract.

    Supply the StrictQualityVerdict and the same thresholds/measurement policy
    used by its caller, or omit verdict to evaluate here. IDs are stable within
    one report/project: callers must namespace them with their own project ID.
    Evidence refs are JSON pointers into the supplied report/verdict. Actions
    are manual review suggestions, never execution or paid retry authorization.
    Acceptance covers gate metrics only, never natural speech or translation.
    """
    import json
    from autodub.quality_gate import StrictQualityVerdict, evaluate_strict

    checked = evaluate_strict(
        report, thresholds,
        require_measurement_evidence=require_measurement_evidence)
    invalid = checked.status == "not_evaluated"
    if verdict is not None:
        invalid |= (not isinstance(verdict, StrictQualityVerdict)
                    or verdict.status != checked.status)
    status = "not_evaluated" if invalid else checked.status
    records = {}

    def add(code, segment_id, action, refs, severity="warning"):
        # Preserve int/string identity; invalid/missing identifiers stay project-level.
        if type(segment_id) not in (int, str) or segment_id == "":
            segment_id = None
        identity = json.dumps([code, segment_id], ensure_ascii=True,
                              separators=(",", ":"))
        record = records.setdefault(identity, {
            "id": identity, "code": code,
            "scope": "project" if segment_id is None else "segment",
            "segment_ids": [] if segment_id is None else [segment_id],
            "severity": severity, "recommended_action": action,
            "evidence_refs": [],
        })
        record["evidence_refs"] = sorted(set(record["evidence_refs"]) | set(refs))

    if invalid:
        add("invalid_evidence", None, "inspect_report", ["report", "verdict"], "error")
    else:
        for index, row in enumerate(report["per_segment"]):
            for field, action in (
                ("shift_s", "review_timing"),
                ("overlap_prev_s", "review_timing"),
                ("atempo", "review_timing"),
                ("over_budget_chars", "inspect_report"),
                ("speed_fallback", "inspect_report"),
                ("postprocess_fallback", "inspect_report"),
            ):
                if field in row:
                    add(field, row.get("id"), action,
                        [f"report#/per_segment/{index}/{field}"])
        if status in {"warn", "fail"}:
            add("quality_" + status, None, "inspect_report",
                ["report#/summary"], "error" if status == "fail" else "warning")
    return {
        "schema_version": 1,
        "summary": {
            "quality_status": status,
            "acceptance": {"pass": "accepted", "warn": "review_required",
                           "fail": "rejected", "not_evaluated": "unknown"}[status],
            "acceptance_scope": "gate_metrics_only",
            "measurement_policy": "required" if require_measurement_evidence else "not_required",
            "render_completion": "unknown",
            "natural_speech": "not_evaluated",
            "translation_fidelity": "not_evaluated",
            "voice_identity": "unknown",
            "cache_identity": "unknown",
        },
        "exceptions": [records[key] for key in sorted(records)],
    }
