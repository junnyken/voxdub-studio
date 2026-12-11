import copy
import json

import pytest

from autodub import guided_script_session as g
from autodub.guided_script_flow_preview import build_flow_preview
from autodub.guided_script_flow_presentation import present_flow_import
from tests.test_guided_script_flow import session, artifact, attach
from tests.test_guided_script_session import confirm, revise
from tests.test_s3_script_generator import _brief
from tests.test_cli_script_flow_preview import caller
from autodub.cli import main


def inputs(session, artifact, fill=False):
    a = attach(session, artifact)
    b = _brief()
    e = dict(schema='guided-script-flow-local-import-v1', session_confirmations_reset=True,
             attachment=a, preview=build_flow_preview(session, a, b, intent='brand_rewrite', fill_content=fill))
    return e, a, b


def present(e, s, a, b, **kwargs):
    return present_flow_import(e, s, a, b, intent=kwargs.pop('intent', 'brand_rewrite'), **kwargs)


@pytest.mark.parametrize('fill', [False, True])
def test_actual_cli_envelope(caller, fill):
    root, args = caller
    assert main(args + (['--fill-content'] if fill else [])) == 0
    e = json.loads((root / 'preview.json').read_text())
    s = g.load_session(root, 'session.json')
    before = copy.deepcopy((e, s))
    result = present(e, s, e['attachment'], _brief(), fill_content=fill)
    assert result['readiness'] == 'review_required'
    assert result['rows'] == e['preview']['slots']
    assert type(result['rows'][0]['index']) is int
    assert result['rows'][0]['text'] == (_brief()['product_name'] if fill else '')
    assert result['proof_status'] == 'USER_DECLARED_NOT_VERIFIED'
    result['rows'][0]['text'] = 'independent'
    assert (e, s) == before


@pytest.mark.parametrize('change,reason', [
    ('brief', 'current_brief_mismatch'), ('session', 'stale_evidence_revision'),
    ('confirmed', 'stale_evidence_revision'), ('intent', 'current_intent_mismatch'),
    ('attachment', 'current_attachment_mismatch'), ('legacy', 'attachment_missing')])
def test_current_dependencies(session, artifact, change, reason):
    e, a, b = inputs(session, artifact)
    intent = 'brand_rewrite'
    if change == 'brief': b['cta'] = 'changed'
    if change == 'session': session = revise(session)
    if change == 'confirmed': session = confirm(session)
    if change == 'intent': intent = 'faithful_translation'
    if change == 'legacy': a = None
    if change == 'attachment':
        artifact['beats'][0]['endS'] = 4
        a = attach(session, artifact)
    r = present(e, session, a, b, intent=intent)
    assert r['reasons'] == [reason] and r['rows'] == []


@pytest.mark.parametrize('key', ['active_approval', 'export_ready', 'verified', 'confirmed'])
def test_malicious_approval(session, artifact, key):
    e, a, b = inputs(session, artifact)
    e['preview'][key] = True
    e['preview'] = g._sealed(e['preview'], 'preview_hash')
    assert present(e, session, a, b)['reasons'] == ['untrusted_approval_flags']


@pytest.mark.parametrize('change', ['missing_text', 'tamper', 'nan', 'infinity', 'missing_content'])
def test_invalid_slot(session, artifact, change):
    e, a, b = inputs(session, artifact)
    slot = e['preview']['slots'][0]
    if change == 'missing_text': del slot['text']
    if change == 'missing_content': del slot['content_required']
    if change == 'tamper': slot['text'] = 'forged'
    if change == 'nan': slot['duration_s'] = float('nan')
    if change == 'infinity': slot['duration_s'] = float('inf')
    assert present(e, session, a, b)['rows'] == []


def test_unknown_duplicate_partial_and_missing_proof(session, artifact):
    artifact['beats'] = [dict(startS=i, endS=i+1, beatType=role, evidenceStatus='unconfirmed')
                         for i, role in enumerate(['unknown', 'unknown', 'proof'])]
    e, a, b = inputs(session, artifact, True)
    b['proof_points'] = []
    e['preview'] = build_flow_preview(session, a, b, intent='brand_rewrite', fill_content=True)
    r = present(e, session, a, b, fill_content=True)
    assert {'unknown_roles', 'duplicate_roles', 'unconfirmed_evidence'} <= set(r['reasons'])
    assert [x['index'] for x in r['rows']] == [0, 1, 2]
    assert all(x['text'] == '' and x['content_required'] for x in r['rows'])
    assert r['rows'][2]['content_reason'] == 'missing_brief_proof_points'
