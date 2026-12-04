"""Deterministic contract fixtures, not evidence of semantic/legal accuracy."""
import pytest

from autodub.script_evidence import build_evidence
from autodub.script_review import build_review, approve_review, validate_approval


def inputs():
    script = {'status': 'ready_for_review', 'lines': [
        {'role': 'hook', 'text': 'Meet Acme', 'duration_s': 2.5},
        {'role': 'cta', 'text': 'Learn more', 'duration_s': 1.5}]}
    brief = {'product_name': 'Acme', 'cta': 'Learn more'}
    evidence = build_evidence([{'source_id': 's', 'duration': 10, 'media_sha256': 'a'*64}],
        [{'record_id': 'r', 'source_id': 's', 'type': 'transcript', 'start': 0,
          'end': 5, 'quality': 'reviewed', 'text': 'A reference about a different subject entirely',
          'source_sha256': 'a'*64}]).to_dict()
    grounding = {0: {'refs': ['brief:product_name', 'evidence:r'],
                     'claims': [{'text': 'Acme', 'brief_field': 'product_name'}]},
                 1: {'refs': ['brief:cta'], 'claims': []}}
    return script, brief, evidence, grounding


def approved():
    script, brief, evidence, grounding = inputs()
    report = build_review(script, brief, evidence, grounding)
    return script, brief, evidence, approve_review(report, script, brief, evidence,
        reviewer='caller-42', note='Reviewed all wording and declared claim inventory')


def test_explicit_approval_and_limits():
    script, brief, evidence, approval = approved()
    assert validate_approval(approval, script, brief, evidence) == approval
    assert approval['status'] == 'reviewed_by_user'
    assert approval['report']['source_check'] == 'CHECKED_LEXICAL_ONLY'
    assert approval['report']['claims'][0]['status'] == 'USER_DECLARED_NOT_VERIFIED'
    assert 'validated' not in approval


@pytest.mark.parametrize('target', ['script', 'brief', 'evidence', 'report', 'approval'])
def test_stale_or_tampered(target):
    script, brief, evidence, approval = approved()
    if target == 'script':
        script['lines'][0]['text'] += ' '
    elif target == 'brief':
        brief['cta'] += ' '
    elif target == 'evidence':
        evidence['records'][0]['text'] += ' '
    elif target == 'report':
        approval['report']['warnings'].append('tampered')
    else:
        approval['note'] += 'tampered'
    with pytest.raises(ValueError):
        validate_approval(approval, script, brief, evidence)


@pytest.mark.parametrize('reviewer,note', [(None, 'ok'), ('', 'ok'), ('  ', 'ok'),
                                         (42, 'ok'), ('caller', None), ('caller', '')])
def test_identity_and_reason_required(reviewer, note):
    s, b, e, g = inputs()
    with pytest.raises(ValueError):
        approve_review(build_review(s, b, e, g), s, b, e, reviewer=reviewer, note=note)


@pytest.mark.parametrize('quality', ['noisy', 'unreviewed', 'declared'])
def test_unusable_ocr_blocks(quality):
    s, b, e, g = inputs()
    e['records'][0].update(type='ocr', quality=quality)
    report = build_review(s, b, e, g)
    assert report['status'] == 'blocked'
    assert report['source_check'] == 'NOT_CHECKED'
    assert report['missing_sources'] == ['s']
    with pytest.raises(ValueError):
        approve_review(report, s, b, e, reviewer='human', note='waive missing reference')


def test_empty_evidence_and_missing_grounding():
    s, b, e, g = inputs()
    assert build_review(s, b, build_evidence([]), g)['status'] == 'blocked'
    assert build_review(s, b, e, {})['status'] == 'blocked'


@pytest.mark.parametrize('ref', ['brief:unknown', 'evidence:unknown', 'source:r', ''])
def test_unknown_refs(ref):
    s, b, e, g = inputs()
    g[0]['refs'] = [ref]
    if ref:
        assert build_review(s, b, e, g)['status'] == 'blocked'
    else:
        with pytest.raises(ValueError):
            build_review(s, b, e, g)


def test_source_cannot_prove_brand_claim():
    s, b, e, g = inputs()
    s['lines'][0]['text'] = 'Cures everything'
    e['records'][0]['text'] = 'Cures everything'
    g[0] = {'refs': ['evidence:r'],
            'claims': [{'text': 'Cures everything', 'brief_field': 'proof_points'}]}
    report = build_review(s, b, e, g)
    assert report['claims'][0]['status'] == 'UNBOUND'
    assert report['status'] == 'blocked'


def test_copy_normalization_cross_line_and_topic_warning():
    s, b, e, g = inputs()
    e['records'][0]['text'] = 'ONE two three four five six seven eight'
    s['lines'][0]['text'] = 'ＯＮＥ  TWO three four'
    s['lines'][1]['text'] = 'five six seven eight'
    g[0]['claims'] = []
    report = build_review(s, b, e, g)
    assert report['status'] == 'blocked' and report['copy_segments']
    s['lines'][0]['text'] = 'one two three'
    s['lines'][1]['text'] = 'different words'
    report = build_review(s, b, e, g)
    assert report['status'] == 'ready_for_user_review'
    assert report['warnings'] and not report['copy_segments']


@pytest.mark.parametrize('status', ['blocked', '', None, 'reviewed_by_user'])
def test_invalid_script_status(status):
    s, b, e, g = inputs()
    s['status'] = status
    with pytest.raises(ValueError):
        build_review(s, b, e, g)


def test_unknown_versions_and_injected_validation():
    s, b, e, g = inputs()
    report = build_review(s, b, e, g)
    report['validated'] = True
    with pytest.raises(ValueError):
        approve_review(report, s, b, e, reviewer='human', note='ok')
    s['schema'] = 'unknown'
    with pytest.raises(ValueError):
        build_review(s, b, e, g)
