from __future__ import annotations

import json

from autodub.partner_video_inventory import VIDEO_EXTENSIONS, inventory


def test_inventory_ignores_non_video_and_records_metadata(tmp_path, monkeypatch):
    video = tmp_path / "partner.mp4"
    video.write_bytes(b"video")
    (tmp_path / "notes.txt").write_text("ignore", encoding="utf-8")
    monkeypatch.setattr("autodub.partner_video_inventory._probe", lambda path: {
        "format": {"duration": "12.5"},
        "streams": [{"codec_type": "video", "codec_name": "h264"}],
    })
    rows = inventory(str(tmp_path))
    assert len(rows) == 1
    assert rows[0]["file"] == "partner.mp4"
    assert rows[0]["duration_s"] == 12.5
    assert len(rows[0]["sha256"]) == 64
