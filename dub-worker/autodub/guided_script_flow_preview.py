"""Structural preview with optional bounded brief projection; never approved.

Structural mode leaves all text empty. Explicit fill projects only supported
roles from user brief fields, screened by the existing keyword claim policy.
Hook is only the product name, not a newly composed hook. Unsupported roles
stay empty. This sidecar does not implement the archived approval contract.
"""
from autodub import guided_script_session as g
from autodub.guided_script_flow import flow_readiness
from autodub.product_brief import normalize_product_brief
from autodub.script_generator import generate_scripts, ScriptLine, _validate_lines

SCHEMA = 'guided-script-flow-preview-v1'
# Explicit mapping across the actual H2 vocabulary. None means no existing
# generator text rule, not permission to infer one from source descriptions.
ROLE_MAPPING = {
    'hook': 'hook', 'problem_context': 'problem', 'proof': 'proof', 'cta': 'cta',
    'tension': None, 'demonstration': None, 'payoff': None, 'twist': None,
    'objection': None, 'transition': None, 'unknown': None,
}


def _fill_slot(slot, brief):
    # Only user fields; no source prose, benefit templates, or inferred claims.
    field = {'hook': 'product_name', 'problem_context': 'main_problem',
             'proof': 'proof_points', 'cta': 'cta'}.get(slot['role'])
    slot['brief_references'] = []
    if field is None:
        slot['content_reason'] = 'unsupported_role'
        return
    value = brief[field]
    text = '; '.join(value) if field == 'proof_points' else value
    if not text.strip():
        slot['content_reason'] = 'missing_brief_' + field
        return
    if _validate_lines([ScriptLine(slot['generator_role'], text, slot['duration_s'])], brief):
        slot['content_reason'] = 'brief_claim_policy_blocked'
        return
    slot.update(text=text, content_required=False, content_reason='user_brief_projection',
                brief_references=([f'proof_points[{i}]' for i in range(len(value))]
                                  if field == 'proof_points' else [field]))


def build_flow_preview(session, attachment, brief_input, *, intent, fill_content=False):
    """Return unavailable or review_required, with no active approval semantics.

    Durations are source interval budgets (seconds), not speech fit estimates.
    The original array order is authoritative; overlapping/reversed chronology
    is unavailable. Repeated roles are retained and flagged, never deduplicated.
    """
    if type(fill_content) is not bool:
        raise ValueError('fill_content must be boolean')
    state = flow_readiness(session, attachment)
    reasons = list(state['reasons'])
    result = dict(schema=SCHEMA, mode='deterministic_structural_only',
                  readiness='unavailable', verified=False, confirmed=False,
                  active_approval=False, export_ready=False, content_required=True,
                  reasons=reasons, slots=[], dependencies=None)
    if fill_content:
        result['mode'] = 'deterministic_brief_projection'
    if intent != 'brand_rewrite':
        reasons.append('explicit_brand_rewrite_required')
        return result
    if state['readiness'] != 'review_required':
        return result
    # Reuse existing normalization and generator safety screening without using
    # any source prose as text, facts, proof, or a generator instruction.
    g._tree(brief_input)
    if len(g._json(brief_input)) > g.MAX_BYTES:
        raise ValueError('brief_cap')
    if fill_content:
        # Legacy coercion is retained only for structural mode.
        for field in ('product_name', 'category', 'target_audience', 'main_problem',
                      'campaign_goal', 'cta'):
            if type(brief_input.get(field)) is not str or not brief_input[field].strip():
                raise ValueError('nonempty brief text required: ' + field)
        for field in ('key_benefits', 'proof_points', 'forbidden_claims'):
            if (type(brief_input.get(field)) is not list or
                    any(type(x) is not str or not x.strip() for x in brief_input[field])):
                raise ValueError('brief text list required: ' + field)
    brief = normalize_product_brief(brief_input)
    generated = generate_scripts(brief, {'formula': 'hook-problem-solution-proof-cta'})
    errors = generated['variants'][0]['validation']['errors']
    result['dependencies'] = dict(session_hash=session['snapshot_hash'],
        attachment_hash=attachment['hash'], artifact_hash=attachment['artifact_hash'],
        brief_hash=g._hash(brief_input), intent=intent, generation_mode=result['mode'])
    result['brief_validation'] = {'claim_check': 'KEYWORD_SCREEN_ONLY',
                                 'errors': errors,
                                 'proof_check': 'USER_DECLARED_NOT_VERIFIED'}
    beats = attachment['artifact']['beats']
    previous_end = 0
    seen = set()
    for index, beat in enumerate(beats):
        if beat['startS'] < previous_end:
            reasons.append('overlapping_or_unordered_beats')
            return result
        previous_end = beat['endS']
        role = beat['beatType']
        if role in seen and 'duplicate_roles' not in reasons:
            reasons.append('duplicate_roles')
        seen.add(role)
    if any(ROLE_MAPPING[b['beatType']] is None for b in beats):
        reasons.append('roles_without_local_text_rules')
    if errors:
        reasons.append('brief_safety_errors')
    reasons.append('content_required')
    result['readiness'] = 'review_required'
    result['slots'] = [dict(index=i, role=b['beatType'],
        generator_role=ROLE_MAPPING[b['beatType']], evidence_status=b['evidenceStatus'],
        start_s=b['startS'], end_s=b['endS'], duration_s=b['endS'] - b['startS'],
        text='', content_required=True, source_structure_only=True)
        for i, b in enumerate(beats)]
    if fill_content:
        for slot in result['slots']:
            _fill_slot(slot, brief)
        result['content_required'] = any(s['content_required'] for s in result['slots'])
        if not result['content_required']:
            reasons.remove('content_required')
    result['total_budget_s'] = sum(s['duration_s'] for s in result['slots'])
    return g._sealed(result, 'preview_hash')


def validate_flow_preview(preview, session, attachment, brief_input, *, intent, fill_content=False):
    """Recompute dependencies and content in the explicitly selected mode.

    Never infer generation mode from an untrusted preview or restore approval.
    """
    fresh = build_flow_preview(session, attachment, brief_input, intent=intent, fill_content=fill_content)
    if (fresh['readiness'] != 'review_required' or
            g._hash(preview) != g._hash(fresh)):
        raise ValueError('stale_or_invalid_flow_preview')
    return fresh
