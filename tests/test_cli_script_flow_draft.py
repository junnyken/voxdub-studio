import json
import os

import pytest

from autodub.cli import main
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact


@pytest.fixture
def draft_cli(caller):
    root, args = caller
    assert main(args + ['--fill-content']) == 0
    common = ['--intent', 'brand_rewrite', '--fill-content']
    for key, name in dict(session='session.json', attachment='preview.json',
                          preview='preview.json', source='source.mp4', brief='brief.json').items():
        common += ['--' + key, str(root / name)]
    def run(op, name, *extra):
        return main(['script-flow-draft', op, *common, '--output', str(root / name), *extra])
    return root, common, run


def test_create_edit_validate(draft_cli):
    root, _, run = draft_cli
    before = {p: p.read_bytes() for p in root.iterdir()}
    assert run('create', 'draft.json') == 0
    initial = json.loads((root / 'draft.json').read_text())
    assert initial['lines'][0]['line_id'] == 'line-0000'
    assert run('edit', 'edited.json', '--draft', str(root / 'draft.json'),
               '--line-id', 'line-0000', '--text', 'guaranteed cure') == 0
    edited = json.loads((root / 'edited.json').read_text())
    assert edited['lines'][0]['brief_references'] == []
    assert edited['lines'][0]['line_id'] == initial['lines'][0]['line_id']
    assert edited['validation_errors']
    assert len(edited['edits']) == 1
    assert run('validate', 'checked.json', '--draft', str(root / 'edited.json')) == 0
    assert json.loads((root / 'checked.json').read_text()) == edited
    assert edited['status'] == 'editable_draft'
    assert not any(edited[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))
    assert edited['report'] is None and edited['approval'] is None
    assert all(p.read_bytes() == data for p, data in before.items())


@pytest.mark.parametrize('change', ['missing-line', 'unknown-line', 'source', 'brief', 'json',
                                    'attachment', 'preview', 'session', 'approval', 'missing-draft'])
def test_rejects_without_output(draft_cli, change):
    root, _, run = draft_cli
    assert run('create', 'draft.json') == 0
    extras = ['--draft', str(root / 'draft.json')]
    op = 'validate'
    if change in {'missing-line', 'unknown-line'}:
        op = 'edit'
        extras += ['--text', 'My text']
        if change == 'unknown-line':
            extras += ['--line-id', 'line-9999']
    elif change == 'missing-draft':
        extras = []
    elif change == 'source':
        (root / 'source.mp4').write_bytes(b'other')
    elif change == 'json':
        (root / 'draft.json').write_text('{')
    else:
        name = {'brief': 'brief.json', 'attachment': 'preview.json', 'preview': 'preview.json',
                'session': 'session.json', 'approval': 'draft.json'}[change]
        value = json.loads((root / name).read_text())
        if change == 'brief':
            value['cta'] = 'Changed'
        elif change == 'attachment':
            value['attachment']['provenance']['note'] = 'tampered'
        elif change == 'preview':
            value['preview']['slots'][0]['text'] = 'tampered'
        elif change == 'session':
            value['source']['duration'] += 1
        else:
            value['active_approval'] = True
        (root / name).write_text(json.dumps(value))
    assert run(op, 'failed.json', *extras) == 1
    assert not (root / 'failed.json').exists()


@pytest.mark.parametrize('name', ['session.json', 'preview.json', 'brief.json', 'source.mp4', 'draft.json'])
@pytest.mark.parametrize('alias', ['direct', 'hardlink', 'symlink'])
def test_collisions(draft_cli, name, alias):
    root, _, run = draft_cli
    assert run('create', 'draft.json') == 0
    target = root / name
    if alias != 'direct':
        link = root / 'alias.json'
        if alias == 'hardlink':
            os.link(target, link)
        else:
            link.symlink_to(target)
        target = link
    before = {p: p.read_bytes() for p in root.iterdir()}
    assert run('validate', str(target), '--draft', str(root / 'draft.json')) == 1
    assert all(p.read_bytes() == data for p, data in before.items())


@pytest.mark.parametrize('flag', ['--approve', '--export', '--verified'])
def test_no_approval_flags(draft_cli, flag):
    _, _, run = draft_cli
    with pytest.raises(SystemExit) as exc:
        run('create', 'no.json', flag)
    assert exc.value.code == 2


def test_required_parents_and_intent(draft_cli):
    root, common, _ = draft_cli
    for flag in ('--session', '--attachment', '--source', '--brief', '--preview', '--intent'):
        args = list(common)
        index = args.index(flag)
        del args[index:index + 2]
        with pytest.raises(SystemExit):
            main(['script-flow-draft', 'create', *args, '--output', str(root / 'no.json')])


def test_structural_mode_and_audit_history(caller):
    root, args = caller
    assert main(args) == 0
    common = ['--intent', 'brand_rewrite']
    for key, name in dict(session='session.json', attachment='preview.json',
                          preview='preview.json', source='source.mp4', brief='brief.json').items():
        common += ['--' + key, str(root / name)]
    assert main(['script-flow-draft', 'create', *common, '--output', str(root / 'draft.json')]) == 0
    draft = json.loads((root / 'draft.json').read_text())
    assert draft['lines'][0]['text'] == '' and draft['content_required']
    for old, new, text in [('draft.json', 'edit1.json', 'First'), ('edit1.json', 'edit2.json', 'Second')]:
        assert main(['script-flow-draft', 'edit', *common, '--draft', str(root / old),
                     '--output', str(root / new), '--line-id', 'line-0000', '--text', text]) == 0
    first = json.loads((root / 'edit1.json').read_text())
    second = json.loads((root / 'edit2.json').read_text())
    assert second['edits'][:1] == first['edits']
    assert len(second['edits']) == 2
    assert second['lines'][0]['trace'] == draft['lines'][0]['trace']


@pytest.mark.parametrize('name', ['session.json', 'preview.json', 'brief.json', 'source.mp4'])
def test_missing_parent_file(draft_cli, name):
    root, _, run = draft_cli
    (root / name).unlink()
    assert run('create', 'no.json') == 1
    assert not (root / 'no.json').exists()
