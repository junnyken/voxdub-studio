import copy

import pytest

from autodub import guided_script_flow_draft as d
from autodub import guided_script_flow_preview as p
from autodub import guided_script_session as g
from autodub.script_review import build_review, validate_approval
from autodub.script_template_adapter import adapt_reviewed_script
from tests.test_guided_script_flow import session, artifact, attach
from tests.test_guided_script_session import revise
from tests.test_s3_script_generator import _brief


def inputs(session, artifact, fill=False):
    brief = _brief()
    attachment = attach(session, artifact)
    preview = p.build_flow_preview(session, attachment, brief, intent='brand_rewrite', fill_content=fill)
    return (preview, session, attachment, brief), dict(intent='brand_rewrite', fill_content=fill)


@pytest.mark.parametrize('fill', [False, True])
def test_conversion_edit_and_provenance(session, artifact, fill):
    artifact['beats'] += [dict(startS=3, endS=5, beatType='unknown', evidenceStatus='unavailable'),
                          dict(startS=5, endS=8, beatType='proof', evidenceStatus='unconfirmed')]
    args, kw = inputs(session, artifact, fill)
    original = copy.deepcopy(args)
    draft = d.create_flow_draft(*args, **kw)
    assert d.validate_flow_draft(draft, *args, **kw) == draft
    assert draft['content_required']
    assert draft['lines'][1]['text'] == ''
    assert draft['lines'][1]['trace']['evidence_status'] == 'unavailable'
    assert {'unknown_roles', 'unconfirmed_evidence', 'artifact_has_no_verified_source_identity'} <= set(draft['reasons'])
    for i, line in enumerate(draft['lines']):
        assert line['trace']['beat_index'] == i
        assert line['trace']['preview_hash'] == args[0]['preview_hash']
        assert line['trace']['brief_hash'] == g._hash(args[3])
        assert line['trace']['attachment_hash'] == args[2]['hash']
    edited = d.edit_flow_draft(draft, *args, **kw, index=0, text='User supplied revision',
                               expected_draft_hash=draft['draft_hash'], duration_s=4)
    assert edited['lines'][0]['text'] == 'User supplied revision'
    assert edited['lines'][0]['duration_s'] == 4
    assert edited['lines'][0]['brief_references'] == []
    assert edited['lines'][0]['trace'] == draft['lines'][0]['trace']
    assert edited['edits'][0]['parent_hash'] == draft['draft_hash']
    assert d.validate_flow_draft(edited, *args, **kw) == edited
    assert args == original and draft['edits'] == []
    assert not any(edited[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))
    assert edited['approval'] is None and edited['report'] is None
    with pytest.raises(ValueError, match='stale_draft_edit'):
        d.edit_flow_draft(edited, *args, **kw, index=0, text='', expected_draft_hash=draft['draft_hash'])
    empty = d.edit_flow_draft(edited, *args, **kw, index=0, text='', expected_draft_hash=edited['draft_hash'])
    assert empty['lines'][0]['content_required'] and empty['validation_errors']


def test_filled_supported_still_cannot_review_or_export(session, artifact):
    args, kw = inputs(session, artifact, True)
    draft = d.create_flow_draft(*args, **kw)
    assert not draft['content_required']
    assert draft['lines'][0]['text'] == args[3]['product_name']
    assert draft['lines'][0]['brief_references'] == ['product_name']
    evidence = g.evidence_projection(session)
    with pytest.raises(ValueError):
        build_review(draft, args[3], evidence, {})
    with pytest.raises(ValueError):
        validate_approval({}, draft, args[3], evidence)
    with pytest.raises(ValueError):
        adapt_reviewed_script(draft, args[3], evidence, {}, {}, {}, asset_root='.')
    edited = d.edit_flow_draft(draft, *args, **kw, index=0, text='guaranteed cure', expected_draft_hash=draft['draft_hash'])
    assert edited['validation_errors'] and edited['status'] == 'editable_draft'


@pytest.mark.parametrize('change', [
    {'active_approval': True}, {'export_ready': True}, {'verified': True},
    {'confirmed': True}, {'status': 'ready_for_review'}, {'approval': {'status': 'reviewed_by_user'}},
    {'report': {'status': 'ready_for_user_review'}}, {'unknown': True},
])
def test_tamper_even_resealed_rejected(session, artifact, change):
    args, kw = inputs(session, artifact)
    draft = d.create_flow_draft(*args, **kw)
    draft.update(change)
    draft.pop('draft_hash')
    g._sealed(draft, 'draft_hash')
    with pytest.raises(ValueError):
        d.validate_flow_draft(draft, *args, **kw)


def test_parent_edits_invalidate_even_with_new_preview(session, artifact):
    args, kw = inputs(session, artifact, True)
    draft = d.create_flow_draft(*args, **kw)
    source = copy.deepcopy(session['source'])
    source['rights']['scope'] += ' changed'
    changed_source = g.create_session(source, [r['raw'] for r in session['records']])
    changed_artifact = copy.deepcopy(artifact)
    changed_artifact['beats'][0]['endS'] = 4
    replacements = [(revise(session), args[2], args[3]),
                    (changed_source, args[2], args[3]),
                    (session, attach(session, changed_artifact), args[3]),
                    (session, args[2], dict(args[3], cta='Changed CTA'))]
    for s, a, b in replacements:
        with pytest.raises(ValueError):
            d.validate_flow_draft(draft, args[0], s, a, b, **kw)
        preview = p.build_flow_preview(s, a, b, **kw)
        with pytest.raises(ValueError):
            d.validate_flow_draft(draft, preview, s, a, b, **kw)


@pytest.mark.parametrize('intent', ['faithful_translation', 'translate', None])
def test_wrong_intent_and_legacy_missing_attachment(session, artifact, intent):
    args, kw = inputs(session, artifact)
    with pytest.raises(ValueError):
        d.create_flow_draft(*args, intent=intent)
    with pytest.raises(ValueError):
        d.create_flow_draft(args[0], session, None, args[3], **kw)


@pytest.mark.parametrize('mutation', ['preview_text', 'trace', 'text', 'edit_parent', 'evidence'])
def test_structural_tampering_and_malformed_evidence(session, artifact, mutation):
    args, kw = inputs(session, artifact)
    draft = d.create_flow_draft(*args, **kw)
    draft = d.edit_flow_draft(draft, *args, **kw, index=0, text='Manual', expected_draft_hash=draft['draft_hash'])
    if mutation == 'preview_text':
        args[0]['slots'][0]['text'] = 'forged'
    elif mutation == 'trace':
        draft['lines'][0]['trace']['evidence_status'] = 'ok_verified'
    elif mutation == 'text':
        draft['lines'][0]['text'] = 'forged'
    elif mutation == 'edit_parent':
        draft['edits'][0]['parent_hash'] = '0' * 64
    else:
        args[2]['artifact']['beats'][0]['evidenceStatus'] = 'trusted_unknown'
        args[2]['artifact_hash'] = g._hash(args[2]['artifact'])
        args[2].pop('hash')
        g._sealed(args[2], 'hash')
    with pytest.raises(ValueError):
        d.validate_flow_draft(draft, *args, **kw)
