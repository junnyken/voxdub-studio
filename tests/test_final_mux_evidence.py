"""Owned synthetic media through the real mux; no models/providers."""
import math
import shutil
import struct
import subprocess
import wave

import pytest

from autodub.media.final_mux_evidence import capture_inputs, final_mux_evidence
from autodub.media.merge_evidence import fingerprint
from autodub.media.video import merge_video


@pytest.fixture
def media(tmp_path):
    for executable in ("ffmpeg", "ffprobe"):
        if not shutil.which(executable):
            pytest.skip(executable + " unavailable; no install")
    video, audio = tmp_path / "owned.mp4", tmp_path / "owned.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "color=c=blue:s=32x32:r=25:d=1", "-c:v", "mpeg4", "-y", str(video)],
                   check=True, capture_output=True, timeout=10)
    with wave.open(str(audio), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(i * 0.17)))
                                 for i in range(16000)))
    return str(video), str(audio), str(tmp_path / "mux.mp4")


def bounded_mux(monkeypatch, *args, **kwargs):
    # Actual merge_video subprocess/argv, with a tight fixture-only timeout cap.
    run = subprocess.run
    def bounded(*a, **kw):
        kw["timeout"] = min(kw.get("timeout", 10), 10)
        return run(*a, **kw)
    monkeypatch.setattr(subprocess, "run", bounded)
    return merge_video(*args, **kwargs)


def test_real_mux_and_old_caller(media, monkeypatch):
    video, audio, output = media
    assert bounded_mux(monkeypatch, video, audio, output) == output
    evidence = {}
    assert merge_video(video, audio, output, final_evidence=evidence) == output
    assert evidence["status"] == "consistent", evidence
    assert evidence["output"]["sha256"] == fingerprint(output)
    assert evidence["inputs"]["audio"]["sha256"] == fingerprint(audio)
    assert evidence["comparisons"]["audio"]["duration"]["within_tolerance"]
    streams = evidence["output"]["probe"]["streams"]
    assert next(s for s in streams if s["codec_type"] == "audio")["codec_name"] == "aac"
    assert next(s for s in streams if s["codec_type"] == "audio")["sample_rate"] == "16000"
    assert next(s for s in streams if s["codec_type"] == "video")["nb_frames"] == "25"
    assert "semantic_av_sync" in evidence["unevaluated"]


def test_real_missing_audio_and_mismatch(media, monkeypatch):
    video, audio, output = media
    inputs = capture_inputs(video, audio)
    assert "audio_stream_missing_or_ambiguous" in final_mux_evidence(video, inputs=inputs)["blockers"]
    bounded_mux(monkeypatch, video, audio, output)
    inputs["audio"]["probe"]["streams"][0]["duration"] = "4"
    result = final_mux_evidence(output, inputs=inputs)
    assert result["status"] == "incomplete"
    assert "audio_duration_mismatch" in result["blockers"]
    inputs["audio"]["probe"]["streams"][0]["start_time"] = "1"
    assert "audio_start_time_mismatch" in final_mux_evidence(output, inputs=inputs)["blockers"]


def test_ambiguity_and_changed_source(media, monkeypatch):
    video, audio, output = media
    inputs = capture_inputs(video, audio)
    bounded_mux(monkeypatch, video, audio, output)
    result = final_mux_evidence(output, inputs=inputs, timeline_ambiguous=True)
    assert result["status"] == "incomplete"
    assert "speed_or_retime_timeline_unverified" in result["blockers"]
    with open(audio, "ab") as stream:
        stream.write(b"changed")
    assert "audio_input_identity_unverified" in final_mux_evidence(output, inputs=inputs)["blockers"]


def test_real_speed_branch_fails_closed(media, monkeypatch):
    from autodub.media import video as video_module
    video, audio, output = media
    # Pin only encoder selection; the setpts/fps/encode/mux all run for real.
    monkeypatch.setattr(video_module, "video_codec_args",
                        lambda: ["-c:v", "mpeg4"])
    evidence = {}
    bounded_mux(monkeypatch, video, audio, output, speed=0.5, fps="25/1",
                final_evidence=evidence)
    assert evidence["status"] == "incomplete"
    assert "speed_or_retime_timeline_unverified" in evidence["blockers"]
    assert evidence["comparisons"]["video"]["duration"]["observed_s"] > 1.5


def test_missing_corrupt_skip(tmp_path):
    assert final_mux_evidence(skip_video=True)["status"] == "not_applicable"
    path = tmp_path / "bad.mp4"
    assert final_mux_evidence(str(path))["status"] == "incomplete"
    path.write_bytes(b"not media")
    assert "output_unprobeable" in final_mux_evidence(str(path))["blockers"]


def test_source_changed_during_capture_is_not_bound(tmp_path, monkeypatch):
    from autodub.media import final_mux_evidence as module
    path = tmp_path / "changing.wav"
    path.write_bytes(b"before")

    def changing_probe(source):
        path.write_bytes(path.read_bytes() + b"changed")
        return {"ok": True, "streams": []}

    monkeypatch.setattr(module, "_probe", changing_probe)
    inputs = capture_inputs(str(path), str(path))
    assert "sha256" not in inputs["audio"]
    assert "sha256" not in inputs["video"]
