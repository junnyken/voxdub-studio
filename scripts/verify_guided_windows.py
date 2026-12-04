"""VG7 native Windows evidence; fixtures prove contracts, not ASR or audible UAT."""
import json
import os
from pathlib import Path, PureWindowsPath
import platform
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'tests' / 'artifacts' / 'guided-windows'
MODULES = tuple('test_' + name + '.py' for name in (
    'guided_worker_transport', 'guided_script_asr', 'guided_script_cache',
    'guided_script_resume', 'guided_script_jobs', 'guided_script_draft',
    'guided_script_wizard', 'guided_ocr_resume'))
NATIVE = ('WindowsNativeCacheTests',
          'test_native_roundtrip_immutable_conflict_and_directory_locks')


def parse_junit(path):
    """Count actual testcase elements, including collection errors; never infer passes."""
    root = ET.parse(path).getroot()
    cases = list(root.iter('testcase'))
    errors = len(list(root.iter('error')))
    failures = len(list(root.iter('failure')))
    skipped = sum(c.find('skipped') is not None for c in cases)
    unexpected_skips = [c.get('classname', '') + '.' + c.get('name', '')
                        for c in cases if c.find('skipped') is not None
                        and not (c.get('classname', '').startswith('tests.test_guided_script_cache.')
                                 and c.get('name') == 'test_safe_roots_paths_and_atomic_failure')]
    passed = [c for c in cases if not any(c.find(k) is not None
                                        for k in ('error', 'failure', 'skipped'))]
    executed_modules = {m for m in MODULES if any(
        m[:-3] in c.get('classname', '').split('.') for c in passed)}
    native = [c for c in cases if NATIVE[0] in c.get('classname', '').split('.')
              and c.get('name') == NATIVE[1]]
    native_passed = len(native) == 1 and native[0] in passed
    return dict(collected=len(cases), passed=len(passed), failures=failures,
                errors=errors, skipped=skipped, unexpected_skips=unexpected_skips,
                native_cache_passed=native_passed,
                missing_executed_modules=sorted(set(MODULES) - executed_modules))


def evidence_errors(results):
    errors = []
    if not results['collected']:
        errors.append('no tests collected')
    if results['failures'] or results['errors']:
        errors.append('pytest failures or errors')
    if not results['native_cache_passed']:
        errors.append('required WindowsNativeCacheTests did not pass (absent/skipped/failed)')
    if results['unexpected_skips']:
        errors.append('unexpected skipped tests: ' + ', '.join(results['unexpected_skips']))
    if results['missing_executed_modules']:
        errors.append('focused modules without passing tests: ' +
                      ', '.join(results['missing_executed_modules']))
    return errors


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    junit, log = OUTPUT / 'junit.xml', OUTPUT / 'pytest.log'
    # Never accept evidence left by an earlier invocation.
    junit.unlink(missing_ok=True)
    log.write_text('', encoding='utf-8')
    started = time.time()
    command = [sys.executable, '-m', 'pytest',
               *['tests/' + m for m in MODULES], '-q',
               '--junitxml=' + str(junit), '-o', 'junit_family=xunit2']
    report = dict(platform=platform.platform(), sys_platform=sys.platform,
                  os_name=os.name, python=sys.version, executable=sys.executable,
                  project_root=str(ROOT), command=command,
                  started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(started)),
                  timeout_seconds=900, windows_verified=False, results=None,
                  limitations=['Fake ASR/OCR adapters exercise protocol/state only.',
                               'No guided actual-engine inference or human-audible playback proof.',
                               'Operator UAT remains separate.'])
    errors = []
    try:
        report['sha'] = subprocess.check_output(
            ['git', 'rev-parse', 'HEAD'], cwd=ROOT, timeout=10,
            text=True, encoding='utf-8').strip()
        if not (os.name == 'nt' and sys.platform == 'win32'
                and PureWindowsPath(str(ROOT)).is_absolute()
                and PureWindowsPath(sys.executable).is_absolute()):
            raise RuntimeError('Windows native filesystem and Win32 paths required; Linux is not proof')
        env = os.environ.copy()
        env['QT_QPA_PLATFORM'] = 'offscreen'
        with log.open('w', encoding='utf-8') as stream:
            try:
                result = subprocess.run(command, cwd=ROOT, env=env, stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=900)
                report['pytest_exit_code'] = result.returncode
                if result.returncode != 0:
                    errors.append('pytest exited with ' + str(result.returncode))
            except subprocess.TimeoutExpired:
                errors.append('pytest timed out after 900 seconds')
        report['results'] = parse_junit(junit)
        errors.extend(evidence_errors(report['results']))
    except (OSError, RuntimeError, subprocess.SubprocessError, ET.ParseError) as exc:
        errors.append(type(exc).__name__ + ': ' + str(exc))
    report['elapsed_seconds'] = round(time.time() - started, 3)
    report['errors'] = errors
    report['windows_verified'] = not errors
    (OUTPUT / 'evidence.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
