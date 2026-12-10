# Native Windows source verification only. No build or release actions.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$RepositoryPath,
    [Parameter(Mandatory=$true)][string]$OutputPath,
    [Parameter(Mandatory=$true)][string]$PythonPath,
    [string]$PackagedExePath = '-'
)
$ErrorActionPreference = 'Stop'
try {
    if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
        throw 'Native Windows required; WSL/Linux is not Windows evidence.'
    }
    foreach ($p in @($RepositoryPath, $OutputPath, $PythonPath)) {
        if (-not [IO.Path]::IsPathRooted($p) -or $p.StartsWith('\\')) {
            throw 'Use explicit absolute local drive paths, not UNC paths.'
        }
    }
    if (Test-Path -LiteralPath $OutputPath) { throw 'Output destination already exists (no-clobber).' }
    $expectedEntry = Join-Path $RepositoryPath 'scripts/verify_quick_studio_windows.ps1'
    if ((Get-Item -LiteralPath $expectedEntry).FullName -ne $PSCommandPath) {
        throw 'Launch this entry from the specified repository.'
    }
    $python = (Get-Item -LiteralPath $PythonPath).FullName
    if ([IO.Path]::GetExtension($python) -ne '.exe') { throw 'PythonPath must be an existing native Python executable.' }
    $env:PYTHONIOENCODING = 'utf-8'
    $code = @'
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

MODULES = (
    'test_quick_template.py', 'test_quick_template_project.py',
    'test_quick_renderer.py', 'test_quick_demos.py',
    'test_quick_template_page.py', 'test_template_packaging.py',
)


def file_sha(path):
    with open(path, 'rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else _digest(stream)


def _digest(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


def junit_counts(path):
    root = ET.parse(path).getroot()
    cases = list(root.iter('testcase'))
    return dict(collected=len(cases), skipped=len(list(root.iter('skipped'))),
                failures=len(list(root.iter('failure'))), errors=len(list(root.iter('error'))))


def main(argv):
    repo, destination, python, packaged = argv
    output = Path(destination)
    # Atomic creation: never reuse evidence or touch an existing destination.
    output.mkdir(exist_ok=False)
    report = dict(started_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                  source_gate='not-tested', packaged_gate='unavailable',
                  packaged_reason='No verified quick-specific packaged smoke contract exists; executable is never launched.',
                  human_uat='not-tested', commands=[], errors=[], qt_platform='windows')
    exit_code = 1
    started = time.monotonic()
    env = os.environ.copy()
    env.update(QT_QPA_PLATFORM='windows', PYTHONIOENCODING='utf-8',
               PYTHONDONTWRITEBYTECODE='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1',
               VOX_QT2_DEEP_VERIFY='1', VOX_QT2_REGENERATE='0',
               TEMP=str(output / 'tmp'), TMP=str(output / 'tmp'))
    for key in ('VOXDUB_API_URL', 'VOXDUB_API_KEY'):
        env.pop(key, None)

    def run(args, name, seconds=30):
        remaining = min(seconds, 1800 - (time.monotonic() - started))
        if remaining <= 0:
            raise TimeoutError('Total 1800-second budget exhausted')
        record = dict(argv=args, log=name + '.log', exit_code=None, timed_out=False)
        report['commands'].append(record)
        with (output / record['log']).open('w', encoding='utf-8') as log:
            process = subprocess.Popen(args, cwd=repo, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                record['exit_code'] = process.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                record['timed_out'] = True
                # Terminate the owned process tree, including renderer children.
                subprocess.run(['taskkill.exe', '/PID', str(process.pid), '/T', '/F'],
                               stdout=log, stderr=subprocess.STDOUT, timeout=15)
                process.wait(timeout=15)
                record['exit_code'] = process.returncode
                raise TimeoutError(name + ' timed out')
        if record['exit_code'] != 0:
            raise RuntimeError(name + ' exited with ' + str(record['exit_code']))
        return (output / record['log']).read_text(encoding='utf-8', errors='replace').strip()

    try:
        if os.name != 'nt' or sys.platform != 'win32':
            raise RuntimeError('Native Windows Python required')
        repo = str(Path(repo).resolve(strict=True))
        if Path(__file__).name != '<stdin>':
            raise RuntimeError('Expected embedded stdin launch')
        if Path(python).resolve() != Path(sys.executable).resolve():
            raise RuntimeError('Python launch path mismatch')
        if sys.version_info < (3, 10):
            raise RuntimeError('Python >=3.10 required')
        report.update(repository=repo, python=sys.version, executable=sys.executable,
                      python_sha256=file_sha(sys.executable))
        (output / 'tmp').mkdir()
        expected = Path(repo) / 'scripts/verify_quick_studio_windows.ps1'
        if not expected.is_file():
            raise RuntimeError('Repository verification entry missing')
        report['entry_sha256'] = file_sha(expected)
        report['sha'] = run(['git', 'rev-parse', 'HEAD'], 'git-sha')
        report['worktree_status'] = run(['git', 'status', '--porcelain', '--untracked-files=normal'], 'git-status')
        report['tools'] = {}
        for tool in ('ffmpeg', 'ffprobe'):
            path = shutil.which(tool)
            if not path or Path(path).suffix.lower() != '.exe':
                raise RuntimeError('Existing native ' + tool + '.exe required on PATH')
            report['tools'][tool] = dict(path=path, sha256=file_sha(path),
                                        version=run([path, '-version'], tool))
        report['versions'] = run([python, '-c',
            'import pytest, PySide6; from PySide6.QtCore import qVersion; print("pytest", pytest.__version__); print("PySide6", PySide6.__version__); print("Qt", qVersion())'], 'python-versions')
        if packaged != '-':
            exe = Path(packaged).resolve(strict=True)
            if not exe.is_file() or exe.suffix.lower() != '.exe':
                raise RuntimeError('PackagedExePath must be an existing .exe')
            report['packaged_candidate'] = dict(path=str(exe), sha256=file_sha(exe), launched=False)
        # Child Python processes cannot open network connections. No providers/downloads.
        guard = output / 'offline-guard'
        guard.mkdir()
        (guard / 'sitecustomize.py').write_text(
            'import socket\ndef blocked(*a, **k):\n    raise RuntimeError("Offline verification: network disabled")\nsocket.socket.connect = blocked\nsocket.socket.connect_ex = blocked\nsocket.create_connection = blocked\nsocket.socket.sendto = blocked\n', encoding='utf-8')
        env['PYTHONPATH'] = str(guard) + os.pathsep + repo
        report['test_files'] = {}
        for module in MODULES:
            path = Path(repo) / 'tests' / module
            report['test_files'][module] = file_sha(path)
            xml = output / (module + '.xml')
            run([python, '-m', 'pytest', str(path), '-q', '-p', 'no:cacheprovider',
                 '--basetemp=' + str(output / ('data-' + module)),
                 '--junitxml=' + str(xml)], module, 300)
            counts = junit_counts(xml)
            report.setdefault('results', {})[module] = counts
            if not counts['collected'] or any(counts[k] for k in ('failures', 'errors')):
                raise RuntimeError(module + ': empty or failing evidence')
        report['source_gate'] = 'passed-with-skips' if any(r['skipped'] for r in report['results'].values()) else 'passed'
        exit_code = 0
    except Exception as exc:
        report['errors'].append(type(exc).__name__ + ': ' + str(exc))
        report['source_gate'] = 'failed'
    finally:
        report.update(exit_code=exit_code, elapsed_seconds=round(time.monotonic() - started, 3),
                      windows_uat_verified=False)
        (output / 'evidence.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
'@
    $code | & $python - $RepositoryPath $OutputPath $python $PackagedExePath
    $result = $LASTEXITCODE
    if ($null -eq $result) { throw 'Python returned no exit status.' }
    exit $result
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 2
}
