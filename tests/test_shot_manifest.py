from __future__ import annotations

import json

from autodub.shot_manifest import create_manifest


def test_create_manifest_leaves_boundaries_empty(tmp_path, monkeypatch):
    source = tmp_path / "sample.mp4"
    source.write_bytes(b"fixture")
    monkeypatch.setattr("autodub.shot_manifest.duration_s", lambda path: 12.345)
    output = tmp_path / "manifest.json"
    create_manifest([str(source)], str(output))
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["videos"][0]["duration_s"] == 12.345
    assert data["videos"][0]["boundaries_s"] == []
