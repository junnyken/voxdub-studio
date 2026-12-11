"""Cổng chất lượng tự động — mini-spec V23 (docs/PLAN.md, Phase F).

Hàm THUẦN đọc ``quality_report.json`` đã có sẵn (xem
:meth:`autodub.pipeline.DubPipeline._build_quality_report`) và áp ngưỡng —
KHÔNG tính lại bất kỳ số liệu nào. Tách khỏi CLI để V24 (retry logic)/V25
(watch-folder) gọi lại được trực tiếp mà không cần qua subprocess.

Thiết kế pass/warn/fail: "pass" = video sạch hoàn toàn (không câu nào có
vấn đề); "warn" = có vấn đề nhưng dưới mọi ngưỡng chặn (đáng xem tay,
không chặn); "fail" = ít nhất 1 ngưỡng bị vượt (cần xem lại trước khi coi
là xong).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass
class QualityThresholds:
    max_over_budget_ratio: float = 0.15
    max_speed_fallback_ratio: float = 0.10
    max_postprocess_fallback_ratio: float = 0.10
    max_shift_s: float = 1.0

    @classmethod
    def from_settings(cls, settings) -> "QualityThresholds":
        return cls(
            max_over_budget_ratio=settings.quality_gate_max_over_budget_ratio,
            max_speed_fallback_ratio=settings.quality_gate_max_speed_fallback_ratio,
            max_postprocess_fallback_ratio=settings.quality_gate_max_postprocess_fallback_ratio,
            max_shift_s=settings.quality_gate_max_shift_s,
        )


@dataclass
class QualityVerdict:
    status: str                              # "pass" | "warn" | "fail"
    reasons: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return self.status != "fail"

    def to_dict(self) -> dict:
        return {"status": self.status, "reasons": list(self.reasons)}


def _ratio(count: int, total: int) -> float:
    return (count / total) if total else 0.0


def evaluate(report: dict, thresholds: QualityThresholds | None = None) -> QualityVerdict:
    """Đánh giá 1 ``quality_report.json`` theo ``thresholds``.

    Báo cáo rỗng/thiếu ``summary`` (vd video chưa từng render) → "pass" một
    cách trung thực (không có gì để đánh giá), không phải "fail" ngầm định.
    """
    thresholds = thresholds or QualityThresholds()
    summary = (report or {}).get("summary") or {}
    total = int(summary.get("segments_total", 0) or 0)
    if total == 0:
        return QualityVerdict("pass", [])

    reasons: list[str] = []

    over_budget_ratio = _ratio(int(summary.get("segments_over_budget", 0) or 0), total)
    if over_budget_ratio > thresholds.max_over_budget_ratio:
        reasons.append(
            f"{over_budget_ratio:.0%} câu vượt ngân sách ký tự "
            f"(ngưỡng {thresholds.max_over_budget_ratio:.0%})")

    speed_ratio = _ratio(int(summary.get("segments_speed_fallback", 0) or 0), total)
    if speed_ratio > thresholds.max_speed_fallback_ratio:
        reasons.append(
            f"{speed_ratio:.0%} câu dùng dự phòng tốc độ "
            f"(ngưỡng {thresholds.max_speed_fallback_ratio:.0%})")

    postprocess_ratio = _ratio(int(summary.get("segments_postprocess_fallback", 0) or 0), total)
    if postprocess_ratio > thresholds.max_postprocess_fallback_ratio:
        reasons.append(
            f"{postprocess_ratio:.0%} câu dùng dự phòng hậu kỳ "
            f"(ngưỡng {thresholds.max_postprocess_fallback_ratio:.0%})")

    max_shift_s = float(summary.get("max_shift_s", 0.0) or 0.0)
    if max_shift_s > thresholds.max_shift_s:
        reasons.append(
            f"lệch timeline tối đa {max_shift_s:.2f}s "
            f"(ngưỡng {thresholds.max_shift_s:.2f}s)")

    if reasons:
        return QualityVerdict("fail", reasons)

    segments_ok = int(summary.get("segments_ok", total) or total)
    if segments_ok < total:
        return QualityVerdict("warn", [
            f"{total - segments_ok}/{total} câu có ghi chú (dưới mọi ngưỡng chặn)"])

    return QualityVerdict("pass", [])


@dataclass
class StrictQualityVerdict(QualityVerdict):
    """Opt-in result: missing evidence must never authorize completion."""

    @property
    def passed(self) -> bool:
        return self.status in {"pass", "warn"}


def evaluate_strict(report: object,
                    thresholds: QualityThresholds | None = None, *,
                    require_measurement_evidence: bool = False) -> StrictQualityVerdict:
    """Validate existing gate evidence before applying legacy thresholds.

    Accepts a decoded JSON value (or None for unavailable/unreadable JSON).
    Requires the six summary inputs read by evaluate and the producer's
    issue-only per_segment list. Empty issue lists are valid for clean media;
    they are NOT a list of all rendered segments. Optional review, usage,
    separation, lipsync and extra timing counters are not prerequisites.

    By default this validates the original completeness contract only.
    New automation may opt into require_measurement_evidence: v1 requires
    complete WAV-header input probes and uncompressed placement metrics.
    This is not proof of final audio, translation fidelity or lip sync.
    Zero segments remain not_evaluated (no successful no-speech state).
    No existing CLI/batch caller opts into this function automatically.
    """
    reasons: list[str] = []

    def missing(path: str, expectation: str) -> None:
        reasons.append(f"{path}: {expectation}; regenerate quality_report.json.")

    def finite_number(value: object) -> bool:
        return (type(value) in (int, float)
                and (type(value) is int or math.isfinite(value)))

    if not isinstance(report, dict):
        missing("report", "expected a JSON object with quality evidence")
        return StrictQualityVerdict("not_evaluated", reasons)
    summary = report.get("summary")
    if not isinstance(summary, dict):
        missing("summary", "expected an object with gate metrics")
        return StrictQualityVerdict("not_evaluated", reasons)

    counts = ("segments_total", "segments_ok", "segments_over_budget",
              "segments_speed_fallback", "segments_postprocess_fallback")
    for key in counts:
        if type(summary.get(key)) is not int or summary[key] < 0:
            missing(f"summary.{key}", "expected a nonnegative integer")
    shift = summary.get("max_shift_s")
    if not finite_number(shift) or shift < 0:
        missing("summary.max_shift_s", "expected finite nonnegative seconds")
    rows = report.get("per_segment")
    if not isinstance(rows, list):
        missing("per_segment", "expected the producer's issue list (may be empty)")
    if reasons:
        return StrictQualityVerdict("not_evaluated", reasons)

    total = summary["segments_total"]
    if total == 0:
        missing("summary.segments_total",
                "no segments evaluated; report cannot confirm valid no-speech media")
    for key in counts[1:]:
        if summary[key] > total:
            missing(f"summary.{key}", "count exceeds segments_total")
    if len(rows) != total - summary["segments_ok"]:
        missing("per_segment", "issue count must equal segments_total minus segments_ok")

    issue_numbers = ("shift_s", "overlap_prev_s", "atempo", "over_budget_chars")
    issue_flags = ("speed_fallback", "postprocess_fallback")
    for index, row in enumerate(rows):
        path = f"per_segment[{index}]"
        if not isinstance(row, dict):
            missing(path, "expected an issue object")
            continue
        for key in issue_numbers:
            if key in row and (not finite_number(row[key]) or row[key] <= 0):
                missing(f"{path}.{key}", "expected a finite positive issue measurement")
        for key in issue_flags:
            if key in row and row[key] is not True:
                missing(f"{path}.{key}", "expected true for a recorded fallback")
        if not any(key in row for key in (*issue_numbers, *issue_flags)):
            missing(path, "missing a supported timing, budget or fallback issue")

    for count, issue in (("segments_over_budget", "over_budget_chars"),
                         ("segments_speed_fallback", "speed_fallback"),
                         ("segments_postprocess_fallback", "postprocess_fallback")):
        observed = sum(isinstance(row, dict) and issue in row for row in rows)
        if summary[count] != observed:
            missing(f"summary.{count}", f"count disagrees with per_segment.{issue}")
    if reasons:
        return StrictQualityVerdict("not_evaluated", reasons)
    if require_measurement_evidence:
        from autodub.timing_evidence import timing_evidence_complete
        container = report.get("measurement_evidence")
        evidence = container.get("timing") if isinstance(container, dict) else None
        timing = dict(summary, details=[
            {k: v for k, v in row.items()
             if k in ("id", "shift_s", "overlap_prev_s", "atempo")}
            for row in rows if any(k in row for k in ("shift_s", "overlap_prev_s", "atempo"))])
        if not timing_evidence_complete(timing, evidence, total):
            missing("measurement_evidence.timing",
                    "expected complete v1 measured uncompressed placement evidence")
            return StrictQualityVerdict("not_evaluated", reasons)
    verdict = evaluate(report, thresholds)
    return StrictQualityVerdict(verdict.status, list(verdict.reasons))
