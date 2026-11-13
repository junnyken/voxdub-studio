import json

from autodub.marketing_release_gate import release_check


def test_release_gate_stays_blocked_without_human_approval(tmp_path):
    video = tmp_path / "preview.mp4"; video.write_bytes(b"x")
    quality = tmp_path / "quality.json"; quality.write_text(json.dumps({"ready_for_release": True}))
    meta = tmp_path / "meta.json"; meta.write_text(json.dumps({
        "source_partner_assets_used": False, "offer_used": "offer", "requires_review": ["brand"]
    }))
    result = release_check(video_path=str(video), quality_path=str(quality), metadata_path=str(meta))
    assert result["ready_for_release"] is False
    assert result["status"] == "blocked"


def test_release_gate_passes_with_approval(tmp_path):
    video = tmp_path / "preview.mp4"; video.write_bytes(b"x")
    quality = tmp_path / "quality.json"; quality.write_text(json.dumps({"ready_for_release": True}))
    meta = tmp_path / "meta.json"; meta.write_text(json.dumps({
        "source_partner_assets_used": False, "offer_used": "offer", "requires_review": ["brand"]
    }))
    result = release_check(video_path=str(video), quality_path=str(quality), metadata_path=str(meta),
                           approved_by="Marketing", review_note="Đã duyệt preview nội bộ")
    assert result["ready_for_release"] is True
    assert result["status"] == "passed"
