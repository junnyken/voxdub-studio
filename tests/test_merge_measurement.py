"""Tiny real PCM fixtures exercise the production merge and resampler."""
import json
import wave

import numpy as np
import pytest

from autodub.media import audio
from autodub.media.merge_evidence import same_merge_output
from autodub.utils import seg_wav_path


def wav(tmp_path, ident=1, rate=8000, frames=800, value=1200):
    path = seg_wav_path(str(tmp_path), ident)
    with wave.open(path, "wb") as stream:
        stream.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        stream.writeframes(np.full(frames, value, dtype=np.int16).tobytes())
    return path


def merge(tmp_path, segments, duration=.2, **kwargs):
    evidence = {"status": "complete", "stale": True}
    path = str(tmp_path / "mix.wav")
    assert audio.merge_segments(segments, str(tmp_path), path, duration,
                                evidence=evidence, **kwargs) == path
    json.dumps(evidence, allow_nan=False)
    return path, evidence


def test_real_resample_and_legacy_bytes(tmp_path):
    wav(tmp_path)
    segments = [{"id": 1, "start": .025}]
    path, evidence = merge(tmp_path, segments)
    rate = evidence["sample_rate"]
    row, = evidence["segments"]
    assert row["decoded_resampled_frames"] == rate // 10
    assert row["placement_offset_frames"] == int(.025 * rate)
    assert row["mixed_frames"] == rate // 10
    assert row["left_clipped_frames"] == row["right_clipped_frames"] == 0
    assert evidence["mix_end_frame"] == int(.2 * rate)
    assert evidence["status"] == "complete"
    assert evidence["pcm_output_valid"]
    assert same_merge_output(evidence, path, segments)
    legacy = str(tmp_path / "legacy.wav")
    # All seven original positional parameters still work.
    assert audio.merge_segments(segments, str(tmp_path), legacy, .2, None, 0, 0) == legacy
    assert open(path, "rb").read() == open(legacy, "rb").read()
    with open(path, "ab") as stream:
        stream.write(b"changed")
    assert not same_merge_output(evidence, path, segments)
    assert not same_merge_output(evidence, legacy, segments)


@pytest.mark.parametrize("start,left,right,mixed", [(-.025,.025,0,.075), (.15,0,.05,.05)])
def test_actual_boundary_clipping(tmp_path, start, left, right, mixed):
    wav(tmp_path)
    _, evidence = merge(tmp_path, [{"id": 1, "start": start}])
    row, = evidence["segments"]
    rate = evidence["sample_rate"]
    assert evidence["status"] == "complete"
    assert row["left_clipped_frames"] == int(left * rate)
    assert row["right_clipped_frames"] == int(right * rate)
    assert row["mixed_frames"] == (row["decoded_resampled_frames"]
                                    - row["left_clipped_frames"]
                                    - row["right_clipped_frames"])
    for item in row["applied_ranges"]:
        assert item["source_start_frame"] >= 0
        assert item["mix_start_frame"] >= 0
        assert item["mix_end_frame"] <= evidence["mix_end_frame"]


@pytest.mark.parametrize("start", [-1., .3])
def test_fully_outside_is_unmeasured(tmp_path, start):
    wav(tmp_path)
    _, evidence = merge(tmp_path, [{"id": 1, "start": start}])
    assert evidence["status"] == "incomplete"
    assert evidence["segments_measured"] == 0
    assert evidence["segments"][0]["decoded_resampled_frames"] is None


@pytest.mark.parametrize("kind", ["missing", "empty", "corrupt", "none"])
def test_incomplete_missing_empty_corrupt_or_no_segments(tmp_path, kind):
    if kind == "empty":
        wav(tmp_path, frames=0)
    if kind == "corrupt":
        open(seg_wav_path(str(tmp_path), 1), "wb").write(b"not a wav")
    segments = [] if kind == "none" else [{"id": 1, "start": 0.}]
    _, evidence = merge(tmp_path, segments)
    assert evidence["status"] == "incomplete"
    assert evidence["pcm_output_valid"]
    assert evidence["segments_measured"] == 0
    assert "stale" not in evidence


def test_silent_pcm_is_measured_without_speech_claim(tmp_path):
    wav(tmp_path, value=0)
    _, evidence = merge(tmp_path, [{"id": 1, "start": 0.}])
    assert evidence["status"] == "complete"
    assert "speech" not in evidence


def test_decode_failure_propagates_incomplete(tmp_path, monkeypatch):
    wav(tmp_path)
    def fail(*args):
        raise ValueError("decoder failed")
    monkeypatch.setattr(audio, "_decode_resampled", fail)
    evidence = {"status": "complete"}
    with pytest.raises(ValueError, match="decoder failed"):
        audio.merge_segments([{"id": 1, "start": 0.}], str(tmp_path),
                             str(tmp_path / "mix.wav"), .2, evidence=evidence)
    assert evidence["status"] == "incomplete"
    assert not evidence["pcm_output_valid"]
    assert evidence["segments"][0]["status"] == "decode_failed"


@pytest.mark.parametrize("start", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_never_complete_preserves_legacy_behavior(tmp_path, start):
    wav(tmp_path)
    segments = [{"id": 1, "start": start}]
    evidence = {}
    errors = []
    for kwargs in ({}, {"evidence": evidence}):
        try:
            audio.merge_segments(segments, str(tmp_path), str(tmp_path / "mix.wav"),
                                 .2, **kwargs)
        except (ValueError, OverflowError) as exc:
            errors.append(type(exc))
        else:
            errors.append(None)
    assert errors[0] == errors[1]
    assert evidence["status"] == "incomplete"
    json.dumps(evidence, allow_nan=False)


def test_duplicate_ids_not_certified(tmp_path):
    wav(tmp_path)
    _, evidence = merge(tmp_path, [{"id": 1, "start": 0.}, {"id": 1, "start": .05}])
    assert evidence["status"] == "incomplete"


def test_actual_writes_across_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "_MERGE_BLOCK_S", 1)
    wav(tmp_path, frames=16000)
    _, evidence = merge(tmp_path, [{"id": 1, "start": -.05}], duration=1.5)
    row, = evidence["segments"]
    assert evidence["status"] == "complete"
    assert len(row["applied_ranges"]) == 2
    assert row["applied_ranges"][0]["mix_end_frame"] == row["applied_ranges"][1]["mix_start_frame"]


def test_truncated_pcm_does_not_attest_header_length(tmp_path):
    path = wav(tmp_path)
    with open(path, "r+b") as stream:
        stream.truncate(44 + 400 * 2)
    _, evidence = merge(tmp_path, [{"id": 1, "start": 0.}])
    # Count comes from decoded PCM, not the stale source WAV header.
    assert evidence["segments"][0]["decoded_resampled_frames"] == evidence["sample_rate"] // 20


def test_output_write_failure_incomplete(tmp_path, monkeypatch):
    wav(tmp_path)
    def fail(self, data):
        raise OSError("disk full")
    monkeypatch.setattr(wave.Wave_write, "writeframes", fail)
    evidence = {}
    with pytest.raises(OSError, match="disk full"):
        audio.merge_segments([{"id": 1, "start": 0.}], str(tmp_path),
                             str(tmp_path / "mix.wav"), .2, evidence=evidence)
    assert evidence["status"] == "incomplete"
    assert not evidence["pcm_output_valid"]


@pytest.mark.parametrize("condition", ["same", "changed", "absent", "changed_placement"])
def test_pipeline_report_only_for_same_merge_and_no_strict_certification(tmp_path, monkeypatch, condition):
    from autodub.config import Settings
    from autodub.languages import get_target
    from autodub.pipeline import DubPipeline
    from autodub.quality_gate import evaluate_strict
    from autodub.workdir import data_path
    from autodub.speech.tts import voices
    from autodub.text import subtitles

    wav(tmp_path)
    segments = [{"id": 1, "start": 0., "end": .1, "duration": .1,
                 "text": "hello", "text_vi": "xin chào"}]
    path, evidence = merge(tmp_path, segments)
    assert evidence["status"] == "complete"
    # Run the actual export/report path without synthesis, providers or muxing.
    monkeypatch.setattr(subtitles, "refresh_subtitles", lambda *a, **k: (None, None))
    monkeypatch.setattr(voices, "resolve", lambda *a, **k: "fixture")
    pipeline = DubPipeline(Settings(auto_clean_intermediates=False))
    monkeypatch.setattr(pipeline, "_generate_content", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_build_timing_guide", lambda *a: {})
    monkeypatch.setattr(pipeline, "_build_report", lambda *a: dict(
        total_segments=1, total_original_duration=.1, total_tts_duration=.1,
        segments_speed_adjusted=0))
    if condition == "changed":
        with open(path, "ab") as stream:
            stream.write(b"modified after measurement")
    if condition == "changed_placement":
        segments[0]["start"] = .01
    state = dict(segments=segments, merge_dir=str(tmp_path), video_path="unused",
                 merged_audio_path=path, merge_evidence=evidence,
                 skip_video=True, folder_name="fixture", lang_code="vi", audio_path=path)
    if condition == "absent":
        state.pop("merge_evidence")
    result = pipeline._export_phase(state, str(tmp_path), get_target("vi"))
    assert result.status == "completed"
    with open(data_path(str(tmp_path), "quality_report.json")) as stream:
        quality = json.load(stream)
    assert ("merge_measurement" in quality) == (condition == "same")
    if condition == "same":
        assert quality["merge_measurement"] == evidence
    assert evaluate_strict(quality, require_measurement_evidence=True).status == "not_evaluated"


def test_resampled_length_scheduling_mismatch_stays_incomplete(tmp_path, monkeypatch):
    wav(tmp_path, frames=800)  # Header selects only block zero.
    monkeypatch.setattr(audio, "_MERGE_BLOCK_S", 1)
    rate = audio._MIN_MERGE_RATE
    monkeypatch.setattr(audio, "_decode_resampled", lambda *a: np.ones((rate * 2, 1), dtype=np.int32))
    _, evidence = merge(tmp_path, [{"id": 1, "start": 0.}], duration=2.)
    row, = evidence["segments"]
    assert row["decoded_resampled_frames"] == rate * 2
    assert row["mixed_frames"] == rate
    assert row["status"] == "inconsistent_or_empty_decode"
    assert evidence["status"] == "incomplete"


def test_real_pydub_decode_fallback_is_instrumented(tmp_path, monkeypatch):
    import subprocess
    wav(tmp_path)
    monkeypatch.setattr(audio.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, b"", b"failed"))
    _, evidence = merge(tmp_path, [{"id": 1, "start": 0.}])
    assert evidence["status"] == "complete"
    # audioop fallback can round differently from ffmpeg: use its actual PCM.
    assert evidence["segments"][0]["decoded_resampled_frames"] > 0
