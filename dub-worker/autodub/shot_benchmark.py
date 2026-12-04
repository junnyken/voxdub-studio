"""Benchmark and safety gate for rea-video shot boundaries.

Ground truth is human-authored.  A prediction is never used as its own label.
The gate is intentionally conservative: it needs enough annotated videos and
both boundary precision and recall above configured thresholds before callers
may enable automatic timeline sync.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class VideoLabel:
    path: str
    duration_s: float
    boundaries_s: tuple[float, ...]

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "VideoLabel":
        path = str(value.get("path") or "").strip()
        duration = float(value.get("duration_s") or 0)
        boundaries = tuple(sorted(float(x) for x in (value.get("boundaries_s") or [])))
        if not path or duration <= 0:
            raise ValueError("Mỗi video benchmark phải có path và duration_s > 0")
        if any(x <= 0 or x >= duration for x in boundaries):
            raise ValueError(f"boundary ngoài khoảng (0,duration): {path}")
        return cls(path, duration, boundaries)


@dataclass(frozen=True)
class ShotMetrics:
    videos: int
    labeled_boundaries: int
    predicted_boundaries: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def load_manifest(path: str) -> list[VideoLabel]:
    with open(path, encoding="utf-8") as handle:
        payload = json.load(handle)
    rows = payload.get("videos") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or not rows:
        raise ValueError("Benchmark manifest phải có videos không rỗng")
    labels = [VideoLabel.from_dict(row) for row in rows]
    missing = [label.path for label in labels if not os.path.isfile(label.path)]
    if missing:
        raise FileNotFoundError("Thiếu video benchmark: " + ", ".join(missing))
    return labels


def _predicted_boundaries(breakdown: dict[str, Any]) -> tuple[float, ...]:
    shots = breakdown.get("shots")
    if not isinstance(shots, list) or len(shots) < 1:
        raise ValueError("breakdown.json thiếu shots")
    values: list[float] = []
    for shot in shots[1:]:
        if not isinstance(shot, dict) or shot.get("start") is None:
            raise ValueError("shot thiếu start; không thể benchmark")
        values.append(float(shot["start"]))
    return tuple(values)


def match_boundaries(expected: tuple[float, ...], predicted: tuple[float, ...],
                    tolerance_s: float) -> tuple[int, int, int]:
    """Greedy one-to-one matching; no boundary can match twice."""
    if tolerance_s <= 0:
        raise ValueError("tolerance_s phải > 0")
    remaining = list(predicted)
    tp = 0
    for target in expected:
        candidates = [(abs(candidate - target), i)
                      for i, candidate in enumerate(remaining)
                      if abs(candidate - target) <= tolerance_s]
        if candidates:
            _, index = min(candidates)
            remaining.pop(index)
            tp += 1
    return tp, len(remaining), len(expected) - tp


def score(labels: list[VideoLabel], predictions: dict[str, dict[str, Any]],
          tolerance_s: float = 0.5) -> ShotMetrics:
    if not labels:
        raise ValueError("Không có nhãn benchmark")
    tp = fp = fn = predicted = labeled = 0
    for label in labels:
        if label.path not in predictions:
            raise ValueError(f"Thiếu prediction cho {label.path}")
        predicted_boundaries = _predicted_boundaries(predictions[label.path])
        a, b, c = match_boundaries(label.boundaries_s, predicted_boundaries, tolerance_s)
        tp += a; fp += b; fn += c
        predicted += len(predicted_boundaries); labeled += len(label.boundaries_s)
    precision = tp / predicted if predicted else 0.0
    recall = tp / labeled if labeled else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return ShotMetrics(len(labels), labeled, predicted, tp, fp, fn, precision, recall, f1)


def benchmark_gate(metrics: ShotMetrics, *, min_videos: int = 3,
                   min_precision: float = 0.90, min_recall: float = 0.90,
                   ground_truth_independent: bool = False) -> dict[str, Any]:
    passed = (ground_truth_independent and metrics.videos >= min_videos and
              metrics.precision >= min_precision and metrics.recall >= min_recall)
    reason = ("Đủ nhãn độc lập và độ chính xác đạt ngưỡng" if passed else
              ("Ground truth chưa được xác nhận độc lập; auto-sync production bị khóa"
               if not ground_truth_independent else
               "Chưa đạt ngưỡng; auto-sync vẫn bị khóa"))
    return {
        "status": "passed" if passed else "blocked",
        "auto_sync_enabled": passed,
        "ground_truth_independent": ground_truth_independent,
        "requirements": {"min_videos": min_videos, "min_precision": min_precision,
                          "min_recall": min_recall, "ground_truth_independent": True},
        "metrics": metrics.to_dict(),
        "reason": reason,
    }


def write_report(path: str, metrics: ShotMetrics, **gate_options: Any) -> dict[str, Any]:
    report = benchmark_gate(metrics, **gate_options)
    Path(path).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                          encoding="utf-8")
    return report


def read_passed_gate(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8") as handle:
        report = json.load(handle)
    if (report.get("status") != "passed" or
            report.get("auto_sync_enabled") is not True or
            report.get("ground_truth_independent") is not True):
        raise PermissionError("Benchmark gate chưa pass độc lập; auto-sync bị khóa")
    return report
