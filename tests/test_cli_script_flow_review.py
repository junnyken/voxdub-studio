"""Real parser/handler handoff with fresh, revision-bound human evidence input."""
import json

import pytest

from autodub import guided_script_session as g
from autodub import script_review
from tests.test_cli_script_flow_draft import draft_cli
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact


@pytest.fixture
def review_cli(draft_cli):
    root, common, run = draft_cli
    assert run('create', 'draft.json') == 0
    brief = json.loads((root / 'brief.json').read_text())
    assert run('edit', 'edited.json', '--draft', str(root / 'draft.json'),
               '--line-id', 'line-0000', '--text', brief['product_name']) == 0
    current = g.load_session(root, 'session.json')
    record = current['records'][0]
    revision = record['revisions'][-1]
    confirmation = dict(selections=[dict(record_id=record['raw']['record_id'],
        revision=revision['revision'], hash=revision['hash'])], reviewer='human reviewer',
        note='I reviewed this exact independent evidence text against the source.',
        expected_session_hash=current['snapshot_hash'])
    grounding = {'0': dict(refs=['brief:product_name', 'evidence:' + record['raw']['record_id']],
                          claims=[dict(text=brief['product_name'], brief_field='product_name')])}
    for name, value in [('confirmation.json', confirmation), ('grounding.json', grounding)]:
        (root / name).write_text(json.dumps(value))
    def handoff(name='review.json', confirm=True):
        extra = ['--draft', str(root / 'edited.json'), '--grounding', str(root / 'grounding.json')]
        if confirm:
            extra += ['--evidence-confirmation', str(root / 'confirmation.json')]
        return run('handoff-review', name, *extra)
    return root, handoff


def test_real_create_edit_review(review_cli, monkeypatch):
    root, run = review_cli
    before = {p: p.read_bytes() for p in root.iterdir()}
    original = script_review.build_review
    calls = []
    def tracked(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)
    monkeypatch.setattr(script_review, 'build_review', tracked)
    assert run() == 0
    result = json.loads((root / 'review.json').read_text())
    assert len(calls) == 1
    assert result['status'] == result['report']['status'] == 'ready_for_user_review'
    assert result['approval'] is None and not result['active_approval'] and not result['export_ready']
    assert all(p.read_bytes() == value for p, value in before.items())


@pytest.mark.parametrize('case', ['missing', 'stale', 'revision', 'fake', 'unknown', 'mapping',
                                  'tamper', 'brief', 'collision', 'alias', 'duplicate'])
def test_review_gates(review_cli, case):
    root, run = review_cli
    name = 'review.json'
    if case in {'stale', 'revision', 'fake'}:
        path = root / 'confirmation.json'
        value = json.loads(path.read_text())
        if case == 'stale':
            value['expected_session_hash'] = '0' * 64
        elif case == 'revision':
            value['selections'][0]['hash'] = '0' * 64
        else:
            value['active_approval'] = True
        path.write_text(json.dumps(value))
    elif case in {'unknown', 'mapping', 'duplicate'}:
        path = root / 'grounding.json'
        value = json.loads(path.read_text())
        if case == 'unknown':
            value['0']['refs'] = ['evidence:invented']
        elif case == 'mapping':
            value = {}
        path.write_text('{"0":{},"0":{}}' if case == 'duplicate' else json.dumps(value))
    elif case in {'tamper', 'brief'}:
        path = root / ('edited.json' if case == 'tamper' else 'brief.json')
        value = json.loads(path.read_text())
        value['active_approval' if case == 'tamper' else 'cta'] = True if case == 'tamper' else 'Changed'
        path.write_text(json.dumps(value))
    elif case == 'collision':
        (root / name).write_text('preserve')
    elif case == 'alias':
        (root / name).symlink_to(root / 'edited.json')
    before = {p: p.read_bytes() for p in root.iterdir()}
    assert run(confirm=case != 'missing') == 1
    assert all(p.read_bytes() == value for p, value in before.items())
    if case in {'missing', 'unknown', 'mapping'}:
        result = json.loads((root / name).read_text())
        assert result['status'] == 'blocked' and result['script'] is None
        assert result['errors']
        if case == 'missing':
            assert result['report']['missing_sources']
    elif case not in {'collision', 'alias'}:
        assert not (root / name).exists()


@pytest.mark.parametrize('failure', ['partial', 'fsync', 'link'])
def test_atomic_io_failure(review_cli, monkeypatch, failure):
    import os
    from autodub import guided_script_flow_cli as cli
    root, run = review_cli
    before = set(root.iterdir())
    if failure == 'partial':
        original = os.fdopen
        class PartialWriter:
            def __init__(self, stream):
                self.stream = stream
            def __enter__(self):
                self.stream.__enter__()
                return self
            def __exit__(self, *args):
                return self.stream.__exit__(*args)
            def write(self, payload):
                self.stream.write(payload[:17])
                self.stream.flush()
                raise OSError('disk full after partial write')
        monkeypatch.setattr(cli.os, 'fdopen', lambda *a, **kw: PartialWriter(original(*a, **kw)))
    else:
        def fail(*args, **kwargs):
            raise OSError('injected I/O failure')
        monkeypatch.setattr(cli.os, failure, fail)
    assert run() == 1
    assert set(root.iterdir()) == before


def test_concurrent_output_collision(review_cli, monkeypatch):
    from autodub import guided_script_flow_cli as cli
    root, run = review_cli
    original = cli.os.link
    def collide(source, target):
        target.write_bytes(b'concurrent owner')
        return original(source, target)
    monkeypatch.setattr(cli.os, 'link', collide)
    assert run() == 1
    assert (root / 'review.json').read_bytes() == b'concurrent owner'
    assert not list(root.glob('.flow-review-*'))


@pytest.mark.parametrize('name', ['session.json', 'source.mp4',
                                  'brief.json', 'preview.json', 'edited.json',
                                  'grounding.json', 'confirmation.json'])
def test_input_mutation_before_publish(review_cli, monkeypatch, name):
    from autodub import guided_script_flow_cli as cli
    root, run = review_cli
    # Mutate an actual loaded input after review construction, during staging.
    original = cli.os.fsync
    def mutate(fd):
        original(fd)
        with (root / name).open('ab') as stream:
            stream.write(b' ')
    monkeypatch.setattr(cli.os, 'fsync', mutate)
    assert run() == 1
    assert not (root / 'review.json').exists()
    assert not list(root.glob('.flow-review-*'))


@pytest.mark.parametrize('denied_transition', [None, 'rename', 'symlink'])
def test_parent_symlink_swap_before_publish(review_cli, monkeypatch, denied_transition):
    from autodub import guided_script_flow_cli as cli
    root, run = review_cli
    moved = root.with_name(root.name + '-moved')
    original = cli.os.fsync
    renamed = linked = attempted = False
    denied = None
    def swap(fd):
        nonlocal renamed, linked, attempted, denied
        original(fd)
        attempted = True
        try:
            if denied_transition == 'rename':
                raise PermissionError('injected rename denial')
            root.rename(moved)
            renamed = True
            if denied_transition == 'symlink':
                raise PermissionError('injected symlink denial')
            root.symlink_to(moved, target_is_directory=True)
            linked = True
        except PermissionError as exc:
            denied = exc
            raise
    monkeypatch.setattr(cli.os, 'fsync', swap)
    try:
        assert run() == 1
        assert attempted
        if denied_transition is None and cli.os.name != 'nt':
            # POSIX must still exercise the real symlink replacement.
            assert renamed and linked
        if denied is None:
            assert renamed and linked
        else:
            assert denied_transition is not None or cli.os.name == 'nt'
        actual_root = moved if renamed else root
        assert not (actual_root / 'review.json').exists()
        assert not list(actual_root.glob('.flow-review-*'))
    finally:
        if linked:
            root.unlink()
        if renamed:
            moved.rename(root)


def test_parent_identity_change_before_publish(review_cli, monkeypatch, capsys):
    from autodub import guided_script_flow_cli as cli
    root, run = review_cli
    original = cli._review_inputs
    calls = 0
    def changed_identity(inputs, target):
        nonlocal calls
        identities, payloads = original(inputs, target)
        calls += 1
        if calls == 2:
            device, inode = identities[root]
            identities[root] = (device, inode + 1)
        return identities, payloads
    monkeypatch.setattr(cli, '_review_inputs', changed_identity)
    assert run() == 1
    assert calls == 2
    assert 'handoff inputs or parents changed' in capsys.readouterr().out
    assert not (root / 'review.json').exists()
    assert not list(root.glob('.flow-review-*'))
