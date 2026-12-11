"""Offline contract tests, using real WAV-header probes where indicated.

These do not establish end-to-end media quality or provider correctness.
"""
import copy
import json
import wave

import pytest

from autodub.config import Settings
from autodub.languages import get_target
from autodub.media.audio import FALLBACKS
from autodub.media.timing import TimingReport, apply_soft_timing, plan_placements
from autodub.pipeline import DubPipeline
from autodub.quality_gate import QualityThresholds, evaluate, evaluate_strict


@pytest.fixture(autouse=True)
def no_fallbacks(monkeypatch):
    monkeypatch.setattr(FALLBACKS, "snapshot", lambda: {})


def segments():
    return [{"id": i + 1, "start": i * 5.0, "end": i * 5.0 + 4,
             "duration": 4.0, "text_vi": "Hi"} for i in range(2)]


def wav(path, duration):
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(8000)
        stream.writeframes(b"\0\0" * int(duration * 8000))


def measured(tmp_path, segs=None, missing=False, duration=1):
    segs = segs or segments()
    src = tmp_path / "src"
    src.mkdir()
    for seg in segs:
        if not missing or seg["id"] != 2:
            wav(src / f"seg_{seg['id']:05d}.wav", duration)
    _, timing = apply_soft_timing(segs, str(src), str(tmp_path / "out"), Settings())
    return segs, timing


def report(segs, timing):
    return DubPipeline._build_quality_report(get_target("vi"), segs, timing)


def strict(value, thresholds=None):
    return evaluate_strict(value, thresholds, require_measurement_evidence=True)


@pytest.mark.parametrize("duration", [0, 1])
def test_real_header_probes_certify_zero_shift_not_default_zero(tmp_path, duration):
    segs, timing = measured(tmp_path, duration=duration)
    value = report(segs, timing)
    assert timing.measurement_evidence["segments_measured"] == 2
    assert value["summary"]["max_shift_s"] == 0
    assert strict(json.loads(json.dumps(value))).status == "pass"
    unknown = report(segs, {})
    assert unknown["summary"] == value["summary"]
    assert evaluate(unknown).status == evaluate_strict(unknown).status == "pass"
    assert strict(unknown).status == "not_evaluated"
    assert not strict(unknown).passed


def test_missing_probe_not_measured_zero(tmp_path):
    segs, timing = measured(tmp_path, missing=True)
    assert timing.measurement_evidence["segments_measured"] == 1
    assert timing.measurement_evidence["status"] == "incomplete"
    assert strict(report(segs, timing)).status == "not_evaluated"


@pytest.mark.parametrize("old", [None, {}, TimingReport(segments_total=2)])
def test_old_unknown_provenance_not_silently_certified(old):
    value = report(segments(), old)
    assert evaluate_strict(value).status == "pass"
    assert strict(value).status == "not_evaluated"
    del value["measurement_evidence"]
    assert strict(value).status == "not_evaluated"


def test_arithmetic_plan_is_not_a_measurement():
    segs = segments()
    _, timing = plan_placements(segs, [1, 1])
    assert strict(report(segs, timing)).status == "not_evaluated"


@pytest.mark.parametrize("key", ["segments_total", "segments_shifted",
    "max_shift_s", "segments_compressed", "segments_overlapped", "total_overlap_s",
    "details"])
def test_partial_timing_not_certified(tmp_path, key):
    segs, timing = measured(tmp_path)
    timing = timing.to_dict()
    del timing[key]
    assert strict(report(segs, timing)).status == "not_evaluated"


@pytest.mark.parametrize("details", [None, {}, [None], [{"id": 99, "shift_s": 1}]])
def test_malformed_timing_details_not_certified(tmp_path, details):
    segs, timing = measured(tmp_path)
    timing = timing.to_dict()
    timing["details"] = details
    assert strict(report(segs, timing)).status == "not_evaluated"


@pytest.mark.parametrize("bad", [None, True, "0", -1, float("nan"),
                                 float("inf"), float("-inf")])
@pytest.mark.parametrize("key", ["max_shift_s", "total_overlap_s", "segments_shifted"])
def test_invalid_timing_metrics(tmp_path, key, bad):
    segs, timing = measured(tmp_path)
    timing = timing.to_dict()
    timing[key] = bad
    assert strict(report(segs, timing)).status == "not_evaluated"


@pytest.mark.parametrize("patch", [{"schema": "future"}, {"source": "planner"},
    {"status": "unknown"}, {"segments_measured": 1}, {"segments_measured": True},
    {"segments_total": 3}, {"segment_ids": [1, 1]}, {"segment_ids": [2, 1]}])
def test_inconsistent_provenance(tmp_path, patch):
    segs, timing = measured(tmp_path)
    timing.measurement_evidence.update(patch)
    assert strict(report(segs, timing)).status == "not_evaluated"


def test_strict_revalidates_evidence_and_summary_without_mutation(tmp_path):
    segs, timing = measured(tmp_path)
    value = report(segs, timing)
    value["summary"]["segments_shifted"] = 1
    before = copy.deepcopy(value)
    assert strict(value).status == "not_evaluated"
    assert value == before


def test_measured_shift_retains_gate_fail_and_warn(tmp_path):
    segs = segments()
    segs[1]["start"] = 0.9
    segs, timing = measured(tmp_path, segs)
    value = report(segs, timing)
    assert value["summary"]["max_shift_s"] > 0
    assert strict(value).status == "warn"
    assert strict(value, QualityThresholds(max_shift_s=0)).status == "fail"
    assert strict(value).to_dict() == evaluate(value).to_dict()


def test_empty_is_not_no_speech_success(tmp_path):
    _, timing = apply_soft_timing([], str(tmp_path), str(tmp_path / "out"), Settings())
    assert timing.measurement_evidence["status"] == "incomplete"
    assert strict(report([], timing)).status == "not_evaluated"


def test_compression_plan_cannot_be_promoted_with_probe_metadata(tmp_path):
    segs, measured_timing = measured(tmp_path)
    _, planned = plan_placements(segs, [10, 10])
    assert planned.segments_compressed > 0
    planned.measurement_evidence = measured_timing.measurement_evidence
    assert strict(report(segs, planned)).status == "not_evaluated"


def compressed_inputs(tmp_path):
    src = tmp_path / 'compressed_src'
    src.mkdir()
    for ident in (1, 2):
        wav(src / f'seg_{ident:05d}.wav', 1)
    segs = segments()
    segs[1]['start'] = 0.6
    settings = Settings(timing_max_drift_s=0, timing_min_gap_s=0.12)
    return src, segs, settings


def test_real_atempo_probes_remain_limited_before_merge(tmp_path, monkeypatch):
    import shutil
    from autodub.media import audio
    if not shutil.which('ffmpeg'):
        pytest.skip('ffmpeg not preinstalled')
    monkeypatch.setattr(audio, '_SEG_TIMEOUT_S', 10)
    src, segs, settings = compressed_inputs(tmp_path)
    out, timing = apply_soft_timing(segs, str(src), str(tmp_path / 'out'), settings)
    evidence = timing.measurement_evidence
    rows = evidence['postprocess_probes']
    actual = audio.wav_duration_s(str(tmp_path / 'out' / 'seg_00001.wav'))
    assert out == str(tmp_path / 'out')
    assert evidence['schema'] == 'autodub.timing-evidence.v2'
    assert rows[0]['output_status'] == 'atempo_succeeded'
    assert rows[0]['wav_duration_s'] == actual
    assert actual < 1
    # ffmpeg packet/window effects: requested quotient is not an actual probe.
    assert actual != 1 / 1.1
    assert rows[0]['wav_end_s'] == segs[0]['start'] + actual
    assert rows[1]['overlap_prev_with_gap_s'] == pytest.approx(
        max(0, actual + settings.timing_min_gap_s - segs[1]['start']))
    assert evidence['status'] == 'incomplete'
    assert 'resampled_frame_counts' in evidence['blocker']
    assert strict(report(segs, timing)).status == 'not_evaluated'
    # Even an accidentally promoted status cannot expand the v1 gate contract.
    evidence['status'] = 'complete'
    assert strict(report(segs, timing)).status == 'not_evaluated'


@pytest.mark.parametrize('fallback', [False, True])
def test_failed_or_missing_atempo_output_stays_unknown(tmp_path, monkeypatch, fallback):
    import shutil
    from autodub.media import audio
    def fail(src, dst, speed):
        if fallback:
            shutil.copyfile(src, dst)
        return False
    monkeypatch.setattr(audio, 'apply_atempo', fail)
    src, segs, settings = compressed_inputs(tmp_path)
    _, timing = apply_soft_timing(segs, str(src), str(tmp_path / 'out'), settings)
    row = timing.measurement_evidence['postprocess_probes'][0]
    assert row['output_status'] == 'atempo_failed'
    assert row['wav_duration_s'] == (1 if fallback else None)
    assert strict(report(segs, timing)).status == 'not_evaluated'


@pytest.mark.parametrize('bad', [None, True, -1, float('nan'), float('inf'), '1'])
def test_invalid_postprocess_probes_are_unknown(bad):
    from autodub.timing_evidence import postprocess_measurements
    evidence = postprocess_measurements([1, 2], [{'start': 0}, {'start': 1}],
                                       [bad, 1], ['atempo_failed', 'copied'], 0.12)
    assert evidence['segments_measured'] == 1
    assert evidence['postprocess_probes'][0]['wav_duration_s'] is None
    assert evidence['postprocess_probes'][0]['wav_end_s'] is None
    assert evidence['postprocess_probes'][1]['overlap_prev_with_gap_s'] is None
    assert evidence['status'] == 'incomplete'
