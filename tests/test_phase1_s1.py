from autodub.segment_shot_mapping import map_segments_to_shots
from autodub.script_analysis import analyze_script


def test_segment_mapping_preserves_timing_and_marks_cross_boundary():
    matches = map_segments_to_shots(
        [{"id": 1, "start": 0, "end": 3}, {"id": 2, "start": 3, "end": 7}],
        [{"id": "shot_001", "start": 0, "end": 5}, {"id": "shot_002", "start": 5, "end": 7}],
    )
    assert matches[0].shot_id == "shot_001"
    assert matches[1].crosses_shot_boundary is True
    assert matches[1].overlap_ratio == 0.5


def test_script_analysis_marks_roles_without_inventing_text():
    result = analyze_script([
        {"id": 1, "start": 0, "end": 2, "text": "Bạn có gặp vấn đề này?"},
        {"id": 2, "start": 2, "end": 5, "text": "Kết quả thử nghiệm đã chứng minh."},
        {"id": 3, "start": 5, "end": 6, "text": "Mua ngay!"},
    ], [{"id": "s1", "start": 0, "end": 6}])
    assert result["transcript_available"] is True
    assert result["summary"]["roles"]["hook"] == 1
    assert result["summary"]["roles"]["proof"] == 1
    assert result["summary"]["roles"]["cta"] == 1
    assert result["segments"][0]["text"] == "Bạn có gặp vấn đề này?"
