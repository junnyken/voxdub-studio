"""Static/evidence validation only; these tests cannot certify native Windows."""
import importlib.util
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('windows_gate', ROOT / 'scripts/verify_guided_windows.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def junit(tmp_path):
    root = ET.Element('testsuites')
    suite = ET.SubElement(root, 'testsuite')
    for module in gate.MODULES:
        ET.SubElement(suite, 'testcase', classname='tests.' + module[:-3], name='test_fixture')
    native = ET.SubElement(suite, 'testcase',
                          classname='tests.test_guided_script_cache.' + gate.NATIVE[0],
                          name=gate.NATIVE[1])
    path = tmp_path / 'junit.xml'
    return root, suite, native, path


def test_parser_counts_observed_results(tmp_path):
    root, suite, native, path = junit(tmp_path)
    ET.SubElement(ET.SubElement(suite, 'testcase',
        classname='tests.test_guided_script_cache.CacheTests',
        name='test_safe_roots_paths_and_atomic_failure'), 'skipped')
    ET.ElementTree(root).write(path)
    result = gate.parse_junit(path)
    assert result == dict(collected=10, passed=9, failures=0, errors=0,
                          skipped=1, unexpected_skips=[], native_cache_passed=True,
                          missing_executed_modules=[])
    assert gate.evidence_errors(result) == []


@pytest.mark.parametrize('status', ['skipped', 'failure', 'error', 'absent'])
def test_native_cache_is_mandatory(tmp_path, status):
    root, suite, native, path = junit(tmp_path)
    if status == 'absent':
        suite.remove(native)
    else:
        ET.SubElement(native, status)
    ET.ElementTree(root).write(path)
    result = gate.parse_junit(path)
    assert not result['native_cache_passed']
    assert gate.evidence_errors(result)


def test_empty_collection_and_module_collection_error(tmp_path):
    path = tmp_path / 'empty.xml'
    path.write_text('<testsuites><testsuite/></testsuites>')
    assert gate.evidence_errors(gate.parse_junit(path))
    root, suite, native, path = junit(tmp_path)
    suite.remove(list(suite)[0])
    ET.SubElement(ET.SubElement(suite, 'testcase', name='collection'), 'error')
    ET.ElementTree(root).write(path)
    result = gate.parse_junit(path)
    assert result['errors'] == 1
    assert result['missing_executed_modules'] == [gate.MODULES[0]]
    assert gate.evidence_errors(result)


def test_non_windows_refused_and_stale_junit_removed(tmp_path, monkeypatch):
    if sys.platform == 'win32':
        pytest.skip('Linux refusal contract')
    monkeypatch.setattr(gate, 'OUTPUT', tmp_path)
    (tmp_path / 'junit.xml').write_text('<testsuite/>')
    assert gate.main() == 1
    evidence = json.loads((tmp_path / 'evidence.json').read_text())
    assert evidence['windows_verified'] is False
    assert evidence['results'] is None
    assert 'Windows native' in ' '.join(evidence['errors'])
    assert not (tmp_path / 'junit.xml').exists()
    assert (tmp_path / 'pytest.log').exists()


def test_workflow_runs_gate_in_windows_job_and_always_uploads():
    workflow = (ROOT / '.github/workflows/test.yml').read_text()
    job = workflow.split('\n  chay-that-windows:', 1)[1].split('\n  sinh-nhanh-deploy:', 1)[0]
    assert 'runs-on: windows-latest' in job
    assert 'run: python scripts/verify_guided_windows.py' in job
    assert 'QT_QPA_PLATFORM: offscreen' in job
    upload = job.split('- name: Upload VG7 Windows evidence', 1)[1].split('\n      - name:', 1)[0]
    assert 'if: always()' in upload
    assert 'uses: actions/upload-artifact@v4' in upload
    assert 'path: tests/artifacts/guided-windows/' in upload
    assert gate.MODULES == tuple('test_' + name + '.py' for name in (
        'guided_worker_transport', 'guided_script_asr', 'guided_script_cache',
        'guided_script_resume', 'guided_script_jobs', 'guided_script_draft',
        'guided_script_wizard', 'guided_ocr_resume'))


def test_unexpected_skip_cannot_hide_required_scenarios(tmp_path):
    root, suite, native, path = junit(tmp_path)
    ET.SubElement(ET.SubElement(suite, 'testcase',
        classname='tests.test_guided_script_wizard', name='test_full_draft_roundtrip_all_forms'), 'skipped')
    ET.ElementTree(root).write(path)
    result = gate.parse_junit(path)
    assert result['unexpected_skips']
    assert gate.evidence_errors(result)
