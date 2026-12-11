import copy

import pytest

from autodub_gui import flow_draft_adapter as a
from autodub.guided_script_flow_presentation import present_flow_import
from tests.test_guided_script_flow_draft import inputs
from tests.test_guided_script_flow import session, artifact, attach
from tests.test_guided_script_session import revise


def context(session, artifact, fill=False):
    parents, options = inputs(session, artifact, fill)
    preview, current, attachment, brief = parents
    envelope = dict(schema='guided-script-flow-local-import-v1',
                    session_confirmations_reset=True, attachment=copy.deepcopy(attachment),
                    preview=preview)
    return (envelope, current, attachment, brief), options


@pytest.mark.parametrize('fill', [False, True])
def test_actual_preview_edit_save_payload_and_readonly_parents(session, artifact, fill):
    artifact['beats'].append(dict(startS=3, endS=6, beatType='proof', evidenceStatus='unconfirmed'))
    args, options = context(session, artifact, fill)
    before = copy.deepcopy(args)
    draft = a.create_working_draft(*args, **options)
    original = copy.deepcopy(draft)
    assert draft['lines'][0]['text'] == (args[3]['product_name'] if fill else '')
    assert draft['content_required'] is (not fill)
    edited = a.edit_working_line(draft, *args, **options, line_id='line-0000',
                                text='guaranteed cure', expected_draft_hash=draft['draft_hash'])
    saved = a.prepare_working_draft_save(edited, *args, **options)
    assert saved == a.present_working_draft(edited, *args, **options)
    assert saved['validation_errors']
    assert saved['lines'][0]['trace'] == original['lines'][0]['trace']
    assert saved['lines'][0]['content_origin'] == 'user_edit_unreviewed'
    assert saved['lines'][0]['brief_references'] == []
    assert saved['edits'][0]['parent_hash'] == draft['draft_hash']
    assert saved['proof_status'] == 'USER_DECLARED_NOT_VERIFIED'
    assert 'unconfirmed_evidence' in saved['reasons']
    assert not any(saved[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))
    assert saved['report'] is None and saved['approval'] is None
    saved['lines'][0]['text'] = 'detached'
    assert args == before and draft == original and edited['lines'][0]['text'] != 'detached'
    # Legacy read-only presentation stays unchanged after draft editing.
    view = present_flow_import(*args, **options)
    assert view['rows'][0]['text'] == before[0]['preview']['slots'][0]['text']
    empty = a.edit_working_line(edited, *args, **options, line_id='line-0000', text='',
                               expected_draft_hash=edited['draft_hash'])
    assert empty['content_required'] and empty['lines'][0]['content_required']


@pytest.mark.parametrize('change', ['session', 'brief', 'attachment', 'tamper', 'legacy', 'mode'])
def test_current_dependencies_block_every_operation(session, artifact, change):
    args, options = context(session, artifact)
    draft = a.create_working_draft(*args, **options)
    args = list(args)
    if change == 'session': args[1] = revise(session)
    if change == 'brief': args[3] = dict(args[3], cta='Changed')
    if change == 'attachment':
        altered = copy.deepcopy(artifact)
        altered['beats'][0]['endS'] = 4
        args[2] = attach(session, altered)
    if change == 'tamper': draft['lines'][0]['text'] = 'forged'
    if change == 'legacy': args[2] = None
    if change == 'mode': options['fill_content'] = True
    for operation in (a.present_working_draft, a.prepare_working_draft_save):
        with pytest.raises(ValueError): operation(draft, *args, **options)
    with pytest.raises(ValueError):
        a.edit_working_line(draft, *args, **options, line_id='line-0000', text='New',
                            expected_draft_hash=draft['draft_hash'])
    if change != 'tamper':
        with pytest.raises(ValueError): a.create_working_draft(*args, **options)


@pytest.mark.parametrize('line_id', [None, 0, True, [], '0', 'line-0', 'line-0000 ', 'line-9999'])
def test_malformed_or_unknown_stable_id(session, artifact, line_id):
    args, options = context(session, artifact)
    draft = a.create_working_draft(*args, **options)
    with pytest.raises(ValueError, match='unknown stable line ID'):
        a.edit_working_line(draft, *args, **options, line_id=line_id, text='New',
                            expected_draft_hash=draft['draft_hash'])
    with pytest.raises(ValueError, match='stale_draft_edit'):
        a.edit_working_line(draft, *args, **options, line_id='line-0000', text='New',
                            expected_draft_hash='old')
