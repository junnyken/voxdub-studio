import copy
import json
import subprocess
import wave

import pytest

from autodub import guided_script_flow_draft as d
from autodub import guided_script_flow_tts_fit as fit
from tests.test_guided_script_flow import session, artifact
from tests.test_guided_script_flow_draft import inputs


def setup_draft(session, artifact):
    parents, options = inputs(session, artifact)
    draft = d.create_flow_draft(*parents, **options)
    draft = d.edit_flow_draft(draft, *parents, **options, index=0,
                             text='Đây là câu thử tổng hợp.', expected_draft_hash=draft['draft_hash'])
    return draft, parents, options


def request(draft, parents, options, **changes):
    return fit.fit_request(draft, *parents, **options,
                           **dict(dict(line_id='line-0000', voice='Minh Đức'), **changes))


def wav(path, seconds=1):
    with wave.open(str(path), 'wb') as stream:
        stream.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b'\x00\x00' * int(seconds * 8000))


def test_real_owned_pcm_fit_overrun_silence_and_fingerprint(session, artifact, tmp_path):
    draft, parents, options = setup_draft(session, artifact)
    req = request(draft, parents, options)
    path = tmp_path / 'owned.wav'
    wav(path)
    report = fit.measure_owned_wav(req, path)
    assert report['status'] == 'measured_fit' and report['duration_s'] == 1
    assert report['overrun_s'] == 0 and len(report['wav_sha256']) == 64
    assert 'silence' in report['caveat'] and report['request']['budget_s'] == 3
    wav(path, 4)
    report = fit.measure_owned_wav(req, path)
    assert report['status'] == 'measured_overrun' and report['overrun_s'] == 1
    assert fit.require_current_fit(report, req) == report
    assert not draft['export_ready'] and draft['approval'] is None


@pytest.mark.parametrize('kind', ['missing', 'corrupt', 'partial', 'empty'])
def test_unusable_wav_unknown(session, artifact, tmp_path, kind):
    draft, parents, options = setup_draft(session, artifact)
    path = tmp_path / 'owned.wav'
    if kind == 'corrupt':
        path.write_bytes(b'not WAV')
    elif kind in ('partial', 'empty'):
        wav(path, 0 if kind == 'empty' else 1)
        if kind == 'partial':
            path.write_bytes(path.read_bytes()[:-10])
    report = fit.measure_owned_wav(request(draft, parents, options), path)
    assert report['status'] == 'not_evaluated' and report['error']
    assert report['duration_s'] is None and report['overrun_s'] is None


@pytest.mark.parametrize('budget', [float('nan'), float('inf'), 0, -1, True])
def test_invalid_budget(session, artifact, tmp_path, budget):
    draft, parents, options = setup_draft(session, artifact)
    req = request(draft, parents, options)
    req['budget_s'] = budget
    path = tmp_path / 'owned.wav'
    wav(path)
    assert fit.measure_owned_wav(req, path)['status'] == 'not_evaluated'
    changed = copy.deepcopy(draft)
    changed['lines'][0]['duration_s'] = budget
    with pytest.raises(ValueError):
        request(changed, parents, options)


@pytest.mark.parametrize('change', ['text', 'voice', 'budget', 'config'])
def test_stale_measurement(session, artifact, tmp_path, change):
    draft, parents, options = setup_draft(session, artifact)
    req = request(draft, parents, options)
    path = tmp_path / 'owned.wav'
    wav(path)
    report = fit.measure_owned_wav(req, path)
    if change in ('text', 'budget'):
        draft = d.edit_flow_draft(draft, *parents, **options, index=0,
            text='Câu thử khác.' if change == 'text' else draft['lines'][0]['text'],
            duration_s=2 if change == 'budget' else 3, expected_draft_hash=draft['draft_hash'])
        current = request(draft, parents, options)
    else:
        current = request(draft, parents, options, **({'voice': 'Phạm Tuyên'} if change == 'voice'
                                                    else {'style': 'tin_tuc'}))
    with pytest.raises(ValueError, match='stale_tts_fit'):
        fit.require_current_fit(report, current)


def test_empty_and_stale_parent_never_launch(session, artifact, tmp_path, monkeypatch):
    draft, parents, options = setup_draft(session, artifact)
    def forbidden(*args, **kwargs):
        pytest.fail('invalid request launched worker')
    monkeypatch.setattr(fit.subprocess, 'run', forbidden)
    empty = d.edit_flow_draft(draft, *parents, **options, index=0, text='',
                             expected_draft_hash=draft['draft_hash'])
    with pytest.raises(ValueError):
        fit.probe_local_draft(empty, *parents, **options, line_id='line-0000', voice='Minh Đức', root=tmp_path)
    changed = copy.deepcopy(parents)
    changed[3]['cta'] = 'Changed'
    with pytest.raises(ValueError):
        fit.probe_local_draft(draft, *changed, **options, line_id='line-0000', voice='Minh Đức', root=tmp_path)


@pytest.mark.parametrize('outcome', ['timeout', 'error', 'success', 'unavailable'])
def test_worker_adapter_protocol_cleanup(session, artifact, tmp_path, monkeypatch, outcome):
    draft, parents, options = setup_draft(session, artifact)
    model = tmp_path / 'models/vieneu'
    model.mkdir(parents=True)
    (model / 'installed_ok.json').write_text('{}')
    (model / 'voices.json').write_text(json.dumps([{'name': 'Minh Đức'}]))
    python = tmp_path / '.venv-vieneu' / ('Scripts/python.exe' if fit.os.name == 'nt' else 'bin/python')
    python.parent.mkdir(parents=True)
    if outcome != 'unavailable':
        python.touch()
    outputs = []
    def run(cmd, **kwargs):
        assert kwargs['timeout'] <= 90
        assert kwargs['env']['HF_HUB_OFFLINE'] == '1'
        assert cmd[-2:] == ['--intra-threads', '1']
        path = json.loads(kwargs['input'])['out']
        outputs.append(path)
        wav(path)  # even a valid leftover cannot make a failed render measured
        if outcome == 'timeout':
            raise subprocess.TimeoutExpired(cmd, 80)
        return subprocess.CompletedProcess(cmd, 0, stdout=(
            '{"ready":true}\n{"ok":true,"duration":999}\n' if outcome == 'success' else
            '{"ready":false,"error":"model unavailable"}\n'), stderr='')
    monkeypatch.setattr(fit.subprocess, 'run', run)
    report = fit.probe_local_draft(draft, *parents, **options, line_id='line-0000', voice='Minh Đức', root=tmp_path)
    assert report['status'] == ('measured_fit' if outcome == 'success' else 'not_evaluated')
    if outcome == 'success':
        assert report['duration_s'] == 1  # actual file, never worker's 999
    else:
        assert report['duration_s'] is None and report['error']
    assert all(not fit.Path(path).exists() for path in outputs)


@pytest.mark.parametrize('frozen', [False, True])
def test_install_assets_separate_from_bundled_worker(
        session, artifact, tmp_path, monkeypatch, frozen):
    """Path contract simulation only; no native Windows or model execution."""
    import sys
    from autodub import utils

    draft, parents, options = setup_draft(session, artifact)
    root = tmp_path / 'Cài đặt có dấu'
    bundle = root / 'data' if frozen else root
    worker = bundle / 'autodub/speech/tts/vieneu_worker.py'
    worker.parent.mkdir(parents=True)
    worker.write_bytes(b'# bundled worker fixture\n')
    model = root / 'models/vieneu'
    model.mkdir(parents=True)
    (model / 'installed_ok.json').write_text('{}')
    (model / 'voices.json').write_text(json.dumps([{'name': 'Minh Đức'}]))
    python = root / '.venv-vieneu' / (
        'Scripts/python.exe' if fit.os.name == 'nt' else 'bin/python')
    python.parent.mkdir(parents=True)
    python.touch()
    monkeypatch.setattr(sys, 'frozen', frozen, raising=False)
    monkeypatch.setattr(sys, '_MEIPASS', str(bundle), raising=False)
    monkeypatch.setattr(sys, 'executable', str(root / 'VoxDub.exe'))
    if not frozen:
        monkeypatch.setattr(utils, '__file__', str(root / 'autodub/utils.py'))
    monkeypatch.chdir(tmp_path)
    assert utils.app_root() == str(root)
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        assert cmd[:2] == [str(python), str(worker)]
        assert cmd[cmd.index('--model-dir') + 1] == str(model)
        assert '--custom-voices' not in cmd
        assert all(kwargs['env'][key] == '1' for key in (
            'HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE', 'HF_DATASETS_OFFLINE'))
        wav(json.loads(kwargs['input'])['out'])
        return subprocess.CompletedProcess(cmd, 0, '{"ready":true}\n{"ok":true}\n', '')

    monkeypatch.setattr(fit.subprocess, 'run', run)
    kwargs = dict(options, line_id='line-0000', voice='Minh Đức', root=utils.app_root())
    report = fit.probe_local_draft(draft, *parents, **kwargs)
    assert report['status'] == 'measured_fit' and len(calls) == 1
    assert report['runtime']['worker_sha256'] == fit.hashlib.sha256(worker.read_bytes()).hexdigest()
    # A valid sibling installation must never replace this explicit root.
    python.unlink()
    sibling = tmp_path / 'old-install' / python.relative_to(root)
    sibling.parent.mkdir(parents=True)
    sibling.touch()
    report = fit.probe_local_draft(draft, *parents, **kwargs)
    assert report['error'] == 'local_vieneu_not_installed' and len(calls) == 1
