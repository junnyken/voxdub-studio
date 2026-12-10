"""Bounded frozen Windows QUICK gate; reused from quick-windows-verify.yml."""
import json, os, pathlib, subprocess, time
root = pathlib.Path.cwd()
logs = root / 'release-evidence'
logs.mkdir(exist_ok=True)
evidence = logs / 'packaged-evidence'
exe = root / 'dist' / 'VoxDub' / 'VoxDub.exe'
status = dict(ok=False, timed_out=False, exit_code=None, timeout_seconds=360)
started = time.monotonic()
try:
    if evidence.exists():
        raise RuntimeError('Evidence directory must be NEW')
    with (logs / 'smoke-stdout.log').open('wb') as out, (logs / 'smoke-stderr.log').open('wb') as err:
        proc = subprocess.Popen([str(exe), '--tu-kiem-quick-template', '--bang-chung', str(evidence)], cwd=exe.parent, stdout=out, stderr=err)
        status['pid'] = proc.pid
        try:
            status['exit_code'] = proc.wait(timeout=360)
        except subprocess.TimeoutExpired:
            status['timed_out'] = True
            # /T owns descendants too (including a stuck renderer).
            killed = subprocess.run(['taskkill.exe', '/PID', str(proc.pid), '/T', '/F'], capture_output=True, timeout=20)
            (logs / 'taskkill.log').write_bytes(killed.stdout + killed.stderr)
            proc.wait(timeout=10)
            raise RuntimeError('Frozen QUICK smoke exceeded outer deadline')
    if status['exit_code'] != 0:
        raise RuntimeError('Frozen QUICK smoke failed: ' + str(status['exit_code']))
    result = json.loads((evidence / 'result.json').read_text(encoding='utf-8'))
    assert result['ok'] is True and result['exit_code'] == 0
    assert result['frozen'] is True and result['platform'] == 'win32'
    assert pathlib.Path(result['executable']).resolve() == exe.resolve()
    assert result['stage'] == 'complete'
    assert result['evidence_kind'] == 'packaged-runtime-resource-smoke'
    profiles = result['profiles']
    assert len(profiles) == 3
    assert {p['id'] for p in profiles} == {'product-clean', 'service-rhythm', 'announcement-story'}
    assert all(p['decoded_frames']['count'] == 12 and p['decoded_audio']['peak'] > 100 for p in profiles)
    assert all(result[k] is False for k in ('human_review', 'human_listening', 'gui_playback_tested', 'windows_uat_verified'))
    status['ok'] = True
except BaseException as exc:
    status['error'] = repr(exc)
    raise
finally:
    status['elapsed_seconds'] = round(time.monotonic() - started, 3)
    (logs / 'smoke-status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
