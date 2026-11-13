from autodub.script_generator import generate_scripts


def _brief():
    return {
        "product_name": "Sản phẩm A", "category": "đồ gia dụng",
        "target_audience": "gia đình", "main_problem": "tiết kiệm thời gian",
        "key_benefits": ["Nhanh", "Dễ dùng"], "proof_points": ["Tài liệu sản phẩm"],
        "campaign_goal": "chuyển đổi", "cta": "Xem thông tin chi tiết",
        "forbidden_claims": ["Không bịa số liệu"],
    }


def test_generator_creates_three_reviewable_variants_without_source_copy():
    result = generate_scripts(_brief(), {"formula": "hook-explanation-cta"})
    assert len(result["variants"]) == 3
    assert all(v["status"] == "ready_for_review" for v in result["variants"])
    assert all(v["validation"]["copy_source_wording"] is False for v in result["variants"])
    assert all(v["validation"]["invented_proof"] is False for v in result["variants"])


def test_generator_blocks_risky_claims_from_brief():
    brief = _brief()
    brief["forbidden_claims"] = ["Xem thông tin chi tiết"]
    result = generate_scripts(brief, {"formula": "hook-explanation-cta"})
    assert all(v["status"] == "blocked" for v in result["variants"])
