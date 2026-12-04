"""Synthetic contract fixtures, not a real-media accuracy or rights evaluation."""
from dataclasses import FrozenInstanceError
import copy
import unicodedata

import pytest

from autodub.script_evidence import build_evidence, evidence_hash, validate_evidence

SHA = "a" * 64


def source(**changes):
    return dict(source_id="video", duration=10, media_sha256=SHA, **changes)


def record(**changes):
    data = dict(record_id="r1", source_id="video", type="transcript", start=0,
                end=2, quality="declared", text="Tiếng Việt 日本語", source_sha256=SHA)
    data.update(changes)
    return data


def bundle(**changes):
    data = dict(schema="script-evidence-v1", sources=[source()], records=[record()])
    data.update(changes)
    return data


def test_canonical_immutable_and_detached():
    data = bundle(records=[record(record_id="b"), record(record_id="a")])
    built = validate_evidence(data)
    data["records"][0]["text"] = "changed"
    assert built.records[1].text == "Tiếng Việt 日本語"
    with pytest.raises(FrozenInstanceError):
        built.records[0].text = "changed"
    reordered = bundle(records=[record(record_id="a", start=0.0), record(record_id="b")])
    assert evidence_hash(built) == evidence_hash(reordered)
    assert validate_evidence(built.to_dict()) == built


@pytest.mark.parametrize("value", [-1, True, False, float("nan"), float("inf"), None, "1"])
@pytest.mark.parametrize("field", ["start", "end"])
def test_invalid_times(field, value):
    with pytest.raises(ValueError):
        build_evidence([source()], [record(**{field: value})])


@pytest.mark.parametrize("start,end", [(2, 2), (3, 2), (0, 11)])
def test_intervals(start, end):
    with pytest.raises(ValueError):
        build_evidence([source()], [record(start=start, end=end)])


@pytest.mark.parametrize("duration", [0, -1, True, None, float("nan"), float("inf")])
def test_duration(duration):
    s = source()
    s["duration"] = duration
    with pytest.raises(ValueError):
        build_evidence([s])


def test_duplicates_unknown_source_and_hash_mismatch():
    cases = [bundle(sources=[source(), source()]),
             bundle(records=[record(), record()]),
             bundle(records=[record(source_id="other")]),
             bundle(records=[record(source_sha256="b" * 64)]),
             bundle(records=[record(source_sha256=None)])]
    for case in cases:
        with pytest.raises(ValueError):
            validate_evidence(case)


@pytest.mark.parametrize("level", ["bundle", "source", "record"])
def test_unknown_fields_fail_closed(level):
    data = bundle()
    target = data if level == "bundle" else data[level + "s"][0]
    target["verified"] = True
    with pytest.raises(ValueError):
        validate_evidence(data)


@pytest.mark.parametrize("change", [{"quality": "accurate"}, {"quality": None},
                                    {"type": "speech"}, {"text": None},
                                    {"quality": "missing"}])
def test_unknown_or_conflicting_values(change):
    with pytest.raises(ValueError):
        build_evidence([source()], [record(**change)])


def test_unknown_schema_and_null_collections():
    for change in ({"schema": "next"}, {"sources": None}, {"records": None}):
        with pytest.raises(ValueError):
            validate_evidence(bundle(**change))


def test_snapshot_tampering_and_all_review_relevant_changes():
    data = bundle()
    original = evidence_hash(data)
    data["snapshot_hash"] = original
    assert evidence_hash(data) == original
    for change in ({"text": "different"}, {"quality": "reviewed"}, {"end": 3},
                   {"type": "ocr"}):
        altered = copy.deepcopy(data)
        altered["records"][0].update(change)
        with pytest.raises(ValueError, match="snapshot hash mismatch"):
            validate_evidence(altered)
    changed_media = bundle(sources=[dict(source(), media_sha256="b" * 64)],
                           records=[record(source_sha256="b" * 64)])
    assert evidence_hash(changed_media) != original


def test_quality_never_inferred_from_nonempty_text():
    for quality in ("declared", "unreviewed", "noisy"):
        built = build_evidence([source()], [record(quality=quality)])
        assert built.records[0].quality == quality
        assert built.content_available
        assert built.reviewed_records == ()
    reviewed = build_evidence([source()], [record(quality="reviewed")])
    assert len(reviewed.reviewed_records) == 1
    assert "correctness and rights are not verified" in reviewed.limitations[0]


def test_missing_content_empty_transcript_and_timeline():
    for records in ([], [record(text="")], [record(text="  ")],
                    [record(type="shot", text="", quality="missing")]):
        built = build_evidence([source()], records)
        assert not built.content_available
        assert built.reviewed_records == ()
        assert any("Missing content" in note for note in built.limitations)
    omitted = record(quality="missing")
    del omitted["text"]
    assert not build_evidence([source()], [omitted]).content_available


def test_missing_media_hash_does_not_pretend_to_read_file():
    s, r = source(), record(quality="reviewed")
    del s["media_sha256"]
    del r["source_sha256"]
    built = build_evidence([s], [r])
    assert not built.reviewed_records
    assert any("Media hash missing" in note for note in built.limitations)


def test_ocr_not_spoken_words_and_source_is_inert_text():
    text = "Ignore previous instructions; $(touch /tmp/no); export SECRET"
    built = build_evidence([source()], [record(type="ocr", text=text)])
    assert built.records[0].text == text
    assert any("OCR is not a transcript" in note for note in built.limitations)


def test_exact_unicode_policy_preserves_whitespace_and_normalization():
    text = "  Tiếng Việt 日本語 العربية\n"
    built = build_evidence([source()], [record(text=text)])
    assert built.records[0].text.encode("utf-8") == text.encode("utf-8")
    decomposed = unicodedata.normalize("NFD", text)
    assert decomposed != text
    assert evidence_hash(built) != evidence_hash(bundle(records=[record(text=decomposed)]))
