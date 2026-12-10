"""Runner failure evidence and cleanup without starting Qt or external services."""
import importlib.util
import json
from pathlib import Path
import subprocess
from unittest.mock import Mock

import pytest


@pytest.fixture
def runner(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location('build_startup', 'scripts/build_exe.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    dist = tmp_path / 'dist'
    dist.mkdir()
    monkeypatch.setattr(mod, 'PROJECT_ROOT', str(tmp_path))
    monkeypatch.setattr(mod, 'DIST_DIR', str(dist))
    return mod, dist, tmp_path / 'release-evidence' / 'startup-smoke'


def test_timeout_records_evidence_and_kills_owned_group(runner, monkeypatch):
    mod, dist, evidence = runner
    (dist / '.env').write_text('_SMOKE_TEST=1')
    proc = Mock(pid=456)
    proc.wait.side_effect = [subprocess.TimeoutExpired('VoxDub.exe', 180), -9]
    popen = Mock(return_value=proc)
    monkeypatch.setattr(mod.subprocess, 'Popen', popen)
    kill = Mock()
    monkeypatch.setattr(mod.os, 'killpg', kill)
    assert mod.step_smoke_test() is False
    kill.assert_called_once()
    assert kill.call_args.args[0] == 456
    assert proc.wait.call_args_list[-1].kwargs == {'timeout': 10}
    assert not (dist / '.env').exists()
    status = json.loads((evidence / 'status.json').read_text())
    assert status['timed_out'] and not status['ok']
    assert status['timeout_seconds'] == 180
    env = popen.call_args.kwargs['env']
    assert env['AUTODUB_SMOKE'] == '1'
    assert Path(env['AUTODUB_SMOKE_TRACE']).is_absolute()
    assert (evidence / 'stdout.log').exists() and (evidence / 'stderr.log').exists()


@pytest.mark.parametrize('code, embedded, expected', [(0, True, True), (1, True, False), (0, False, False)])
def test_success_requires_report_exit_and_embedded_url(runner, monkeypatch, code, embedded, expected):
    mod, dist, evidence = runner
    proc = Mock(pid=123, returncode=code)
    def launch(*args, **kwargs):
        (dist / 'smoke_test_result.json').write_text(json.dumps({'ok': True, 'api_url_nhung': embedded}))
        (dist / '.env').write_text('test=1')
        return proc
    monkeypatch.setattr(mod.subprocess, 'Popen', launch)
    assert mod.step_smoke_test() is expected
    assert json.loads((evidence / 'status.json').read_text())['ok'] is expected
    assert (evidence / 'result.json').exists()
    assert not (dist / '.env').exists()


def test_launch_failure_still_leaves_status(runner, monkeypatch):
    mod, _, evidence = runner
    monkeypatch.setattr(mod.subprocess, 'Popen', Mock(side_effect=OSError('cannot launch')))
    assert mod.step_smoke_test() is False
    assert 'cannot launch' in json.loads((evidence / 'status.json').read_text())['error']


def test_windows_timeout_uses_pid_tree_cleanup(runner, monkeypatch):
    from types import SimpleNamespace
    mod, _, evidence = runner
    # Replace only this module's OS reference, not pathlib's platform.
    monkeypatch.setattr(mod, 'os', SimpleNamespace(name='nt', path=mod.os.path,
                                                  environ=mod.os.environ,
                                                  remove=mod.os.remove))
    proc = Mock(pid=789)
    proc.wait.side_effect = [subprocess.TimeoutExpired('VoxDub.exe', 180), 1]
    monkeypatch.setattr(mod.subprocess, 'Popen', Mock(return_value=proc))
    cleanup = Mock()
    monkeypatch.setattr(mod.subprocess, 'run', cleanup)
    assert mod.step_smoke_test() is False
    assert cleanup.call_args.args[0] == ['taskkill.exe', '/PID', '789', '/T', '/F']
    assert cleanup.call_args.kwargs['timeout'] == 20
    assert cleanup.call_args.kwargs['check'] is True
    assert (evidence / 'cleanup.log').exists()
