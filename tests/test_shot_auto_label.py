from autodub.shot_auto_label import fuse_boundaries


def test_fuse_marks_agreement_high_confidence():
    rows = fuse_boundaries([10.0, 20.0], [10.2, 30.0], tolerance_s=0.5)
    assert rows[0].confidence == "high_confidence"
    assert rows[0].time_s == 10.1
    assert {row.confidence for row in rows} == {"high_confidence", "rea_only", "ffmpeg_only"}


def test_fuse_empty_predictions_are_not_ground_truth():
    rows = fuse_boundaries([10.0], [])
    assert rows[0].confidence == "rea_only"
