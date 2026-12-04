from copy import deepcopy

from autodub.script_storyboard import build_storyboard, compress_script


def _brief():
    return {"product_name": "Tea Leaf"}


def _variant():
    return {"variant": "balanced", "status": "ready_for_review",
            "validation": {"source_wording_check": {"status": "NOT_CHECKED"}},
            "lines": [
                {"role": "hook", "text": "Reviewed hook!", "duration_s": 3.0},
                {"role": "proof", "text": "User supplied detail", "duration_s": 4.0},
                {"role": "proof", "text": "Second detail, verbatim.", "duration_s": 4.0},
                {"role": "custom", "text": "Keep this too", "duration_s": 3.0}]}


def test_compress_preserves_every_line_and_duplicate_role_without_mutation():
    variant = _variant()
    original = deepcopy(variant)
    result = compress_script(_brief(), variant)
    assert result["status"] == "ready_for_review"
    assert result["duration_s"] == 14
    assert result["lines"] == original["lines"]
    assert result["omitted_source_lines"] == []
    assert variant == original
    assert result["validation"]["invented_proof"] is None


def test_storyboard_has_scene_contract_and_propagates_review():
    short = compress_script(_brief(), _variant())
    board = build_storyboard(short)
    assert board["schema"] == "voxdub.product-storyboard.v1"
    assert board["status"] == "ready_for_review"
    assert len(board["scenes"]) == 4
    assert [s["voiceover"] for s in board["scenes"]] == [s["text"] for s in short["lines"]]
    assert board["requires_human_review"] is True
    assert board["validation"]["source_wording_check"]["status"] == "NOT_CHECKED"
    assert all(scene["source_assets_required"] is False for scene in board["scenes"])


def test_overlong_script_blocks_without_truncating():
    variant = _variant()
    short = compress_script(_brief(), variant, 5)
    assert short["status"] == "blocked"
    assert short["lines"] == variant["lines"]
    assert build_storyboard(short)["status"] == "blocked"


def test_blocked_input_cannot_become_reviewable():
    variant = _variant()
    variant["status"] = "blocked"
    variant["validation"]["errors"] = ["Forbidden claim"]
    short = compress_script(_brief(), variant)
    board = build_storyboard(short)
    assert short["status"] == board["status"] == "blocked"
    assert "Forbidden claim" in board["validation"]["errors"]


def test_missing_timing_or_status_blocks_legacy_input():
    for key in ("status", "duration_s"):
        variant = _variant()
        if key == "status":
            variant.pop(key)
        else:
            variant["lines"][0].pop(key)
        assert build_storyboard(compress_script(_brief(), variant))["status"] == "blocked"


def test_empty_script_blocks_and_invalid_limit_rejected():
    assert build_storyboard({})["status"] == "blocked"
    for limit in (0, -1, float("nan"), float("inf")):
        try:
            compress_script(_brief(), _variant(), limit)
        except ValueError:
            pass
        else:
            raise AssertionError("Invalid duration limit accepted")
