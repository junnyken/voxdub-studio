from __future__ import annotations

import json
import os

from autodub.media.render_quality import verify_render
from autodub.rea_video_adapter import ReaVideoResult, _breakdown_path, load_breakdown


def test_verify_render_missing_file(tmp_path):
    result = verify_render(str(tmp_path / "missing.mp4"))
    assert result["ok"] is False
    assert result["exists"] is False


def test_rea_result_requires_breakdown():
    result = ReaVideoResult("/tmp/out", None, ("rea-video",), 0)
    assert result.ok is False
    assert result.to_dict()["ok"] is False


def test_breakdown_path_only_accepts_nonempty_json(tmp_path):
    (tmp_path / "breakdown.json").write_text("", encoding="utf-8")
    assert _breakdown_path(str(tmp_path)) is None
    (tmp_path / "breakdown.json").write_text(json.dumps({"shots": []}), encoding="utf-8")
    assert _breakdown_path(str(tmp_path)).endswith("breakdown.json")


def test_load_breakdown_rejects_missing_result():
    result = ReaVideoResult("/tmp/out", None, ("rea-video",), 1)
    try:
        load_breakdown(result)
    except RuntimeError as exc:
        assert "breakdown.json" in str(exc)
    else:
        raise AssertionError("missing breakdown must not become empty data")
