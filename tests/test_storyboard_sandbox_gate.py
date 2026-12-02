"""Local gate controls; no Windows acceptance or GUI responsiveness claim."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import kiem_goi_phat_hanh as gate
from autodub_gui import tu_kiem_storyboard as diagnostic


def test_child_path_removes_host_pair_without_global_change(tmp_path, monkeypatch):
    host, python, system = [tmp_path / n for n in ('Chocolatey', 'Python', 'System32')]
    for directory in (host, python, system):
        directory.mkdir()
    (host / 'ffprobe.exe').touch()
    original = os.pathsep.join(map(str, (host, python, system)))
    monkeypatch.setenv('PATH', original)
    assert gate.moi_truong_media_local()['PATH'] == os.pathsep.join(map(str, (python, system)))
    assert os.environ['PATH'] == original


@pytest.mark.parametrize('timeout', [False, True])
def test_exe_stale_result_never_used(tmp_path, monkeypatch, timeout):
    exe = tmp_path / 'VoxDub.exe'
    exe.touch()
    evidence = tmp_path / 'evidence'
    evidence.mkdir()
    result = evidence / 'result.json'
    result.write_text('{"ok": true}')

    def run(*args, **kwargs):
        assert not result.exists()
        if timeout:
            raise subprocess.TimeoutExpired(args[0], 1)
        return subprocess.CompletedProcess(args[0], 0, '', '')

    monkeypatch.setattr(gate.subprocess, 'run', run)
    if timeout:
        with pytest.raises(gate.Hong, match='timeout'):
            gate.chay_exe(exe, [], evidence, 1)
    else:
        assert gate.chay_exe(exe, [], evidence, 1)[1] == {}


def test_provision_uses_candidate_strict_installer(tmp_path, monkeypatch):
    install = tmp_path / 'candidate'
    script = install / 'scripts' / 'setup_ffmpeg.py'
    script.parent.mkdir(parents=True)
    script.write_text('# candidate')
    (install / 'bin').mkdir()
    for name in ('ffmpeg', 'ffprobe'):
        (install / 'bin' / (name + ('.exe' if os.name == 'nt' else ''))).write_bytes(b'fixture')

    def run(command, **kwargs):
        assert command == [sys.executable, str(script), '--require-local']
        assert kwargs['cwd'] == str(install)
        return subprocess.CompletedProcess(command, 0, 'validated', '')

    monkeypatch.setattr(gate.subprocess, 'run', run)
    gate.cai_media_local(install, script, tmp_path / 'evidence', 60)
    manifest = json.loads((tmp_path / 'evidence' / 'media-provision.json').read_text())
    assert manifest['ok'] and set(manifest['tools']) == {'ffmpeg', 'ffprobe'}


def test_provision_timeout_is_failure(tmp_path, monkeypatch):
    script = tmp_path / 'candidate' / 'scripts' / 'setup_ffmpeg.py'
    script.parent.mkdir(parents=True)
    script.touch()
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], 1)
    monkeypatch.setattr(gate.subprocess, 'run', timeout)
    with pytest.raises(gate.Hong, match='timeout'):
        gate.cai_media_local(script.parent.parent, script, tmp_path / 'evidence', 1)
    assert not json.loads((tmp_path / 'evidence' / 'media-provision.json').read_text())['ok']


def test_diagnostic_rejects_split_pair(tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostic.shutil, 'which', lambda name: str(tmp_path / name / name))
    with pytest.raises(RuntimeError, match='different installations'):
        diagnostic.exercise(tmp_path)


@pytest.mark.parametrize('escape', ['outside', 'symlink', 'split'])
def test_gate_rejects_tool_provenance(tmp_path, monkeypatch, escape):
    install = tmp_path / 'candidate'
    install.mkdir()
    outside = tmp_path / 'host'
    outside.mkdir()
    tool = outside / 'ffmpeg'
    tool.touch()
    local = install / 'ffmpeg'
    if escape == 'symlink':
        local.symlink_to(tool)
    else:
        local.touch()
    paths = {'ffmpeg': str(local if escape != 'outside' else tool),
             'ffprobe': str(outside / 'ffprobe' if escape in ('outside', 'split') else install / 'ffprobe')}
    exe = install / 'VoxDub.exe'
    monkeypatch.setattr(gate, 'chay_exe', lambda *args: (
        subprocess.CompletedProcess([], 0), {'ok': True, 'frozen': True,
        'executable': str(exe), 'renderer_file': str(install / 'storyboard_renderer.py'), 'tools': paths}))
    with pytest.raises(gate.Hong, match='outside allowed sandbox|different installations'):
        gate.mot_luot_dub_bang_goi(exe, tmp_path / 'video', tmp_path, tmp_path / 'bc', 60, [str(install)])


@pytest.mark.parametrize('candidate_pair', [False, True])
def test_frozen_discovers_sibling_without_path_injection(tmp_path, monkeypatch, candidate_pair):
    import shutil
    from autodub_gui import _frozen
    from autodub import venv_discovery
    candidate, old, host = [tmp_path / name for name in ('new', 'old', 'host')]
    candidate.mkdir()
    (old / 'bin').mkdir(parents=True)
    host.mkdir()
    suffix = '.exe' if os.name == 'nt' else ''
    for name in ('ffmpeg', 'ffprobe'):
        for directory in (old / 'bin', host):
            tool = directory / (name + suffix)
            tool.write_bytes(b'fixture')
            tool.chmod(0o755)
    if candidate_pair:
        (candidate / 'bin').mkdir()
        for name in ('ffmpeg', 'ffprobe'):
            tool = candidate / 'bin' / (name + suffix)
            tool.write_bytes(b'candidate')
            tool.chmod(0o755)
    monkeypatch.setenv('PATH', str(host))
    clean = gate.moi_truong_media_local()
    assert str(old / 'bin') not in clean['PATH']
    monkeypatch.setenv('PATH', clean['PATH'])
    monkeypatch.setattr(_frozen, 'app_root', lambda: str(candidate))
    monkeypatch.setattr(_frozen, 'is_frozen', lambda: False)
    monkeypatch.setattr(_frozen, '_hide_subprocess_windows', lambda: None)
    monkeypatch.setattr(venv_discovery, 'app_root', lambda: str(candidate))
    monkeypatch.setattr(venv_discovery, '_cache', {})
    _frozen.init()
    expected = candidate / 'bin' if candidate_pair else old / 'bin'
    for name in ('ffmpeg', 'ffprobe'):
        assert Path(shutil.which(name)).parent == expected


def test_renderer_timeout_is_terminal(tmp_path, monkeypatch):
    import storyboard_renderer
    source = tmp_path / 'source.mp4'
    source.touch()
    board = tmp_path / 'board.json'
    board.write_text(json.dumps({'scenes': [{'asset': str(source), 'duration_s': 1}]}))
    def timeout(command, **kwargs):
        assert command[0] == '/explicit/ffmpeg'
        assert kwargs['timeout'] == 1
        raise subprocess.TimeoutExpired(command, 1)
    monkeypatch.setattr(storyboard_renderer.subprocess, 'run', timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        storyboard_renderer.render_storyboard(str(board), str(tmp_path / 'out.mp4'),
            asset_root=str(tmp_path), ffmpeg_path='/explicit/ffmpeg', timeout_s=1)


def test_missing_render_output_is_failure(tmp_path, monkeypatch):
    import storyboard_renderer
    (tmp_path / 'preview.mp4').write_bytes(b'stale previous run')
    monkeypatch.setattr(storyboard_renderer, 'render_storyboard', lambda *a, **k: {
        'status': 'ready_for_review', 'requires_human_review': True})
    with pytest.raises(subprocess.CalledProcessError):
        diagnostic.exercise(tmp_path)
