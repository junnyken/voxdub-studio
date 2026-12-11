"""Pure bridge checks against the real review and export gates."""
import copy

import pytest

from autodub import guided_script_flow_draft as d
from autodub import guided_script_session as g
from autodub.script_review import build_review, validate_approval
from autodub.script_template_adapter import adapt_reviewed_script
from tests.test_guided_script_flow import session, artifact
from tests.test_guided_script_flow_draft import inputs
from tests.test_guided_script_session import confirm, revise


def setup(session, artifact, *, confirmed=True, fill=True):
    if confirmed:
        session = confirm(session)
    args, kw = inputs(session, artifact, fill)
    draft = d.create_flow_draft(*args, **kw)
    grounding = {0: {'refs': ['brief:product_name', 'evidence:speech'],
                     'claims': [{'text': args[3]['product_name'], 'brief_field': 'product_name'}]}}
    return draft, args, dict(kw, grounding=grounding)


def test_complete_candidate_reaches_real_review_unapproved(session, artifact):
    draft, args, kw = setup(session, artifact)
    before = copy.deepcopy((draft, args, kw))
    candidate = d.handoff_flow_review(draft, *args, **kw)
    assert candidate['status'] == 'ready_for_user_review'
    assert candidate['report'] == build_review(candidate['script'], args[3],
                                              g.evidence_projection(args[1]), kw['grounding'])
    assert candidate['report']['claims'][0]['status'] == 'USER_DECLARED_NOT_VERIFIED'
    assert candidate['proof_status'] == 'USER_DECLARED_NOT_VERIFIED'
    assert not any(candidate[k] for k in ('active_approval', 'export_ready', 'verified', 'confirmed'))
    assert candidate['approval'] is None
    assert candidate['provenance']['draft_hash'] == draft['draft_hash']
    assert candidate['provenance']['lines'][0]['trace'] == draft['lines'][0]['trace']
    assert 'artifact_has_no_verified_source_identity' in candidate['reasons']
    with pytest.raises(ValueError):
        validate_approval(None, candidate['script'], args[3], g.evidence_projection(args[1]))
    with pytest.raises(ValueError):
        adapt_reviewed_script(candidate['script'], args[3], g.evidence_projection(args[1]),
                              None, {}, {}, asset_root='.')
    assert (draft, args, kw) == before


@pytest.mark.parametrize('case', ['structural', 'empty', 'unknown', 'unsupported', 'claims',
                                  'budget', 'missing_mapping', 'bad_ref', 'unbound_claim',
                                  'unconfirmed', 'copy'])
def test_block_conditions(session, artifact, case):
    if case in ('unknown', 'unsupported'):
        artifact['beats'][0]['beatType'] = 'unknown' if case == 'unknown' else 'demonstration'
    draft, args, kw = setup(session, artifact, confirmed=case != 'unconfirmed',
                            fill=case != 'structural')
    if case in ('empty', 'claims', 'budget', 'unknown', 'unsupported', 'copy'):
        text = {'empty': '', 'claims': 'guaranteed cure',
                'copy': 'original words original words original words original words'}.get(case, 'Manual content')
        draft = d.edit_flow_draft(draft, *args, intent=kw['intent'], fill_content=kw['fill_content'],
            index=0, text=text, expected_draft_hash=draft['draft_hash'],
            duration_s=4 if case == 'budget' else None)
    if case == 'missing_mapping':
        kw['grounding'] = {}
    elif case == 'bad_ref':
        kw['grounding'][0]['refs'] = ['evidence:beat-0']
    elif case == 'unbound_claim':
        kw['grounding'][0]['claims'][0]['text'] = 'Invented fact'
    elif case == 'copy':
        # A full eight-word overlap with independently confirmed source text.
        session = confirm(revise(args[1], text))
        draft, args, kw = setup(session, artifact, confirmed=False)
        draft = d.edit_flow_draft(draft, *args, intent=kw['intent'], fill_content=True,
            index=0, text=text, expected_draft_hash=draft['draft_hash'])
        kw['grounding'][0]['claims'] = []
    result = d.handoff_flow_review(draft, *args, **kw)
    assert result['status'] == 'blocked' and result['errors']
    assert result['script'] is None and result['approval'] is None
    if case == 'unconfirmed':
        assert result['report']['missing_sources'] == ['video']
        assert 'usable caller-reviewed evidence required for every source' in result['errors']
    if case == 'missing_mapping':
        assert 'line 0: explicit refs and claim inventory required' in result['errors']


@pytest.mark.parametrize('case', ['stale', 'false_approved', 'faithful_translation', 'unknown_field'])
def test_invalid_parents_raise(session, artifact, case):
    draft, args, kw = setup(session, artifact)
    if case == 'stale':
        args[3]['cta'] += ' changed'
    elif case == 'false_approved':
        draft['active_approval'] = True
    elif case == 'unknown_field':
        draft['unknown'] = True
    else:
        kw['intent'] = 'faithful_translation'
    with pytest.raises(ValueError):
        d.handoff_flow_review(draft, *args, **kw)
