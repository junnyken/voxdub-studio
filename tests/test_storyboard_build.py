from autodub.script_storyboard import build_storyboard, compress_script


def _brief():
    return {
        "product_name": "Hệ sinh thái giải pháp số Mắt Bão",
        "brand_domain": "matbao.net",
        "target_audience": "Chủ shop online",
        "main_problem": "Phải tự tìm nhiều dịch vụ riêng",
        "key_benefits": ["Tên miền", "Hosting", "Máy chủ", "Email"],
        "proof_points": ["Thông tin công khai trên website"],
        "cta": "Khám phá tại matbao.net",
    }


def _variant():
    return {"variant": "balanced", "lines": [{"role": "hook", "text": "x"}]}


def test_compress_script_is_under_30_seconds_and_uses_three_benefits():
    result = compress_script(_brief(), _variant())
    assert result["status"] == "ready_for_review"
    assert result["duration_s"] <= 30
    assert "Tên miền; Hosting; Máy chủ." in result["lines"][2]["text"]
    assert result["validation"]["invented_proof"] is False


def test_storyboard_has_scene_contract():
    board = build_storyboard(compress_script(_brief(), _variant()))
    assert board["schema"] == "voxdub.product-storyboard.v1"
    assert len(board["scenes"]) == 5
    assert all(scene["source_assets_required"] is False for scene in board["scenes"])
