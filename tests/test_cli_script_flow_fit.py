"""CLI integration uses a stub worker and real PCM bytes, never a model."""
import json
import subprocess
from pathlib import Path

import pytest

from autodub import guided_script_flow_tts_fit as fit
from tests.test_cli_script_flow_draft import draft_cli
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact
from tests.test_guided_script_flow_tts_fit import wav


@pytest.fixture
def fit_cli(draft_cli):
    root, common, run = draft_cli
    assert run('create', 'draft.json') == 0
    options = ['--draft', str(root / 'draft.json'), '--line-id', 'line-0000',
               '--voice', 'Minh Đức', '--style', 'tu_nhien', '--root', str(root),
               '--timeout-s', '80']
    return root, run, options


@pytest.mark.parametrize('outcome,code', [('fit', 0), ('overrun', 3), ('timeout', 1), ('error', 1), ('missing', 1)])
def test_measure_pcm_and_cleanup(fit_cli, monkeypatch, outcome, code):
    root, run, options = fit_cli
    model = root / 'models/vieneu'
    model.mkdir(parents=True)
    (model / 'installed_ok.json').write_text('{}')
    (model / 'voices.json').write_text(json.dumps([{'name': 'Minh Đức'}]))
    python = root / '.venv-vieneu' / ('Scripts/python.exe' if fit.os.name == 'nt' else 'bin/python')
    python.parent.mkdir(parents=True)
    if outcome != 'missing':
        python.touch()
    calls = []
    before = {p: p.read_bytes() for p in root.glob('*') if p.is_file()}
    def runner(cmd, **kw):
        assert kw['timeout'] == 80 and kw['env']['HF_HUB_OFFLINE'] == '1'
        path = Path(json.loads(kw['input'])['out'])
        calls.append(path)
        wav(path, 4 if outcome == 'overrun' else 1)
        if outcome == 'timeout':
            raise subprocess.TimeoutExpired(cmd, 80)
        return subprocess.CompletedProcess(cmd, 1 if outcome == 'error' else 0,
            stdout='{"ready":true}\n{"ok":true,"duration":999}\n', stderr='')
    monkeypatch.setattr(fit.subprocess, 'run', runner)
    assert run('measure-fit', 'fit.json', *options) == code
    result = json.loads((root / 'fit.json').read_text())
    assert result['schema'] == 'flow-draft-tts-fit-v1'
    assert result['request']['line_id'] == 'line-0000'
    assert result['duration_s'] == (1 if outcome == 'fit' else 4 if outcome == 'overrun' else None)
    assert len(calls) == (0 if outcome == 'missing' else 1)
    assert all(not p.exists() for p in calls)
    assert all(p.read_bytes() == data for p, data in before.items())
    assert run('validate', 'invalid.json', '--draft', str(root / 'fit.json')) == 1
    assert not (root / 'invalid.json').exists()


@pytest.mark.parametrize('kind', ['source', 'stale', 'text', 'empty', 'long', 'line', 'voice', 'style',
                                  'timeout', 'nan', 'missing-voice', 'missing-style', 'collision'])
def test_invalid_never_launch(fit_cli, monkeypatch, kind):
    root, run, options = fit_cli
    def forbidden(*a, **kw):
        pytest.fail('invalid measurement launched worker')
    monkeypatch.setattr(fit.subprocess, 'run', forbidden)
    if kind == 'source':
        (root / 'source.mp4').write_bytes(b'changed')
    elif kind == 'stale':
        value = json.loads((root / 'brief.json').read_text())
        value['cta'] = 'changed'
        (root / 'brief.json').write_text(json.dumps(value))
    elif kind in ('empty', 'long'):
        assert run('edit', 'edited.json', '--draft', str(root / 'draft.json'),
                   '--line-id', 'line-0000', '--text', '' if kind == 'empty' else 'x' * 301) == 0
        options[1] = str(root / 'edited.json')
    elif kind == 'text':
        options += ['--text', 'override']
    elif kind.startswith('missing-'):
        i = options.index('--' + kind[8:])
        del options[i:i+2]
    elif kind != 'collision':
        flag, value = {'line': ('--line-id', 'unknown'), 'voice': ('--voice', ' '),
                       'style': ('--style', 'bad'), 'timeout': ('--timeout-s', '91'),
                       'nan': ('--timeout-s', 'nan')}[kind]
        options[options.index(flag) + 1] = value
    name = 'draft.json' if kind == 'collision' else 'failed.json'
    if kind == 'style':
        with pytest.raises(SystemExit) as exc:
            run('measure-fit', name, *options)
        assert exc.value.code == 2
    else:
        assert run('measure-fit', name, *options) == 2
    assert not (root / 'failed.json').exists()
