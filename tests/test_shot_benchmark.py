from __future__ import annotations

import json

import pytest

from autodub.shot_benchmark import (
    ShotMetrics,
    VideoLabel,
    benchmark_gate,
    match_boundaries,
    score,
)
from autodub.shot_timeline import build_auto_sync_timeline, build_preview_timeline


def _label(path="video.mp4", boundaries=(10.0, 20.0)):
    return VideoLabel(path, 30.0, boundaries)


def test_match_boundaries_is_one_to_one():
    assert match_boundaries((10.0, 20.0), (10.1, 10.2, 24.0), 0.5) == (1, 2, 1)


def test_score_calculates_precision_recall_f1():
    metrics = score([_label()], {"video.mp4": {"shots": [
        {"start": 0, "end": 10.1},
        {"start": 10.1, "end": 20.4},
        {"start": 20.4, "end": 30},
    ]}}, tolerance_s=0.5)
    assert metrics.true_positives == 2
    assert metrics.false_positives == 0
    assert metrics.false_negatives == 0
    assert metrics.f1 == 1.0


def test_gate_blocks_insufficient_videos_even_with_perfect_metrics():
    metrics = ShotMetrics(1, 2, 2, 2, 0, 0, 1.0, 1.0, 1.0)
    gate = benchmark_gate(metrics, min_videos=3)
    assert gate["status"] == "blocked"
    assert gate["auto_sync_enabled"] is False


def test_preview_timeline_is_not_auto_sync():
    timeline = build_preview_timeline({"shots": [
        {"id": "shot_001", "start": 0, "end": 2},
        {"id": "shot_002", "start": 2, "end": 5},
    ]})
    assert timeline["auto_sync"] is False
    assert timeline["review_only"] is True


def test_auto_sync_requires_persisted_passed_gate(tmp_path):
    breakdown = {"shots": [{"start": 0, "end": 2}, {"start": 2, "end": 5}]}
    blocked = tmp_path / "blocked.json"
    blocked.write_text(json.dumps({"status": "blocked", "auto_sync_enabled": False}), encoding="utf-8")
    with pytest.raises(PermissionError):
        build_auto_sync_timeline(breakdown, str(blocked))

    passed = tmp_path / "passed.json"
    passed.write_text(json.dumps({"status": "passed", "auto_sync_enabled": True,
                                  "ground_truth_independent": True}), encoding="utf-8")
    timeline = build_auto_sync_timeline(breakdown, str(passed))
    assert timeline["auto_sync"] is True
    assert len(timeline["shots"]) == 2
