"""Bounded report adapter tests: no synthesis or provider execution."""
import copy
import json

import pytest

from autodub.quality_gate import StrictQualityVerdict, evaluate, evaluate_strict
from autodub.quality_rank import exception_queue, worst_segments


@pytest.fixture
def report(monkeypatch):
    from autodub.languages import get_target
    from autodub.media.audio import FALLBACKS
    from autodub.pipeline import DubPipeline

    monkeypatch.setattr(FALLBACKS, "snapshot", lambda: {})
    return DubPipeline._build_quality_report(get_target("vi"), [
        {"id": i, "text_vi": "test", "start": i * 5, "duration": 5}
        for i in range(100)], {})


def issues(report, rows):
    report["per_segment"] = rows
    report["summary"].update(
        segments_ok=100-len(rows),
        segments_over_budget=sum("over_budget_chars" in row for row in rows),
        segments_speed_fallback=sum("speed_fallback" in row for row in rows),
        segments_postprocess_fallback=sum("postprocess_fallback" in row for row in rows))
    return report


def test_clean_current_shape_is_only_gate_acceptance(report):
    result = exception_queue(report, evaluate_strict(report))
    assert result["exceptions"] == []
    assert result["summary"] == {
        "quality_status": "pass", "acceptance": "accepted",
        "acceptance_scope": "gate_metrics_only", "measurement_policy": "not_required",
        "render_completion": "unknown", "natural_speech": "not_evaluated",
        "translation_fidelity": "not_evaluated", "voice_identity": "unknown",
        "cache_identity": "unknown"}
    assert exception_queue(report, require_measurement_evidence=True)["exceptions"][0]["code"] == "invalid_evidence"


@pytest.mark.parametrize("count,status", [(1, "warn"), (30, "fail")])
def test_current_gate_fail_warn(report, count, status):
    issues(report, [{"id": i, "over_budget_chars": 8} for i in range(count)])
    result = exception_queue(report, evaluate_strict(report))
    assert result["summary"]["quality_status"] == status
    assert result["summary"]["acceptance"] != "accepted"
    assert any(r["code"] == "quality_" + status for r in result["exceptions"])
    assert {r["recommended_action"] for r in result["exceptions"]} == {"inspect_report"}


@pytest.mark.parametrize("bad", [None, {}, [], "broken", {"summary": {}},
    {"summary": {"segments_total": 0}, "per_segment": []}])
def test_missing_malformed_partial(bad):
    result = exception_queue(bad)
    assert result["summary"]["quality_status"] == "not_evaluated"
    assert [(r["code"], r["scope"], r["segment_ids"]) for r in result["exceptions"]] == [
        ("invalid_evidence", "project", [])]


def test_inconsistent_report_and_verdict(report):
    report["summary"]["segments_ok"] = 99
    assert exception_queue(report)["exceptions"][0]["code"] == "invalid_evidence"
    report["summary"]["segments_ok"] = 100
    for verdict in (StrictQualityVerdict("fail"), evaluate(report), {"status": "pass"}):
        assert exception_queue(report, verdict)["exceptions"][0]["code"] == "invalid_evidence"


def test_dedup_typed_ids_refs_stability_and_unknown_ids(report):
    issues(report, [{"id": 1, "shift_s": 0.2}, {"id": 1, "shift_s": 0.3},
                    {"id": "1", "shift_s": 0.1}, {"overlap_prev_s": 0.1},
                    {"id": True, "speed_fallback": True}])
    first = exception_queue(report)
    assert first == exception_queue(json.loads(json.dumps(report)))
    rows = first["exceptions"]
    shifts = [r for r in rows if r["code"] == "shift_s"]
    assert len(shifts) == 2
    integer = next(r for r in shifts if r["segment_ids"] == [1])
    assert integer["evidence_refs"] == ["report#/per_segment/0/shift_s", "report#/per_segment/1/shift_s"]
    assert all(r["scope"] == "project" for r in rows if r["code"] in {"speed_fallback", "overlap_prev_s"})
    ids = {r["id"] for r in rows}
    report["per_segment"].reverse()
    assert ids == {r["id"] for r in exception_queue(report)["exceptions"]}


def test_pure_and_legacy_unchanged(report, monkeypatch):
    import builtins
    import socket
    issues(report, [{"id": "a", "atempo": 1.1, "postprocess_fallback": True}])
    before = copy.deepcopy(report)
    old_verdict = evaluate(report).to_dict()
    old_rank = worst_segments(report["per_segment"])

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected IO")

    monkeypatch.setattr(builtins, "open", forbidden)
    monkeypatch.setattr(socket, "socket", forbidden)
    result = exception_queue(report)
    assert report == before
    assert evaluate(report).to_dict() == old_verdict
    assert worst_segments(report["per_segment"]) == old_rank
    assert {r["code"] for r in result["exceptions"]} == {"atempo", "postprocess_fallback", "quality_warn"}
