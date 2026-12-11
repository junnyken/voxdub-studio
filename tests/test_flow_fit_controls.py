"""Real QThread + owned fake local executable, real PCM; no model execution."""
import json
import os
import time
import threading
import sys
import subprocess
from pathlib import Path

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest

from tests.test_flow_draft_panel import editor, create
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact
from autodub_gui import flow_fit_copy as C
from autodub import guided_script_flow_tts_fit as F


def wait(qapp, predicate, seconds=5):
    end = time.monotonic() + seconds
    while not predicate() and time.monotonic() < end:
        qapp.processEvents()
        QTest.qWait(10)
    assert predicate()


@pytest.fixture
def local(editor, tmp_path, monkeypatch, qapp):
    d, _ = editor
    root = tmp_path / 'local có dấu'
    model = root / 'models/vieneu'
    model.mkdir(parents=True)
    (model / 'voices.json').write_text(json.dumps([dict(name='test', label='Giọng fixture')]))
    (model / 'installed_ok.json').write_text('{}')
    executable = root / '.venv-vieneu' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    executable.parent.mkdir(parents=True)
    executable.touch()
    worker = root / 'fake_worker.py'
    worker.write_text("""
import json,sys,wave,time,os
from pathlib import Path
r=json.loads(sys.stdin.readline())
root=Path(__file__).resolve().parent
Path(root/'observed').write_text(json.dumps(dict(pid=os.getpid(),wav=r['out'])))
if (root/'spawn').exists():
    import subprocess
    child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'])
    (root/'descendant').write_text(str(child.pid))
    import signal
    def stop(*args):
        child.terminate()
        child.wait()
        sys.exit(1)
    signal.signal(signal.SIGTERM, stop)
with wave.open(r['out'],'wb') as w:
    w.setparams((1,2,8000,0,'NONE','not compressed'))
    w.writeframes(b'\\0\\0'*8000)
print('{"ready":true}',flush=True)
time.sleep(float((root/'delay').read_text()))
print('{"ok":true}',flush=True)
""")
    # Real child/PCM on either OS, without a local engine or shebang launcher.
    popen = subprocess.Popen
    def launch(cmd, *args, **kwargs):
        if str(cmd[0]) == str(executable):
            cmd = [sys.executable, str(worker), *cmd[2:]]
        return popen(cmd, *args, **kwargs)
    monkeypatch.setattr(F.subprocess, 'Popen', launch)
    (root / 'delay').write_text('0.1')
    create(d)
    d.draft_text.setPlainText('Đây là chữ fixture.')
    d.apply_draft.click()
    d.fit_root = root
    d.refresh_catalog()
    d.fit_voice.setCurrentIndex(1)
    d.fit_style.setCurrentIndex(1)
    yield d, root
    if d.fit_job is not None:
        d.stop_fit(C.CANCELLED)
        wait(qapp, lambda: d.fit_job is None)


def observed(root):
    return json.loads((root / 'observed').read_text())


def assert_process_stopped(pid):
    if os.name == 'nt':
        # Windows os.kill(pid, 0) terminates; query the exit status instead.
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            assert ctypes.get_last_error() == 87
            return
        try:
            code = wintypes.DWORD()
            assert kernel.GetExitCodeProcess(handle, ctypes.byref(code))
            assert code.value != 259  # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    else:
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def cleaned(root):
    info = observed(root)
    assert not Path(info['wav']).parent.exists()
    assert_process_stopped(info['pid'])


def test_valid_responsive_duplicate_and_capture(local, qapp):
    d, root = local
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(5)
    d.fit_measure.click()
    job = d.fit_job
    d.start_fit()
    assert d.fit_job is job and not d.fit_measure.isEnabled()
    wait(qapp, lambda: d.fit_job is None)
    timer.stop()
    assert ticks and d.fit_result['duration_s'] == 1
    assert 'Không vượt ngân sách' in d.fit_status.text()
    cleaned(root)
    from autodub_gui import theme, tokens
    from PySide6.QtGui import QImage, QPainter, QColor
    qapp.setStyleSheet(theme.STYLESHEET)
    d.resize(1280, 1200)
    d.show()
    qapp.processEvents()
    qapp.processEvents()
    shot = d.grab()
    image = QImage(shot.width(), shot.height()+48, QImage.Format_ARGB32)
    image.fill(QColor(tokens.BG_APP))
    painter = QPainter(image)
    painter.setPen(QColor(tokens.WARNING))
    painter.drawText(16, 30, 'SYNTHETIC · Fake local child + silent PCM WAV; no model / speech evidence')
    painter.drawPixmap(0, 48, shot)
    painter.end()
    assert image.save(str(root / 'vg7-tts-fit-qt.png'))


@pytest.mark.parametrize('change', ['text', 'voice', 'style', 'mode', 'session', 'brief',
                                    'attachment', 'budget', 'catalog', 'runtime'])
def test_stale_running_never_applies(local, qapp, change):
    d, root = local
    (root/'delay').write_text('10')
    d.start_fit()
    wait(qapp, lambda: (root/'observed').exists())
    if change == 'text':
        d.draft_text.setPlainText('changed')
        d.draft_text.setPlainText(d.selected_line()['text'])
    if change == 'voice': d.fit_voice.setCurrentIndex(0)
    if change == 'style': d.fit_style.setCurrentIndex(2)
    if change == 'mode': d.mode.setCurrentIndex(1)
    if change == 'session': d.owner.session = None
    if change == 'brief': d.owner._read_brief = lambda: {}
    if change == 'attachment': d.attachment = None
    if change == 'budget': d.draft['lines'][0]['duration_s'] = 2
    if change == 'catalog': (root/'models/vieneu/voices.json').write_text('[]')
    if change == 'runtime': (root/'models/vieneu/installed_ok.json').write_text('{"changed":true}')
    wait(qapp, lambda: d.fit_job is None)
    assert d.fit_result is None and 'Chưa có số đo' in d.fit_status.text()
    cleaned(root)


@pytest.mark.parametrize('action', ['cancel', 'close', 'reject', 'owner_close'])
def test_cancel_and_close_owned_cleanup(local, qapp, action):
    d, root = local
    (root/'delay').write_text('20')
    d.show()
    d.start_fit()
    job = d.fit_job
    finished = threading.Event()
    job.finished.connect(finished.set, Qt.DirectConnection)
    wait(qapp, lambda: (root/'observed').exists())
    start = time.monotonic()
    if action == 'cancel': d.fit_cancel.click()
    if action == 'close': d.close()
    if action == 'reject': d.reject()
    if action == 'owner_close': d.owner.close()
    assert time.monotonic()-start < .2
    wait(qapp, lambda: d.fit_job is None)
    assert finished.is_set()
    assert d.fit_result is None
    cleaned(root)


def test_timeout(local, qapp, monkeypatch):
    d, root = local
    (root/'delay').write_text('20')
    probe = F.probe_local_draft
    def short(*args, **kwargs):
        kwargs['timeout_s'] = .25
        return probe(*args, **kwargs)
    monkeypatch.setattr(F, 'probe_local_draft', short)
    d.start_fit()
    wait(qapp, lambda: d.fit_job is None)
    assert d.fit_status.text() == C.TIMEOUT and d.fit_result is None
    cleaned(root)


def test_missing_actual_assets(editor, qapp):
    d, _ = editor
    create(d)
    d.draft_text.setPlainText('Test')
    d.apply_draft.click()
    # Actual app root lookup, no fake catalog/runtime, no model execution.
    from autodub.utils import app_root
    assert d.fit_root == Path(app_root()).resolve()
    # Explicitly point at an unavailable installation; never infer sibling assets.
    d.fit_root = d.fit_root / 'nonexistent-tts-install'
    d.poll_fit()
    assert d.fit_status.text() == C.CATALOG
    assert not d.fit_measure.isEnabled()


def test_dirty_disabled_and_missing_engine(local, qapp):
    d, root = local
    d.draft_text.setPlainText('not applied')
    assert not d.fit_measure.isEnabled() and d.fit_status.text() == C.DIRTY
    d.draft_text.setPlainText(d.selected_line()['text'])
    (root/'.venv-vieneu'/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')).unlink()
    d.poll_fit()
    assert not d.fit_measure.isEnabled()
    # Helper returns truthful unavailable error without launching any child.
    report = F.probe_local_draft(d.draft, d.envelope['preview'], d.owner.session,
        d.attachment, d.owner._read_brief(), **d.draft_options(), line_id=d._selected_id,
        voice='test', root=root)
    assert report['error'] == 'local_vieneu_not_installed' and report['duration_s'] is None


def test_descendant_cleanup(local, qapp):
    d, root = local
    (root/'delay').write_text('20')
    (root/'spawn').touch()
    d.start_fit()
    wait(qapp, lambda: (root/'descendant').exists())
    pid = int((root/'descendant').read_text())
    d.fit_cancel.click()
    wait(qapp, lambda: d.fit_job is None)
    cleaned(root)
    assert_process_stopped(pid)


def test_actual_installed_catalog_no_engine_execution(local):
    d, _ = local
    d.fit_voice.setCurrentIndex(0)
    d.fit_style.setCurrentIndex(0)
    actual = json.loads((d.fit_root/'models/vieneu/voices.json').read_text())
    assert [d.fit_voice.itemData(i) for i in range(1, d.fit_voice.count())] == [
        voice['name'] for voice in actual]
    assert d.fit_voice.currentData() is None and d.fit_style.currentData() is None
    assert d.fit_job is None


@pytest.mark.parametrize('status', ['measured_overrun', 'not_evaluated', 'invalid'])
def test_result_validation_and_overrun(local, qapp, monkeypatch, status):
    d, root = local
    probe = F.probe_local_draft
    def altered(*a, **kw):
        result = probe(*a, **kw)
        if status == 'measured_overrun':
            result.update(status=status, duration_s=4, overrun_s=1)
        elif status == 'invalid':
            result.update(duration_s=float('nan'))
        else:
            result.update(status=status, duration_s=None, overrun_s=None, error='bad protocol')
        return result
    monkeypatch.setattr(F, 'probe_local_draft', altered)
    d.start_fit()
    wait(qapp, lambda: d.fit_job is None)
    if status == 'measured_overrun':
        assert 'Vượt 1s' in d.fit_status.text() and d.fit_result is not None
    else:
        assert d.fit_status.text() == C.ERROR and d.fit_result is None
    cleaned(root)


def test_late_success_after_cancel_never_binds(local, qapp, monkeypatch):
    import tempfile
    import wave
    d, root = local
    entered = threading.Event()
    def late(draft, preview, session, attachment, brief, **kwargs):
        request = F.fit_request(draft, preview, session, attachment, brief,
            intent=kwargs['intent'], fill_content=kwargs['fill_content'],
            line_id=kwargs['line_id'], voice=kwargs['voice'], style=kwargs['style'])
        entered.set()
        kwargs['cancel_event'].wait(2)
        # Simulate a completed successful response racing with cancellation.
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'late.wav'
            with wave.open(str(path), 'wb') as stream:
                stream.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
                stream.writeframes(b'\0\0'*8000)
            return F.measure_owned_wav(request, path)
    monkeypatch.setattr(F, 'probe_local_draft', late)
    d.start_fit()
    wait(qapp, entered.is_set)
    d.fit_cancel.click()
    wait(qapp, lambda: d.fit_job is None)
    assert d.fit_result is None and d.fit_status.text() == C.CANCELLED


def test_unavailable_assets_at_actual_root_no_launch(editor, monkeypatch):
    d, _ = editor
    create(d)
    d.draft_text.setPlainText('Chỉ kiểm tra tài nguyên thiếu.')
    d.apply_draft.click()
    voice = 'fixture'  # Runtime availability fails before catalog lookup.
    python = d.fit_root/'.venv-vieneu'/('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    is_file = Path.is_file
    monkeypatch.setattr(Path, 'is_file', lambda path: False if path == python else is_file(path))
    monkeypatch.setattr(F.subprocess, 'run', lambda *a, **kw: pytest.fail('must not launch model'))
    report = F.probe_local_draft(d.draft, d.envelope['preview'], d.owner.session,
        d.attachment, d.owner._read_brief(), **d.draft_options(), line_id=d._selected_id,
        voice=voice, root=d.fit_root)
    assert report['error'] == 'local_vieneu_not_installed'
    assert report['duration_s'] is None


def test_frozen_controls_use_executable_root(request, tmp_path, monkeypatch, qapp):
    """Simulated onedir layout, not a Windows build or synthesis test."""
    import sys

    root = tmp_path / 'Ứng dụng có dấu'
    model = root / 'models/vieneu'
    model.mkdir(parents=True)
    (model / 'voices.json').write_text(json.dumps([{'name': 'fixture'}]))
    (model / 'installed_ok.json').write_text('{}')
    python = root / '.venv-vieneu' / (
        'Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    python.parent.mkdir(parents=True)
    python.touch()
    bundle = root / 'data'
    worker = bundle / 'autodub/speech/tts/vieneu_worker.py'
    worker.parent.mkdir(parents=True)
    worker.write_text('# fixture')
    monkeypatch.setattr(sys, 'frozen', True, raising=False)
    monkeypatch.setattr(sys, 'executable', str(root / 'VoxDub.exe'))
    monkeypatch.setattr(sys, '_MEIPASS', str(bundle), raising=False)
    monkeypatch.chdir(tmp_path)
    d, _ = request.getfixturevalue('editor')
    assert d.fit_root == root
    assert d.fit_voice.itemData(1) == 'fixture'
    paths = {entry[0] for entry in d.runtime_identity()}
    assert paths == {str(model / 'voices.json'), str(model / 'installed_ok.json'),
                     str(python), str(worker)}
