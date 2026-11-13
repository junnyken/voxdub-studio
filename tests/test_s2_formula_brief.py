from autodub.product_brief import normalize_product_brief, validate_product_brief
from autodub.script_formula import classify_formula


def test_formula_requires_evidence_and_reports_reuse_policy():
    result = classify_formula({"transcript_available": False,
                               "summary": {"shots": 4, "shot_cuts_per_minute": 20}})
    assert result["formula"] == "timeline_only"
    assert result["confidence"] < 0.5
    assert "source wording" in result["reuse_policy"]["forbidden"]


def test_product_brief_rejects_missing_claim_inputs():
    errors = validate_product_brief({})
    assert "product_name" in errors[0]


def test_product_brief_normalizes_valid_input():
    brief = normalize_product_brief({
        "product_name": "Sản phẩm A", "category": "đồ gia dụng",
        "target_audience": "gia đình", "main_problem": "tiết kiệm thời gian",
        "key_benefits": ["Nhanh"], "proof_points": ["Có tài liệu"],
        "campaign_goal": "chuyển đổi", "cta": "Xem ngay",
        "forbidden_claims": ["Không bịa"],
    })
    assert brief["schema"] == "voxdub.product-brief.v1"
    assert brief["product_name"] == "Sản phẩm A"
