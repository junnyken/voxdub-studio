"""Local evidence contract tests; no synthesis, media IO or provider calls."""
import copy
import json

import pytest

from autodub.quality_gate import QualityThresholds, evaluate, evaluate_strict


@pytest.fixture
def current_report(monkeypatch):
    from autodub.languages import get_target
    from autodub.media.audio import FALLBACKS
    from autodub.pipeline import DubPipeline

    monkeypatch.setattr(FALLBACKS, "snapshot", lambda: {})
    segments = [{"id": i, "text_vi": "Xin chào.", "start": i * 5.0,
                 "duration": 5.0} for i in range(100)]
    return DubPipeline._build_quality_report(get_target("vi"), segments, {})


def test_current_clean_producer_report_and_optional_fields(current_report):
    assert current_report["per_segment"] == []
    minimal = {key: current_report[key] for key in ("summary", "per_segment")}
    # Only metrics actually read by the gate are mandatory.
    for key in ("segments_shifted", "segments_compressed", "segments_overlapped",
                "total_overlap_s"):
        del minimal["summary"][key]
    verdict = evaluate_strict(json.loads(json.dumps(minimal)))
    assert verdict.to_dict() == evaluate(minimal).to_dict()
    assert verdict.status == "pass" and verdict.passed


@pytest.mark.parametrize("count,expected", [(2, "warn"), (30, "fail")])
def test_complete_issue_reports_keep_normal_verdict(current_report, count, expected):
    current_report["summary"].update(segments_ok=100-count, segments_over_budget=count)
    current_report["per_segment"] = [
        {"id": i, "start": i * 5.0, "text": "test", "over_budget_chars": 5}
        for i in range(count)]
    verdict = evaluate_strict(current_report)
    assert verdict.status == expected
    assert verdict.to_dict() == evaluate(current_report).to_dict()
    assert verdict.passed == (expected != "fail")
    thresholds = QualityThresholds(max_over_budget_ratio=0.5)
    assert evaluate_strict(current_report, thresholds).to_dict() == evaluate(
        current_report, thresholds).to_dict()


@pytest.mark.parametrize("report", [None, {}, [], "broken JSON", 42,
    {"summary": {}}, {"summary": None}, {"summary": []}])
def test_missing_or_wrong_report_never_passes(report):
    verdict = evaluate_strict(report)
    assert verdict.status == "not_evaluated"
    assert not verdict.passed
    assert verdict.to_dict()["reasons"]
    assert all("regenerate quality_report.json" in r for r in verdict.reasons)


REQUIRED = ("segments_total", "segments_ok", "segments_over_budget",
            "segments_speed_fallback", "segments_postprocess_fallback", "max_shift_s")


@pytest.mark.parametrize("key", REQUIRED)
def test_partial_summary(current_report, key):
    del current_report["summary"][key]
    verdict = evaluate_strict(current_report)
    assert verdict.status == "not_evaluated" and not verdict.passed
    assert any(f"summary.{key}" in r for r in verdict.reasons)


@pytest.mark.parametrize("key", REQUIRED)
@pytest.mark.parametrize("bad", [None, "0", [], {}, True, -1, float("nan"),
                                float("inf"), float("-inf")])
def test_bad_metric_types_and_nonfinite(current_report, key, bad):
    current_report["summary"][key] = bad
    assert evaluate_strict(current_report).status == "not_evaluated"


@pytest.mark.parametrize("bad", [None, {}, "", [None], [{}]])
def test_bad_issue_list(current_report, bad):
    current_report["per_segment"] = bad
    assert evaluate_strict(current_report).status == "not_evaluated"


def test_missing_issue_list(current_report):
    del current_report["per_segment"]
    assert evaluate_strict(current_report).status == "not_evaluated"


@pytest.mark.parametrize("change", [
    {"segments_ok": 101}, {"segments_total": 0}, {"segments_ok": 99},
    {"segments_over_budget": 1}, {"segments_speed_fallback": 1},
    {"segments_postprocess_fallback": 101}, {"segments_total": 1.5}])
def test_inconsistent_counts(current_report, change):
    current_report["summary"].update(change)
    assert evaluate_strict(current_report).status == "not_evaluated"


@pytest.mark.parametrize("issue", [{"shift_s": float("nan")}, {"atempo": "1.1"},
    {"overlap_prev_s": float("inf")}, {"speed_fallback": 1},
    {"postprocess_fallback": False}, {"over_budget_chars": None}])
def test_malformed_issue_evidence(current_report, issue):
    current_report["summary"]["segments_ok"] = 99
    current_report["per_segment"] = [{"id": 1, **issue}]
    assert evaluate_strict(current_report).status == "not_evaluated"


def test_zero_segments_is_not_proof_of_valid_silent_media(current_report):
    current_report["summary"].update(segments_total=0, segments_ok=0)
    verdict = evaluate_strict(current_report)
    assert verdict.status == "not_evaluated"
    assert any("no-speech" in r for r in verdict.reasons)
    assert evaluate(current_report).status == "pass"


def test_legacy_empty_and_partial_defaults_unchanged():
    for report in (None, {}, {"summary": {}}, {"summary": {"segments_total": 2}}):
        verdict = evaluate(report)
        assert verdict.status == "pass" and verdict.passed


def test_input_not_mutated(current_report):
    before = copy.deepcopy(current_report)
    evaluate_strict(current_report)
    assert current_report == before


def test_current_producer_timing_and_fallback_reports(monkeypatch):
    from autodub.languages import get_target
    from autodub.media.audio import FALLBACKS
    from autodub.media.timing import plan_placements
    from autodub.pipeline import DubPipeline

    segments = [{"id": i, "text_vi": "Xin chào.", "start": i * 5.0,
                 "duration": 5.0} for i in range(4)]
    monkeypatch.setattr(FALLBACKS, "snapshot", lambda: {
        "atempo_failed": [0], "postprocess_failed": [1]})
    _, timing = plan_placements(segments, [8.0] * 4)
    report = DubPipeline._build_quality_report(get_target("vi"), segments, timing)
    assert report["per_segment"]
    assert evaluate_strict(report).to_dict() == evaluate(report).to_dict()
    assert evaluate_strict(report).status == "fail"
