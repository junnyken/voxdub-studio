from pathlib import Path

import pytest

from storyboard_renderer import StoryboardRenderError, render_storyboard


def test_renderer_rejects_asset_outside_approved_root(tmp_path):
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"x")
    board = {"scenes": [{"scene_id": "s1", "asset": str(outside), "duration_s": 2}]}
    path = tmp_path / "board.json"
    import json
    path.write_text(json.dumps(board), encoding="utf-8")
    with pytest.raises(StoryboardRenderError, match="ngoài"):
        render_storyboard(str(path), str(tmp_path / "out.mp4"), asset_root=str(tmp_path / "approved"))


def test_renderer_accepts_explicit_approved_asset(tmp_path):
    approved = tmp_path / "approved"
    approved.mkdir()
    asset = approved / "screen.png"
    import subprocess
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi",
                    "-i", "color=blue:s=32x32:d=1", "-frames:v", "1", str(asset)], check=True)
    board = {"scenes": [{"scene_id": "s1", "asset": str(asset), "duration_s": 2}]}
    path = tmp_path / "board.json"
    import json
    path.write_text(json.dumps(board), encoding="utf-8")
    plan = render_storyboard(str(path), str(tmp_path / "out.mp4"), asset_root=str(approved))
    assert plan["status"] == "ready_for_review"


@pytest.mark.parametrize("field,value", [("duration_s", float("nan")),
    ("duration_s", float("inf")), ("duration_s", 0), ("clip_start_s", -1),
    ("clip_end_s", 0), ("clip_end_s", float("inf"))])
def test_invalid_timing_rejected_before_output(tmp_path, field, value):
    import json
    scene = {"duration_s": 1, "asset": "missing.mp4", field: value}
    path = tmp_path / "board.json"
    path.write_text(json.dumps({"scenes": [scene]}))
    with pytest.raises(StoryboardRenderError, match="duration/clip"):
        render_storyboard(str(path), str(tmp_path / "out.mp4"), asset_root=str(tmp_path))
    assert not (tmp_path / "out.scenes").exists()
