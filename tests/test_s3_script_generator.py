from autodub.script_generator import generate_scripts


def _brief():
    return {
        "product_name": "Sản phẩm A", "category": "đồ gia dụng",
        "target_audience": "gia đình", "main_problem": "tiết kiệm thời gian",
        "key_benefits": ["Nhanh", "Dễ dùng"], "proof_points": ["Tài liệu sản phẩm"],
        "campaign_goal": "chuyển đổi", "cta": "Xem thông tin chi tiết",
        "forbidden_claims": ["Không bịa số liệu"],
    }


def test_generator_creates_three_reviewable_variants_with_honest_unverified_states():
    result = generate_scripts(_brief(), {"formula": "hook-explanation-cta"})
    assert len(result["variants"]) == 3
    assert all(v["status"] == "ready_for_review" for v in result["variants"])
    assert all(v["validation"]["copy_source_wording"] is None for v in result["variants"])
    assert all(v["validation"]["source_wording_check"]["status"] == "NOT_CHECKED" for v in result["variants"])
    assert all(v["validation"]["invented_proof"] is None for v in result["variants"])
    for variant in result["variants"]:
        assert variant["validation"]["proof_check"] == {
            "status": "USER_DECLARED_NOT_VERIFIED",
            "supplied_points": _brief()["proof_points"],
            "emitted_points": _brief()["proof_points"],
        }
        assert variant["requires_human_review"] is True


def test_generator_blocks_risky_claims_from_brief():
    brief = _brief()
    brief["forbidden_claims"] = ["Xem thông tin chi tiết"]
    result = generate_scripts(brief, {"formula": "hook-explanation-cta"})
    assert all(v["status"] == "blocked" for v in result["variants"])
