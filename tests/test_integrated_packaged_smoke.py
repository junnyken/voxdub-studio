"""Contracts and source preparation only; never assert frozen runtime success locally."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest
from autodub_gui import tu_kiem_integrated as smoke

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('argv', [[], [smoke.FLAG], ['--bang-chung', '/tmp/unused'],
                                      [smoke.FLAG, '--bang-chung', '/tmp/unused', '--unknown']])
def test_required_argument_contract(argv):
    with pytest.raises(SystemExit) as exc:
        smoke.chay(argv)
    assert exc.value.code == 2


def test_no_clobber_relative_missing_parent_and_symlink(tmp_path):
    target = tmp_path / 'evidence'
    target.mkdir()
    (target / 'result.json').write_bytes(b'keep')
    for path in (target, Path('relative'), tmp_path / 'missing' / 'child'):
        assert smoke.chay([smoke.FLAG, '--bang-chung', str(path)]) == 2
    assert (target / 'result.json').read_bytes() == b'keep'
    link = tmp_path / 'link'
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        return  # Windows symlink privilege is optional; other cases still ran.
    assert smoke.chay([smoke.FLAG, '--bang-chung', str(link / 'child')]) == 2
    assert not (tmp_path / 'child').exists()


@pytest.mark.parametrize('entry', ['autodub_gui', 'autodub_gui.app', 'autodub_gui.tu_kiem_integrated'])
def test_nonfrozen_rejection_early_dispatch(tmp_path, entry):
    target = tmp_path / 'evidence'
    code = """
import runpy,sys
try:
    runpy.run_module(sys.argv.pop(1),run_name='__main__')
except SystemExit as exc:
    assert not any(k.startswith('PySide6') for k in sys.modules)
    assert 'autodub.config' not in sys.modules
    raise
"""
    result = subprocess.run([sys.executable, '-c', code, entry, smoke.FLAG,
                             '--bang-chung', str(target)], cwd=ROOT, capture_output=True, timeout=15)
    assert result.returncode == 4, result.stderr.decode(errors='replace')
    value = json.loads((target / 'result.json').read_text(encoding='utf-8'))
    assert value['frozen'] is False and value['ok'] is False
    assert value['stage'] == 'platform' and 'Requires frozen Windows' in value['error']
    assert value['synthetic'] and not value['human_uat_verified']
    assert value['speech_status'] == 'not_evaluated'
    assert list(target.iterdir()) == [target / 'result.json']


def test_source_widgets_synthetic_and_shutdown(tmp_path, qapp):
    from PySide6.QtWidgets import QFileDialog
    picker = QFileDialog.getSaveFileName
    evidence = dict(frozen=False, evidence_kind='source-preparation-only')
    smoke.exercise(tmp_path, evidence)
    assert QFileDialog.getSaveFileName == picker
    assert evidence['stage'] == 'complete' and evidence['caller_shutdown']
    assert evidence['frozen'] is False and evidence['synthetic']
    assert evidence['speech_status'] == 'not_evaluated' and not evidence['human_uat_verified']
    assert evidence['native_picker_interaction'] is False
    assert all(evidence['negative_blocks'].values())
    assert evidence['draft']['readback'] and evidence['draft']['no_clobber']
    assert evidence['cancellation']['status'] == 'cancelled_and_reaped_by_runner'
    assert not any(w.isVisible() for w in qapp.topLevelWidgets())


def test_failure_still_restores_picker_and_closes_caller(tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QFileDialog
    from autodub import guided_script_flow_tts_fit as F
    picker = QFileDialog.getSaveFileName
    def fail(*a, **kw):
        raise RuntimeError('injected probe failure')
    monkeypatch.setattr(F, 'probe_local_draft', fail)
    evidence = {}
    with pytest.raises(RuntimeError, match='injected probe failure'):
        smoke.exercise(tmp_path, evidence)
    assert QFileDialog.getSaveFileName == picker
    assert evidence['caller_shutdown']
    assert not any(w.isVisible() for w in qapp.topLevelWidgets())


def runner():
    spec = importlib.util.spec_from_file_location('integrated_caller', ROOT / 'scripts/verify_integrated_packaged.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_outer_timeout_kills_owned_tree_and_writes_failure_junit(tmp_path, monkeypatch):
    module = runner()
    exe = tmp_path / 'candidate.exe'
    exe.write_bytes(b'not executed')
    calls = []
    class Owned:
        pid = 123
        alive = True
        def wait(self, timeout):
            if self.alive:
                raise subprocess.TimeoutExpired('candidate', timeout)
            return 1
        def poll(self):
            return None if self.alive else 1
    process = Owned()
    monkeypatch.setattr(module.subprocess, 'Popen', lambda *a, **kw: process)
    def kill(argv, **kw):
        calls.append((argv, kw))
        process.alive = False
        return subprocess.CompletedProcess(argv, 0, b'killed', b'')
    monkeypatch.setattr(module.subprocess, 'run', kill)
    assert module.run(exe, tmp_path, timeout=.01) == 1
    assert calls[0][0] == ['taskkill.exe', '/PID', '123', '/T', '/F']
    assert calls[0][1]['timeout'] == 10 and not process.alive
    status = json.loads((tmp_path / 'integrated-process-status.json').read_text())
    assert status['timed_out'] and not status['ok']
    assert ET.parse(tmp_path / 'integrated-packaged-junit.xml').getroot().attrib['failures'] == '1'


def test_windows_build_dispatch_and_nonpublishing_workflow_contract():
    app = (ROOT / 'autodub_gui/app.py').read_text(encoding='utf-8')
    assert app.index('if "--tu-kiem-integrated"') < app.index('from autodub_gui import _frozen')
    assert '"autodub_gui.tu_kiem_integrated"' in (ROOT / 'autodub.spec').read_text()
    workflow = (ROOT / '.github/workflows/quick-windows-verify.yml').read_text()
    assert 'timeout-minutes: 40' in workflow and 'contents: read' in workflow
    assert workflow.index('Build actual offline candidate') < workflow.index('Frozen integrated synthetic widget')
    assert workflow.index('Frozen QUICK smoke') < workflow.index('Frozen integrated synthetic widget')
    step = workflow.split('      - name: Frozen integrated synthetic widget', 1)[1].split('      - name:', 1)[0]
    assert 'timeout-minutes: 2' in step
    assert '--exe dist/VoxDub/VoxDub.exe --logs ci-quick' in step
    assert 'if ($LASTEXITCODE -ne 0)' in step
    upload = workflow.split('      - name: Upload logs and evidence including failures', 1)[1]
    assert 'if: always()' in upload and 'ci-quick/**' in upload
    source = (ROOT / 'autodub_gui/tu_kiem_integrated.py').read_text()
    imports = [n.module for n in ast.walk(ast.parse(source)) if isinstance(n, ast.ImportFrom)]
    assert not any(n and (n.startswith('tests') or n.startswith('pytest')) for n in imports)
    assert 'socket.connect' in source and 'sys.addaudithook(offline)' in source


def test_font_probe_records_actual_codepoints_and_rejects_missing(qapp):
    from PySide6.QtGui import QFont
    supported = smoke.font_record(QFont('Arial'), 'ASCII Tiếng Việt Đặng')
    assert supported['ok'] and supported['raw_valid']
    assert 'U+1EBF' in supported['codepoints']
    missing = smoke.font_record(qapp.font(), 'A\U0010ffff')
    assert not missing['ok']
    assert 'U+10FFFF' in missing['missing']
    assert 'U+10FFFF' in missing['raw_missing']


def test_effective_label_font_failure_retains_screenshot_and_cleanup(tmp_path, qapp, monkeypatch):
    from PySide6.QtWidgets import QLabel
    from autodub_gui.flow_preview_panel import FlowPreviewDialog
    original = FlowPreviewDialog.__init__
    def invalid_label(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.layout().addWidget(QLabel('invalid glyph \U0010ffff', self))
    monkeypatch.setattr(FlowPreviewDialog, '__init__', invalid_label)
    evidence = {}
    with pytest.raises(RuntimeError, match='Qt font glyph support missing'):
        smoke.exercise(tmp_path, evidence)
    assert evidence['stage'] == 'font_glyphs'
    assert evidence['qt_fonts']['ok'] is False
    assert any('U+10FFFF' in w['missing'] for w in evidence['qt_fonts']['widgets'])
    assert evidence['screenshots'] and (tmp_path / 'SYNTHETIC-working.png').is_file()
    assert evidence['caller_shutdown']
    assert not any(w.isVisible() for w in qapp.topLevelWidgets())


def test_native_caller_and_font_gate_contract():
    source = (ROOT / 'scripts/verify_integrated_packaged.py').read_text()
    assert "QT_QPA_PLATFORM='windows'" in source
    assert "result['qt_platform'] == 'windows'" in source
    assert "result['qt_fonts']" in source
    assert "assert not record['missing']" in source
    assert 'pytest' not in source


@pytest.mark.parametrize('font_evidence', [None,
    dict(ok=False, family_count=0, families=[], widgets=[]),
    dict(ok=True, family_count=1, families=['Fake'], widgets=[dict(ok=True)],
         application=dict(ok=True, raw_valid=True, resolved_family='Fake', raw_family='Fake',
                          codepoints=['U+0041'], missing=['U+0041']))])
def test_caller_rejects_green_result_with_missing_or_invalid_font_evidence(tmp_path, monkeypatch, font_evidence):
    module = runner()
    exe = tmp_path / 'candidate.exe'
    exe.write_bytes(b'not executed')
    def launch(argv, **kwargs):
        assert kwargs['env']['QT_QPA_PLATFORM'] == 'windows'
        assert '--tu-kiem-integrated' in argv
        evidence = tmp_path / 'integrated-packaged-evidence'
        evidence.mkdir()
        result = dict(ok=True, frozen=True, platform='win32', executable=str(exe),
                      stage='complete', exit_code=0, evidence_kind='integrated-packaged-widget-diagnostic',
                      synthetic=True, speech_status='not_evaluated', human_uat_verified=False,
                      caller_shutdown=True, qt_platform='windows')
        if font_evidence is not None:
            result['qt_fonts'] = font_evidence
        (evidence / 'result.json').write_text(json.dumps(result))
        class Finished:
            pid = 123
            def wait(self, timeout): return 0
            def poll(self): return 0
        return Finished()
    monkeypatch.setattr(module.subprocess, 'Popen', launch)
    assert module.run(exe, tmp_path) == 1
    status = json.loads((tmp_path / 'integrated-process-status.json').read_text())
    assert status['exit_code'] == 0 and status['ok'] is False
    assert ET.parse(tmp_path / 'integrated-packaged-junit.xml').getroot().attrib['failures'] == '1'
