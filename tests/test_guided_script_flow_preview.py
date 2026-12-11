import copy

import pytest

from autodub import guided_script_flow_preview as p
from tests.test_guided_script_flow import session, artifact, attach
from tests.test_guided_script_session import revise
from tests.test_s3_script_generator import _brief


def build(session, artifact, brief=None, intent='brand_rewrite'):
    return p.build_flow_preview(session, attach(session, artifact), brief or _brief(), intent=intent)


def test_distinct_structures_drive_order_roles_and_budgets(session, artifact):
    first = build(session, artifact)
    artifact['beats'] = [dict(startS=0, endS=7, beatType='cta', evidenceStatus='ok'),
                         dict(startS=7, endS=12, beatType='problem_context', evidenceStatus='ok')]
    second = build(session, artifact)
    assert [(x['role'], x['duration_s']) for x in first['slots']] == [('hook', 3)]
    assert [(x['generator_role'], x['duration_s']) for x in second['slots']] == [('cta', 7), ('problem', 5)]
    assert second['total_budget_s'] == 12
    for result in (first, second):
        assert result['readiness'] == 'review_required'
        assert result['mode'] == 'deterministic_structural_only'
        assert not any(result[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))
        assert all(x['text'] == '' and x['content_required'] for x in result['slots'])


@pytest.mark.parametrize('role', sorted(p.ROLE_MAPPING))
def test_all_h2_roles_and_partial_evidence_retained(session, artifact, role):
    artifact['beats'][0].update(beatType=role, evidenceStatus='unconfirmed')
    result = build(session, artifact)
    assert result['slots'][0]['role'] == role
    assert result['slots'][0]['generator_role'] == p.ROLE_MAPPING[role]
    assert result['slots'][0]['evidence_status'] == 'unconfirmed'
    assert 'unconfirmed_evidence' in result['reasons']
    if role == 'unknown':
        assert 'unknown_roles' in result['reasons']


def test_duplicate_missing_invalid_and_order(session, artifact):
    artifact['beats'].append(dict(startS=3, endS=5, beatType='hook', evidenceStatus='no_text'))
    result = build(session, artifact)
    assert 'duplicate_roles' in result['reasons'] and len(result['slots']) == 2
    artifact['beats'][1]['startS'] = 2
    assert build(session, artifact)['readiness'] == 'unavailable'
    for change in ({'beatType': None}, {'endS': float('nan')}, {'beatType': 'unsupported'}):
        bad = copy.deepcopy(artifact)
        bad['beats'][0].update(change)
        with pytest.raises(ValueError):
            build(session, bad)


def test_wrong_intent_and_stale_dependencies(session, artifact):
    envelope = attach(session, artifact)
    brief = _brief()
    preview = p.build_flow_preview(session, envelope, brief, intent='brand_rewrite')
    assert p.validate_flow_preview(preview, session, envelope, brief, intent='brand_rewrite') == preview
    assert build(session, artifact, intent='translate')['readiness'] == 'unavailable'
    changed_brief = dict(brief, cta='Different CTA')
    changed_artifact = copy.deepcopy(artifact)
    changed_artifact['beats'][0]['endS'] = 4
    for s, a, b, intent in [(revise(session), envelope, brief, 'brand_rewrite'),
                           (session, attach(session, changed_artifact), brief, 'brand_rewrite'),
                           (session, envelope, changed_brief, 'brand_rewrite'),
                           (session, envelope, brief, 'translate')]:
        with pytest.raises(ValueError, match='stale_or_invalid'):
            p.validate_flow_preview(preview, s, a, b, intent=intent)
    preview['slots'][0]['text'] = 'tampered'
    with pytest.raises(ValueError):
        p.validate_flow_preview(preview, session, envelope, brief, intent='brand_rewrite')


def test_source_prose_never_used_and_brief_safety_retained(session, artifact):
    artifact['beats'][0]['spokenPatternAbstractVi'] = 'SOURCE SECRET PROOF cure miracle'
    brief = dict(_brief(), cta='guaranteed cure')
    result = build(session, artifact, brief)
    assert 'brief_safety_errors' in result['reasons']
    assert 'SOURCE SECRET' not in str(result)
    assert result['slots'][0]['text'] == ''
    assert session['active_confirmations'] == []


@pytest.mark.parametrize('role', sorted(p.ROLE_MAPPING))
def test_opt_in_projection_roles(session, artifact, role):
    artifact['beats'][0].update(beatType=role, evidenceStatus='unconfirmed',
                              spokenPatternAbstractVi='SOURCE miracle proof')
    brief = _brief()
    result = p.build_flow_preview(session, attach(session, artifact), brief,
                                  intent='brand_rewrite', fill_content=True)
    slot = result['slots'][0]
    expected = {'hook': brief['product_name'], 'problem_context': brief['main_problem'],
                'proof': '; '.join(brief['proof_points']), 'cta': brief['cta']}
    assert slot['text'] == expected.get(role, '')
    assert slot['content_required'] == (role not in expected)
    assert slot['content_reason'] == ('user_brief_projection' if role in expected else 'unsupported_role')
    assert slot['brief_references'] == ({'hook': ['product_name'],
        'problem_context': ['main_problem'], 'proof': ['proof_points[0]'],
        'cta': ['cta']}.get(role, []))
    assert slot['evidence_status'] == 'unconfirmed'
    assert 'SOURCE' not in str(result)
    assert result['readiness'] == 'review_required'
    assert not any(result[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))


@pytest.mark.parametrize('points,reason', [([], 'missing_brief_proof_points'),
    (['guaranteed cure'], 'brief_claim_policy_blocked'),
    (['Không bịa số liệu'], 'brief_claim_policy_blocked')])
def test_missing_or_risky_proof_never_falls_back_to_source(session, artifact, points, reason):
    artifact['beats'][0].update(beatType='proof', spokenPatternAbstractVi='SOURCE proof 100%')
    result = p.build_flow_preview(session, attach(session, artifact),
        dict(_brief(), proof_points=points), intent='brand_rewrite', fill_content=True)
    slot = result['slots'][0]
    assert slot['text'] == '' and slot['content_required']
    assert slot['content_reason'] == reason and slot['brief_references'] == []


@pytest.mark.parametrize('fill', [False, True])
def test_both_modes_bind_dependencies_content_and_mode(session, artifact, fill):
    envelope = attach(session, artifact)
    brief = _brief()
    kwargs = dict(intent='brand_rewrite', fill_content=fill)
    preview = p.build_flow_preview(session, envelope, brief, **kwargs)
    assert p.validate_flow_preview(preview, session, envelope, brief, **kwargs) == preview
    changed = copy.deepcopy(artifact)
    changed['beats'][0]['endS'] = 4
    for s, a, b in [(revise(session), envelope, brief),
                     (session, attach(session, changed), brief),
                     (session, envelope, dict(brief, cta='Another CTA'))]:
        with pytest.raises(ValueError, match='stale_or_invalid'):
            p.validate_flow_preview(preview, s, a, b, **kwargs)
    with pytest.raises(ValueError, match='stale_or_invalid'):
        p.validate_flow_preview(preview, session, envelope, brief,
                                intent='brand_rewrite', fill_content=not fill)
    preview['slots'][0]['text'] = 'tampered'
    preview = p.g._sealed(preview, 'preview_hash')
    with pytest.raises(ValueError, match='stale_or_invalid'):
        p.validate_flow_preview(preview, session, envelope, brief, **kwargs)


@pytest.mark.parametrize('change', [{'cta': ' '}, {'product_name': {}},
    {'proof_points': [{}]}, {'main_problem': None}])
def test_fill_rejects_missing_or_coerced_brief_fields(session, artifact, change):
    with pytest.raises(ValueError):
        p.build_flow_preview(session, attach(session, artifact), dict(_brief(), **change),
                             intent='brand_rewrite', fill_content=True)
