"""Explicit editable flow sidecar and opt-in review handoff, never approval.

Caller must validate against CURRENT independently held parents before displaying
or editing. Hashes establish consistency, not authenticity. No persistence, GUI,
source copying or automatic evidence grounding is added. Review handoff requires
caller grounding and the existing independent session evidence confirmations.
"""
import copy

from . import guided_script_session as g
from .guided_script_flow_preview import validate_flow_preview
from .product_brief import normalize_product_brief
from .script_generator import ScriptLine, _validate_lines

SCHEMA = 'guided-script-flow-working-draft-v1'


def _finish(value, brief):
    value = copy.deepcopy(value)
    value.pop('draft_hash', None)
    value['content_required'] = any(not x['text'].strip() for x in value['lines'])
    value['validation_errors'] = _validate_lines(
        [ScriptLine(x['role'], x['text'], x['duration_s']) for x in value['lines']],
        normalize_product_brief(brief))
    g._tree(value)
    if len(g._json(value)) > g.MAX_BYTES:
        raise ValueError('working_draft_cap')
    return g._sealed(value, 'draft_hash')


def create_flow_draft(preview, session, attachment, brief, *, intent, fill_content=False):
    """Explicit conversion only for brand_rewrite; preserve every validated slot.

    Empty/unsupported roles are representable here but cannot enter script review.
    No H2 reference is converted into a trusted evidence reference. Durations are
    budgets, never an assertion of speech fit. Existing generator remains intact.
    """
    fresh = validate_flow_preview(preview, session, attachment, brief,
                                  intent=intent, fill_content=fill_content)
    lines = []
    for slot in fresh['slots']:
        lines.append(dict(line_id=f"line-{slot['index']:04d}", role=slot['role'], text=slot['text'],
            duration_s=slot['duration_s'], source_structure_only=True,
            content_required=slot['content_required'],
            brief_references=copy.deepcopy(slot.get('brief_references', [])),
            content_origin=slot.get('content_reason', 'structural_only'),
            trace=dict(beat_index=slot['index'], role=slot['role'],
                       generator_role=slot['generator_role'],
                       start_s=slot['start_s'], end_s=slot['end_s'],
                       evidence_status=slot['evidence_status'],
                       brief_references=copy.deepcopy(slot.get('brief_references', [])),
                       preview_hash=fresh['preview_hash'],
                       **copy.deepcopy(fresh['dependencies']))))
    return _finish(dict(schema=SCHEMA, status='editable_draft',
        dependencies=copy.deepcopy(fresh['dependencies']), preview_hash=fresh['preview_hash'],
        verified=False, confirmed=False, active_approval=False, export_ready=False,
        report=None, approval=None, proof_status='USER_DECLARED_NOT_VERIFIED',
        reasons=copy.deepcopy(fresh['reasons']), brief_validation=copy.deepcopy(fresh['brief_validation']),
        lines=lines, edits=[]), brief)


def _apply(value, edit, brief):
    g._fields(edit, 'index text duration_s parent_hash')
    if edit['parent_hash'] != value['draft_hash']:
        raise ValueError('stale_draft_edit')
    g._integer(edit['index'], 0, len(value['lines']) - 1)
    g._text(edit['text'], True)
    g._number(edit['duration_s'], 86400)
    if edit['duration_s'] <= 0:
        raise ValueError('positive duration required')
    value = copy.deepcopy(value)
    line = value['lines'][edit['index']]
    # Match existing editor semantics: manual text/duration update invalidates
    # review. Original brief projection refs stay in trace, never ground new text.
    line.update(ScriptLine(line['role'], edit['text'], edit['duration_s']).to_dict())
    line.update(content_required=not edit['text'].strip(), brief_references=[],
                content_origin='user_edit_unreviewed')
    value['edits'].append(copy.deepcopy(edit))
    return _finish(value, brief)


def validate_flow_draft(draft, preview, session, attachment, brief, *, intent,
                        fill_content=False):
    """Rebuild from validated parents and replay bounded explicit edits.

    Reject stale parents, unknown fields, false approval flags and modified trace.
    No archived report or approval can survive; no state is restored implicitly.
    """
    g._tree(draft)
    if len(g._json(draft)) > g.MAX_BYTES:
        raise ValueError('working_draft_cap')
    if type(draft) is not dict or type(draft.get('edits')) is not list or len(draft['edits']) > 1000:
        raise ValueError('bounded draft edits required')
    fresh = create_flow_draft(preview, session, attachment, brief, intent=intent,
                              fill_content=fill_content)
    for edit in draft['edits']:
        fresh = _apply(fresh, edit, brief)
    if g._hash(fresh) != g._hash(draft):
        raise ValueError('stale_or_invalid_flow_draft')
    return fresh


def edit_flow_draft(draft, preview, session, attachment, brief, *, intent,
                    index, text, expected_draft_hash, duration_s=None, fill_content=False):
    """Detached optimistic edit; leaves claim errors visible and never approves."""
    fresh = validate_flow_draft(draft, preview, session, attachment, brief,
                                intent=intent, fill_content=fill_content)
    if fresh['draft_hash'] != expected_draft_hash:
        raise ValueError('stale_draft_edit')
    g._integer(index, 0, len(fresh['lines']) - 1)
    if len(fresh['edits']) >= 1000:
        raise ValueError('bounded draft edits required')
    return _apply(fresh, dict(index=index, text=text,
        duration_s=fresh['lines'][index]['duration_s'] if duration_s is None else duration_s,
        parent_hash=expected_draft_hash), brief)


def handoff_flow_review(draft, preview, session, attachment, brief, *, intent,
                        grounding, fill_content=False, evidence_confirmation=None):
    """Explicit pure handoff to the existing review contract, never approval.

    Grounding uses build_review's line indices, refs and claim inventory; no
    reference is inferred from a beat or brief projection. Only independently
    confirmed current session evidence is eligible. Invalid parents raise;
    incomplete content/mapping returns blocked with no usable script candidate.
    Source intervals remain budgets, not measured speech fit.
    """
    from .script_review import build_review

    fresh = validate_flow_draft(draft, preview, session, attachment, brief,
                                intent=intent, fill_content=fill_content)
    reviewed_session = session
    if evidence_confirmation is not None:
        g._fields(evidence_confirmation, 'selections reviewer note expected_session_hash')
        reviewed_session = g.confirm_records(session, **evidence_confirmation)
    result = dict(status='blocked', script=None, report=None, approval=None,
        active_approval=False, export_ready=False, verified=False, confirmed=False,
        proof_status=fresh['proof_status'], reasons=copy.deepcopy(fresh['reasons']),
        provenance=dict(draft_hash=fresh['draft_hash'], preview_hash=fresh['preview_hash'],
            dependencies=copy.deepcopy(fresh['dependencies']),
            lines=[dict(line_id=x['line_id'], trace=copy.deepcopy(x['trace']))
                   for x in fresh['lines']]), errors=[])
    errors = result['errors']
    if not fresh['lines'] or fresh['content_required']:
        errors.append('complete nonempty draft content required')
    errors.extend(fresh['validation_errors'])
    errors.extend(fresh['brief_validation']['errors'])
    lines = []
    for i, line in enumerate(fresh['lines']):
        trace = line['trace']
        if trace['generator_role'] is None:
            errors.append(f'line {i}: unsupported role {line["role"]}; no review role mapping')
        if line['duration_s'] > trace['end_s'] - trace['start_s']:
            errors.append(f'line {i}: duration exceeds source interval budget')
        lines.append(ScriptLine(trace['generator_role'], line['text'], line['duration_s']).to_dict())
    if errors:
        return result
    script = dict(status='ready_for_review', requires_human_review=True, lines=lines)
    # build_review owns the exact mapping/evidence/claim validation and lexical
    # screening. Do not synthesize records or activate archived confirmations.
    try:
        report = build_review(script, brief, g.evidence_projection(reviewed_session), grounding)
    except ValueError as exc:
        errors.append(str(exc))
        return result
    result['report'] = report
    errors.extend(report['errors'])
    if report['status'] == 'ready_for_user_review':
        result.update(status='ready_for_user_review', script=script)
    return copy.deepcopy(result)
