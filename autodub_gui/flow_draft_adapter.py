"""Nonvisual working-draft boundary; no Qt, IO, approval or implicit rebinding.

Every call requires independently held CURRENT parents. Returned save payloads
are detached validated drafts, not permission to write files. The editable UI
and file-dialog integration remain a separate proposal pending approval.
"""
from autodub.guided_script_flow_draft import (
    create_flow_draft, edit_flow_draft, validate_flow_draft,
)
from autodub.guided_script_flow_presentation import present_flow_import


def _parents(envelope, session, attachment, brief, options):
    presentation = present_flow_import(envelope, session, attachment, brief, **options)
    if presentation['readiness'] != 'review_required':
        raise ValueError(presentation['reasons'][0])
    return envelope['preview'], session, attachment, brief


def create_working_draft(envelope, session, attachment, brief, *, intent,
                         fill_content=False):
    options = dict(intent=intent, fill_content=fill_content)
    return create_flow_draft(*_parents(envelope, session, attachment, brief, options), **options)


def present_working_draft(draft, envelope, session, attachment, brief, *, intent,
                          fill_content=False):
    """Revalidate before presenting; retain all flags, provenance and claim errors.

    Failure raises instead of returning cached rows. Callers must clear any old
    presentation on failure, and must not reuse this result after parents change.
    """
    options = dict(intent=intent, fill_content=fill_content)
    return validate_flow_draft(draft, *_parents(envelope, session, attachment, brief, options),
                               **options)


def edit_working_line(draft, envelope, session, attachment, brief, *, intent,
                      line_id, text, expected_draft_hash, fill_content=False):
    """Text-only optimistic edit by exact stable ID; never interpret it as an index."""
    options = dict(intent=intent, fill_content=fill_content)
    parents = _parents(envelope, session, attachment, brief, options)
    fresh = validate_flow_draft(draft, *parents, **options)
    if type(line_id) is not str:
        raise ValueError('unknown stable line ID')
    indices = [i for i, line in enumerate(fresh['lines']) if line['line_id'] == line_id]
    if len(indices) != 1:
        raise ValueError('unknown stable line ID')
    return edit_flow_draft(fresh, *parents, **options, index=indices[0], text=text,
                          expected_draft_hash=expected_draft_hash)


def prepare_working_draft_save(draft, envelope, session, attachment, brief, *, intent,
                               fill_content=False):
    """Return a fresh payload for a future save-new-file caller; perform no IO.

    Caller must obtain current dependencies at save time, and preserve parent
    files. No approved save UI or persistence integration exists here yet.
    """
    return present_working_draft(draft, envelope, session, attachment, brief,
                                intent=intent, fill_content=fill_content)
