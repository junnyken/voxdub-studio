"""Embedded Python contracts + static wrapper checks, never Windows execution proof."""
import ast
from pathlib import Path
import shutil
import subprocess
import types

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'scripts/verify_quick_studio_windows.ps1'


def embedded():
    text = ENTRY.read_text(encoding='utf-8')
    code = text.split("    $code = @'\n", 1)[1].split("\n'@", 1)[0]
    module = types.ModuleType('quick_windows_gate')
    exec(compile(code, str(ENTRY), 'exec'), module.__dict__)
    return text, code, module


def test_embedded_python_and_bounded_native_wrapper():
    text, code, gate = embedded()
    ast.parse(code)
    for required in ('Win32NT', '$PSCommandPath', 'no-clobber', '$LASTEXITCODE',
                     'exit $result', 'exit 2', 'IsPathRooted'):
        assert required in text
    assert "QT_QPA_PLATFORM='windows'" in code
    assert '1800 -' in code and 'module, 300' in code
    assert "output.mkdir(exist_ok=False)" in code
    assert "sys.platform != 'win32'" in code
    assert "'taskkill.exe'" in code
    assert 'ThreadPool' not in code and 'shell=True' not in code
    assert all((ROOT / 'tests' / name).is_file() for name in gate.MODULES)


def test_hash_and_observed_junit_counts(tmp_path):
    _, _, gate = embedded()
    data = tmp_path / 'data'
    data.write_bytes(b'abc')
    assert gate.file_sha(data) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
    xml = tmp_path / 'junit.xml'
    xml.write_text('<testsuites><testsuite><testcase/><testcase><skipped/></testcase>'
                   '<testcase><failure/></testcase><testcase><error/></testcase>'
                   '</testsuite></testsuites>')
    assert gate.junit_counts(xml) == dict(collected=4, skipped=1, failures=1, errors=1)
    xml.write_text('<testsuites/>')
    assert gate.junit_counts(xml)['collected'] == 0


def test_existing_output_is_untouched(tmp_path):
    _, _, gate = embedded()
    marker = tmp_path / 'evidence.json'
    marker.write_text('old evidence')
    with pytest.raises(FileExistsError):
        gate.main([str(ROOT), str(tmp_path), 'unused', '-'])
    assert marker.read_text() == 'old evidence'


def test_package_gate_never_launches_unverified_flags():
    _, code, _ = embedded()
    assert "packaged_gate='unavailable'" in code
    assert 'launched=False' in code
    assert '--tu-kiem-template' not in code
    assert 'AUTODUB_SMOKE' not in code
    assert "run([str(exe)" not in code
    assert 'windows_uat_verified=False' in code
    assert 'socket.socket.connect = blocked' in code


def test_powershell_parse_only_when_available():
    pwsh = shutil.which('pwsh')
    if not pwsh:
        pytest.skip('pwsh unavailable; no PowerShell parse or execution claimed')
    # Parser only: does not invoke the verification entry or its native commands.
    command = ('$tokens=$null; $errors=$null; '
               '[System.Management.Automation.Language.Parser]::ParseFile('
               "'" + str(ENTRY).replace("'", "''") + "', [ref]$tokens, [ref]$errors) | Out-Null; "
               'if ($errors.Count) { $errors | Out-String | Write-Error; exit 1 }; exit 0')
    result = subprocess.run([pwsh, '-NoProfile', '-NonInteractive', '-Command', command],
                            capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr
