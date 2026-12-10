"""QUICK packaged contract; opt-in source render is never Windows evidence."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from autodub_gui import tu_kiem_quick_template as smoke

ROOT = Path(__file__).resolve().parents[1]


def test_flag_contract_and_no_clobber(tmp_path):
    destination = tmp_path / 'evidence'
    destination.mkdir()
    sentinel = destination / 'result.json'
    sentinel.write_bytes(b'owned evidence')
    assert smoke.chay([smoke.FLAG, '--bang-chung', str(destination)]) == 2
    assert sentinel.read_bytes() == b'owned evidence'
    assert sorted(p.name for p in destination.iterdir()) == ['result.json']
    assert smoke.chay([smoke.FLAG, '--bang-chung', 'relative-evidence']) == 2
    assert smoke.chay([smoke.FLAG, '--bang-chung', str(tmp_path / 'missing' / 'child')]) == 2


def test_symlink_parent_refused(tmp_path):
    link = tmp_path / 'link'
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip('Symlink privilege unavailable')
    assert smoke.chay([smoke.FLAG, '--bang-chung', str(link / 'evidence')]) == 2
    assert not (tmp_path / 'evidence').exists()


@pytest.mark.parametrize('entry', ['autodub_gui', 'autodub_gui.app', 'autodub_gui.tu_kiem_quick_template'])
def test_nonpackaged_dispatch_exits_before_gui_config(tmp_path, entry):
    if sys.platform == 'win32' and getattr(sys, 'frozen', False):
        pytest.skip('Source-only refusal check')
    destination = tmp_path / 'evidence'
    result = subprocess.run([sys.executable, '-m', entry, smoke.FLAG, '--bang-chung', str(destination)],
                            cwd=ROOT, capture_output=True, timeout=20)
    assert result.returncode == 4, result.stderr.decode(errors='replace')
    evidence = json.loads((destination / 'result.json').read_text(encoding='utf-8'))
    assert evidence['exit_code'] == 4 and evidence['stage'] == 'platform'
    assert not evidence['ok'] and not evidence['windows_uat_verified']
    assert not evidence['human_review'] and not evidence['gui_playback_tested']
    assert 'Requires frozen Windows' in evidence['exception']
    assert list(destination.iterdir()) == [destination / 'result.json']


def test_missing_required_arguments():
    with pytest.raises(SystemExit) as exc:
        smoke.chay([smoke.FLAG])
    assert exc.value.code == 2


def test_early_dispatch_and_no_pytest_runtime_dependency():
    app = ast.parse((ROOT / 'autodub_gui/app.py').read_text(encoding='utf-8'))
    branch = next(node for node in app.body if isinstance(node, ast.If) and smoke.FLAG in ast.unparse(node.test))
    frozen = next(node for node in app.body if isinstance(node, ast.ImportFrom) and node.module == 'autodub_gui')
    assert branch.lineno < frozen.lineno
    source = (ROOT / 'autodub_gui/tu_kiem_quick_template.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    imports = [node for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert all('pytest' not in ast.unparse(node) for node in imports)
    assert not any(isinstance(node, ast.Attribute) and node.attr == 'mark_reviewed' for node in ast.walk(tree))
    assert '"autodub_gui.tu_kiem_quick_template"' in (ROOT / 'autodub.spec').read_text(encoding='utf-8')


def test_failure_status_retains_partial_evidence(tmp_path, monkeypatch):
    # Wrapper failure serialization only: this is NOT packaged execution evidence.
    from autodub_gui import _frozen
    monkeypatch.setattr(smoke.sys, 'platform', 'win32')
    monkeypatch.setattr(smoke.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(_frozen, 'init', lambda: None)
    monkeypatch.setattr(smoke.sys, 'addaudithook', lambda hook: None)
    def fail(root, evidence):
        evidence['stage'] = 'injected-failure'
        raise RuntimeError('missing local tool')
    monkeypatch.setattr(smoke, 'exercise', fail)
    destination = tmp_path / 'evidence'
    assert smoke.chay([smoke.FLAG, '--bang-chung', str(destination)]) == 4
    data = json.loads((destination / 'result.json').read_text(encoding='utf-8'))
    assert data['exit_code'] == 4 and not data['ok']
    assert data['stage'] == 'injected-failure'
    assert data['exception'] == 'missing local tool'


@pytest.mark.skipif(os.environ.get('VOX_QUICK_PACKAGED_SOURCE_SMOKE') != '1',
                    reason='Opt-in render: coordinate with concurrent media worker first')
def test_real_source_all_three_runtime_smoke(tmp_path):
    evidence = dict(evidence_kind='source-linux-or-source-windows; NOT packaged Windows',
                    human_review=False, windows_uat_verified=False)
    smoke.exercise(tmp_path, evidence)
    assert evidence['stage'] == 'complete'
    assert {p['id'] for p in evidence['profiles']} == {'product-clean', 'service-rhythm', 'announcement-story'}
    for record in evidence['profiles']:
        assert record['decoded_frames']['count'] == 12
        assert record['unreviewed_export_blocked']['rejected']
        assert record['stale_export_blocked']['rejected']
        assert len(record['negatives']) == 4
