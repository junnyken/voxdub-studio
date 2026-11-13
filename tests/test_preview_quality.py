from pathlib import Path

from autodub.preview_quality import quality_gate


def test_quality_gate_blocks_missing_output(tmp_path):
    result = quality_gate(str(tmp_path / "missing.mp4"))
    assert result["ready_for_release"] is False
    assert result["status"] == "blocked"


def test_quality_gate_requires_audio_and_video(tmp_path, monkeypatch):
    path = tmp_path / "preview.mp4"
    path.write_bytes(b"x")
    monkeypatch.setattr("autodub.preview_quality._probe", lambda _: {
        "format": {"duration": 23.0},
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
    })
    result = quality_gate(str(path), expected_duration_s=23.0)
    assert result["ready_for_release"] is False
    assert "thiếu audio stream" in result["errors"]
