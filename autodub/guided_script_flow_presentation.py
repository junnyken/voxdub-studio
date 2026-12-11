"""Pure GUI boundary for CLI previews. No IO, Qt, rebinding or approvals.

Call again with current dependencies before every presentation. Hashes detect
consistency, not authenticity; user attestation and proof remain unverified.
The caller selects fill_content independently of the imported mode.
"""
import copy

from autodub import guided_script_session as g
from autodub.guided_script_flow import flow_readiness
from autodub.guided_script_flow_preview import validate_flow_preview


def present_flow_import(envelope, session, attachment, brief, *, intent, fill_content=False):
    """Return machine reason IDs and typed rows, or unavailable with no rows.

    attachment is the CURRENT independently held sidecar, never implicitly taken
    from envelope. None supports legacy sessions without silently attaching data.
    Missing text is invalid; empty text is preserved with content_required.
    """
    def blocked(reason):
        return dict(readiness='unavailable', reasons=[reason], rows=[],
                    active_approval=False, export_ready=False, verified=False)

    try:
        g._tree(envelope)
        if len(g._json(envelope)) > g.MAX_BYTES:
            return blocked('import_cap')
        g._fields(envelope, 'schema session_confirmations_reset attachment preview')
        if (envelope['schema'] != 'guided-script-flow-local-import-v1' or
                envelope['session_confirmations_reset'] is not True):
            return blocked('invalid_import_envelope')
        session = g.validate_session(session)
        g._tree(brief)
        if len(g._json(brief)) > g.MAX_BYTES:
            return blocked('brief_cap')
    except (ValueError, TypeError, KeyError):
        return blocked('invalid_import_or_session')
    state = flow_readiness(session, attachment)
    if state['readiness'] != 'review_required':
        return blocked(state['reasons'][0])
    if g._hash(envelope['attachment']) != g._hash(attachment):
        return blocked('current_attachment_mismatch')
    preview = envelope['preview']
    if type(preview) is not dict:
        return blocked('invalid_preview')
    if any(preview.get(k) is not False for k in
           ('verified', 'confirmed', 'active_approval', 'export_ready')):
        return blocked('untrusted_approval_flags')
    deps = preview.get('dependencies')
    if type(deps) is not dict:
        return blocked('preview_dependencies_missing')
    for key, expected, reason in (
        ('session_hash', session['snapshot_hash'], 'current_session_mismatch'),
        ('brief_hash', g._hash(brief), 'current_brief_mismatch'),
        ('intent', intent, 'current_intent_mismatch'),
    ):
        if deps.get(key) != expected:
            return blocked(reason)
    try:
        fresh = validate_flow_preview(preview, session, attachment, brief,
                                      intent=intent, fill_content=fill_content)
    except (ValueError, TypeError, KeyError):
        return blocked('stale_or_invalid_flow_preview')
    # Project only validated fields; no stringification of IDs, no HTML.
    rows = [copy.deepcopy(slot) for slot in fresh['slots']]
    return dict(readiness='review_required', reasons=list(fresh['reasons']), rows=rows,
                mode=fresh['mode'], total_budget_s=fresh['total_budget_s'],
                brief_validation=copy.deepcopy(fresh['brief_validation']),
                proof_status='USER_DECLARED_NOT_VERIFIED',
                active_approval=False, export_ready=False, verified=False)
