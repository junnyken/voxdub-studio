from autodub.script_generator import generate_scripts
from autodub.script_storyboard import build_storyboard, compress_script


def _brief(product, proofs):
    return {"product_name": product, "category": "goods",
            "target_audience": "người dùng", "main_problem": "sắp xếp đồ dùng",
            "key_benefits": ["Gọn", "Dễ dùng", "Nhẹ", "Có tay cầm"],
            "proof_points": proofs, "campaign_goal": "giới thiệu",
            "cta": "Tìm hiểu thêm", "forbidden_claims": [],
            "offer": {"promotion": "NOT A PROOF"}}


def test_multibrand_no_proof_means_no_proof_scene_or_brand_leak():
    for brand in ("Tea Leaf", "Acme Tools", "Nova Bag"):
        result = generate_scripts(_brief(brand, []), {"formula": "hook-explanation-cta"})
        for variant in result["variants"]:
            short = compress_script(_brief(brand, []), variant)
            board = build_storyboard(short)
            assert board["status"] == "ready_for_review"
            assert all(s["role"] != "proof" for s in board["scenes"])
            text = str(board)
            assert brand in text
            for leak in ("matbao", "Mắt Bão", "Chủ shop", "NOT A PROOF"):
                assert leak not in text
            assert "Có tay cầm" in text


def test_supplied_proofs_preserved_verbatim_and_unverified():
    proofs = ["Catalogue: model X; 12 cm!", "Customer statement (not verified)."]
    brief = _brief("Acme", proofs)
    for variant in generate_scripts(brief, {})["variants"]:
        short = compress_script(brief, variant)
        board = build_storyboard(short)
        proof_lines = [s["voiceover"] for s in board["scenes"] if s["role"] == "proof"]
        assert proof_lines == ["Bằng chứng do người dùng cung cấp: " + "; ".join(proofs)]
        assert board["validation"]["proof_check"]["status"] == "USER_DECLARED_NOT_VERIFIED"
        assert board["requires_human_review"] is True


def test_formula_changes_roles_and_unknown_reports_fallback():
    brief = _brief("Acme", [])
    for formula, roles, status in (
        ("hook-explanation-cta", ["hook", "explanation", "cta"], "applied"),
        ("hook-problem-solution-proof-cta", ["hook", "problem", "solution", "cta"], "applied"),
        ("unrecognized", ["hook", "problem", "solution", "cta"], "template_fallback"),
    ):
        variant = generate_scripts(brief, {"formula": formula})["variants"][0]
        assert [line["role"] for line in variant["lines"]] == roles
        assert variant["formula_application"]["status"] == status
        assert variant["formula_source"] == formula


def test_blocked_generated_claim_survives_through_storyboard():
    brief = _brief("Acme", ["guaranteed cure"])
    for variant in generate_scripts(brief, {})["variants"]:
        assert variant["status"] == "blocked"
        board = build_storyboard(compress_script(brief, variant))
        assert board["status"] == "blocked"
        assert board["validation"]["errors"]


def test_cli_generate_and_storyboard_keep_existing_arguments_and_review_state():
    import contextlib
    import io
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from autodub.cli import main

    with TemporaryDirectory() as directory:
        root = Path(directory)
        brief = root / "brief.json"
        formula = root / "formula.json"
        scripts = root / "scripts.json"
        output = root / "board.json"
        brief.write_text(json.dumps(_brief("Acme", [])), encoding="utf-8")
        formula.write_text(json.dumps({"formula": "hook-explanation-cta"}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            assert main(["script-generate", "--brief", str(brief), "--formula", str(formula),
                         "--output", str(scripts)]) == 0
            assert main(["storyboard-build", "--brief", str(brief), "--scripts", str(scripts),
                         "--variant", "balanced", "--output", str(output)]) == 0
        generated = json.loads(scripts.read_text(encoding="utf-8"))
        result = json.loads(output.read_text(encoding="utf-8"))
        assert generated["requires_human_review"] is True
        assert result["short_script"]["requires_human_review"] is True
        assert result["storyboard"]["requires_human_review"] is True
        assert result["storyboard"]["status"] == "ready_for_review"


def test_risky_proof_is_blocked_without_silently_changing_it():
    proofs = ["  100% hiệu quả!  "]
    for variant in generate_scripts(_brief("Acme", proofs), {})["variants"]:
        assert variant["status"] == "blocked"
        assert proofs[0] in next(line["text"] for line in variant["lines"] if line["role"] == "proof")
        assert variant["validation"]["proof_check"]["supplied_points"] == proofs
