from __future__ import annotations

import json

from autodub.rea_video_adapter import analyze


def test_analyze_uses_content_addressed_cache(tmp_path, monkeypatch):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"video")
    cache = tmp_path / "cache"
    output = tmp_path / "out"
    calls = []
    monkeypatch.setattr("autodub.rea_video_adapter._find_cli", lambda _: "rea-video")
    monkeypatch.setattr("autodub.rea_video_adapter.subprocess.run", lambda *a, **k: calls.append(1))
    from autodub.shot_cache import cache_key, store_breakdown
    key = cache_key(str(video), rea_version="test", options={"language": "vi", "no_vlm": True})
    store_breakdown(str(cache), key, {"shots": [{"start": 0, "end": 1}]})
    result = analyze(str(video), str(output), cache_dir=str(cache), rea_version="test")
    assert result.ok is True
    assert result.stdout == "rea-video cache hit"
    assert calls == []
    assert json.loads((output / "breakdown.json").read_text())["shots"]
