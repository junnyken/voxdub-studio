"""Bounded caller for the actual built Windows exe; never imports app/source helpers."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import time
import xml.etree.ElementTree as ET


def run(exe, logs, timeout=75):
    exe, logs = Path(exe).resolve(strict=True), Path(logs).resolve(strict=True)
    evidence = logs / 'integrated-packaged-evidence'
    status = dict(ok=False, timed_out=False, exit_code=None, timeout_seconds=timeout)
    proc = None
    started = time.monotonic()
    try:
        if evidence.exists():
            raise RuntimeError('Evidence directory must be NEW')
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM='windows', HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                   AUTODUB_SMOKE='1', AUTODUB_SMOKE_TRACE=str(logs / 'integrated-trace.log'))
        with (logs / 'integrated-stdout.log').open('xb') as out, (logs / 'integrated-stderr.log').open('xb') as err:
            proc = subprocess.Popen([str(exe), '--tu-kiem-integrated', '--bang-chung', str(evidence)],
                                    cwd=exe.parent, env=env, stdout=out, stderr=err)
            status['pid'] = proc.pid
            try:
                status['exit_code'] = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                status['timed_out'] = True
                raise RuntimeError('Frozen integrated diagnostic exceeded process-tree deadline')
        if status['exit_code'] != 0:
            raise RuntimeError('Frozen integrated diagnostic failed: ' + str(status['exit_code']))
        result = json.loads((evidence / 'result.json').read_text(encoding='utf-8'))
        assert result['ok'] is True and result['frozen'] is True and result['platform'] == 'win32'
        assert Path(result['executable']).resolve() == exe
        assert result['stage'] == 'complete' and result['exit_code'] == 0
        assert result['evidence_kind'] == 'integrated-packaged-widget-diagnostic'
        assert result['synthetic'] is True and result['speech_status'] == 'not_evaluated'
        assert result['human_uat_verified'] is False and result['caller_shutdown'] is True
        assert result['qt_platform'] == 'windows'
        fonts = result['qt_fonts']
        assert fonts['ok'] is True and fonts['family_count'] == len(fonts['families']) > 0
        assert fonts['widgets']
        for record in [fonts['application'], *fonts['widgets']]:
            assert record['ok'] is True and record['raw_valid'] is True
            assert record['resolved_family'] and record['raw_family'] and record['codepoints']
            assert not record['missing']
        assert result['draft']['readback'] and result['draft']['no_clobber']
        assert all(result['negative_blocks'][key] for key in ('invalid', 'stale', 'tamper'))
        assert result['fit']['report']['status'] == 'not_evaluated'
        assert result['cancellation']['status'] == 'cancelled_and_reaped_by_runner'
        assert result['cancellation']['progress_observed_before_cancel'] is True
        import hashlib
        for shot in result['screenshots']:
            path = Path(shot['path']).resolve(strict=True)
            assert path.parent == evidence and hashlib.sha256(path.read_bytes()).hexdigest() == shot['sha256']
        assert result['screenshots']
        status['ok'] = True
    except Exception as exc:
        status['error'] = repr(exc)
    finally:
        try:
            if proc is not None and proc.poll() is None:
                killed = subprocess.run(['taskkill.exe', '/PID', str(proc.pid), '/T', '/F'],
                                        capture_output=True, timeout=10, check=True)
                (logs / 'integrated-taskkill.log').write_bytes(killed.stdout + killed.stderr)
                proc.wait(timeout=5)
        except Exception as exc:
            status.update(ok=False, cleanup_error=repr(exc))
        status['elapsed_seconds'] = round(time.monotonic() - started, 3)
        (logs / 'integrated-process-status.json').write_text(json.dumps(status, indent=2), encoding='utf-8')
        suite = ET.Element('testsuite', name='frozen-integrated-synthetic-diagnostic', tests='1',
                           failures='0' if status['ok'] else '1')
        case = ET.SubElement(suite, 'testcase', name='actual-exe-windows-automated-widgets', time=str(status['elapsed_seconds']))
        if not status['ok']:
            ET.SubElement(case, 'failure', message=status.get('error', 'cleanup failed')).text = json.dumps(status)
        ET.SubElement(case, 'system-out').text = 'SYNTHETIC FIXTURE; no human UAT or speech success'
        ET.ElementTree(suite).write(logs / 'integrated-packaged-junit.xml', encoding='utf-8', xml_declaration=True)
    return 0 if status['ok'] else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', required=True)
    parser.add_argument('--logs', required=True)
    args = parser.parse_args()
    raise SystemExit(run(args.exe, args.logs))
