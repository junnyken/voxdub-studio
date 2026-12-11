import json
import os

import pytest

from autodub.cli import main, build_parser
from autodub import guided_script_session as g
from tests.test_guided_script_flow import session, artifact
from tests.test_guided_script_session import confirm
from tests.test_s3_script_generator import _brief


@pytest.fixture
def caller(tmp_path, session, artifact):
    g.save_session(confirm(session), tmp_path, 'session.json')
    (tmp_path / 'artifact.json').write_text(json.dumps(artifact), encoding='utf-8')
    (tmp_path / 'brief.json').write_text(json.dumps(_brief()), encoding='utf-8')
    (tmp_path / 'source.mp4').write_bytes(b'video')
    args = ['script-flow-preview']
    for key, value in dict(session='session.json', artifact='artifact.json',
                          source='source.mp4', brief='brief.json', output='preview.json').items():
        args += ['--' + key, str(tmp_path / value)]
    args += ['--intent', 'brand_rewrite', '--attester', 'Explicit caller', '--note', 'Local import declaration']
    return tmp_path, args


def test_main_import_preview_resets_trust(caller, capsys):
    root, args = caller
    before = (root / 'session.json').read_bytes()
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)['readiness'] == 'review_required'
    saved = json.loads((root / 'preview.json').read_text())
    preview = saved['preview']
    assert saved['session_confirmations_reset'] is True
    assert saved['attachment']['provenance']['attester'] == 'Explicit caller'
    assert preview['dependencies']['session_hash'] == g.load_session(root, 'session.json')['snapshot_hash']
    assert not any(preview[k] for k in ('export_ready', 'confirmed', 'verified', 'active_approval'))
    assert preview['slots'][0]['text'] == ''
    assert (root / 'session.json').read_bytes() == before


@pytest.mark.parametrize('change', ['source', 'missing', 'json', 'nan', 'overflow', 'duplicate', 'identity', 'large'])
def test_bad_inputs_no_output(caller, change, capsys):
    root, args = caller
    if change == 'source':
        (root / 'source.mp4').write_bytes(b'other')
    elif change == 'missing':
        (root / 'artifact.json').unlink()
    elif change in {'json', 'nan', 'overflow', 'duplicate'}:
        (root / 'brief.json').write_text({'json': '{', 'nan': '{"x":NaN}',
            'overflow': '{"x":1e999}', 'duplicate': '{"x":1,"x":2}'}[change])
    elif change == 'identity':
        args[args.index('--attester') + 1] = ' '
    elif change == 'large':
        with (root / 'source.mp4').open('wb') as stream:
            stream.truncate(64 * 1024 * 1024 + 1)
    assert main(args) == 1
    assert json.loads(capsys.readouterr().out)['status'] == 'failed'
    assert not (root / 'preview.json').exists()


@pytest.mark.parametrize('key', ['session', 'artifact', 'brief', 'source'])
@pytest.mark.parametrize('alias', ['direct', 'hardlink', 'symlink'])
def test_output_input_collision(caller, key, alias):
    root, args = caller
    path = args[args.index('--' + key) + 1]
    if alias != 'direct':
        target = root / 'alias.json'
        if alias == 'hardlink':
            os.link(path, target)
        else:
            target.symlink_to(path)
        path = str(target)
    before = {p: p.read_bytes() for p in root.iterdir() if p.is_file()}
    args[args.index('--output') + 1] = path
    assert main(args) == 1
    assert all(p.read_bytes() == data for p, data in before.items())


@pytest.mark.parametrize('output', ['directory', 'missing-parent'])
def test_invalid_output_path(caller, output):
    root, args = caller
    target = root if output == 'directory' else root / 'absent' / 'preview.json'
    args[args.index('--output') + 1] = str(target)
    assert main(args) == 1


@pytest.mark.parametrize('flag', ['--intent', '--attester', '--note', '--session', '--source', '--brief', '--artifact'])
def test_required_flags(caller, flag):
    _, args = caller
    index = args.index(flag)
    del args[index:index + 2]
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2


def test_wrong_intent_and_legacy_parser(caller):
    _, args = caller
    args[args.index('--intent') + 1] = 'translate'
    with pytest.raises(SystemExit) as exc:
        main(args)
    assert exc.value.code == 2
    legacy = build_parser().parse_args(['script-generate', '--brief', 'b', '--formula', 'f', '--output', 'o'])
    assert legacy.func.__name__ == '_cmd_script_generate'
    assert build_parser().parse_args(['dub', 'local.mp4']).url == 'local.mp4'


@pytest.mark.parametrize('status', ['blocked', 'failed'])
def test_unavailable_h2(caller, status):
    root, args = caller
    h2 = json.loads((root / 'artifact.json').read_text())
    h2['status'] = status
    (root / 'artifact.json').write_text(json.dumps(h2))
    assert main(args) == 0
    assert json.loads((root / 'preview.json').read_text())['preview']['readiness'] == 'unavailable'


def test_unknown_unconfirmed_preserved(caller):
    root, args = caller
    h2 = json.loads((root / 'artifact.json').read_text())
    h2['beats'][0].update(beatType='unknown', evidenceStatus='unconfirmed')
    (root / 'artifact.json').write_text(json.dumps(h2))
    assert main(args) == 0
    result = json.loads((root / 'preview.json').read_text())['preview']
    assert result['readiness'] == 'review_required'
    assert {'unknown_roles', 'unconfirmed_evidence'} <= set(result['reasons'])


@pytest.mark.parametrize('change', ['unknown_status', 'missing_role', 'missing_source_identity'])
def test_invalid_h2_fails_closed(caller, change):
    root, args = caller
    h2 = json.loads((root / 'artifact.json').read_text())
    if change == 'unknown_status':
        h2['status'] = 'verified'
    elif change == 'missing_role':
        del h2['beats'][0]['beatType']
    else:
        del h2['sourceReference']
    (root / 'artifact.json').write_text(json.dumps(h2))
    assert main(args) == 1
    assert not (root / 'preview.json').exists()


def test_cli_explicit_content_fill_and_validation(caller):
    from autodub.guided_script_flow_preview import validate_flow_preview

    root, args = caller
    assert main(args + ['--fill-content']) == 0
    saved = json.loads((root / 'preview.json').read_text())
    preview = saved['preview']
    assert preview['mode'] == 'deterministic_brief_projection'
    assert preview['slots'][0]['text'] == _brief()['product_name']
    assert preview['slots'][0]['brief_references'] == ['product_name']
    assert validate_flow_preview(preview, g.load_session(root, 'session.json'),
        saved['attachment'], _brief(), intent='brand_rewrite', fill_content=True) == preview
