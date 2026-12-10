"""Real Qt event-loop shutdown, isolated so exit/quit cannot poison pytest Qt."""
import os
import subprocess
import textwrap

import pytest


HARNESS = '''
import os
os.environ['AUTODUB_SMOKE'] = '1'
os.environ['_SMOKE_TEST'] = '1'
from PySide6.QtCore import QThread, QTimer
from PySide6.QtWidgets import QApplication, QWidget
from autodub_gui import app as ui
app = QApplication([])
stages = []
ui._smoke_stage = stages.append
class Window(QWidget):
    def _built_pages(self): return self.pages
    def closeEvent(self, event):
        if any(p.defer_close() for p in self.pages): event.ignore()
        else: event.accept()
window = Window()
window.show()
class Badge:
    def wait_for_idle(self): stages.append('badge-idle')
window.credit_badge = Badge()
result = {'code': 0}
timer = QTimer()
timer.start(1000)
'''


def run_qt(body):
    env = dict(os.environ, QT_QPA_PLATFORM='offscreen', AUTODUB_SMOKE='1', _SMOKE_TEST='1')
    env.pop('AUTODUB_SMOKE_TRACE', None)
    env.pop('VOXDUB_API_URL', None)
    env.pop('VOXDUB_API_KEY', None)
    proc = subprocess.run([os.sys.executable, '-c', HARNESS + textwrap.dedent(body)],
                          env=env, capture_output=True, text=True, timeout=15)
    assert proc.returncode == 0, proc.stdout + proc.stderr


@pytest.mark.parametrize('budget, expected', [(2, 0), (0, 1)])
def test_live_unparented_thread_and_deferred_close_are_drained(budget, expected):
    run_qt(f'''
class Work(QThread):
    def run(self): self.msleep(80)
class Page(QWidget):
    def __init__(self):
        super().__init__(window)
        self._worker = Work()  # deliberately no Qt parent
        self._worker.start()
        self.pending = True
        self._worker.finished.connect(lambda: setattr(self, 'pending', False))
    def defer_close(self): return self.pending
    def shutdown(self):
        assert not self._worker.isRunning()
        assert not self.pending
        stages.append('disposed')
window.pages = [Page()]
QTimer.singleShot(0, lambda: ui._schedule_smoke_shutdown(app, window, timer, result, budget={budget}))
assert app.exec() == {expected}
assert result['code'] == {expected}
assert not timer.isActive()
assert stages.index('disposed') < stages.index('shutdown-begin:window.close')
assert any('runningQThreads=' in s and 'Page._worker' in s for s in stages)
assert any('topLevelWidgets=' in s and 'quitLockEnabled=' in s for s in stages)
assert stages[-1] == 'shutdown-explicit-exit:{expected}'
''')


def test_template_real_shutdown_before_about_to_quit_and_hidden_close_veto():
    run_qt('''
from autodub_gui.template_studio_page import TemplateStudioPage
page = TemplateStudioPage(window)
window.pages = [page]
# A separate hidden tool rejects close: explicit exit follows owned teardown.
class Veto(QWidget):
    def closeEvent(self, event):
        stages.append('veto')
        event.ignore()
veto = Veto()
app.aboutToQuit.connect(lambda: stages.append('about-to-quit'))
QTimer.singleShot(0, lambda: ui._schedule_smoke_shutdown(app, window, timer, result))
assert app.exec() == 0
assert page._closing and page.quick_panel._closing
assert stages.index('shutdown-end:TemplateStudioPage.quick_panel.shutdown') < stages.index('about-to-quit')
assert stages.index('shutdown-end:window.close') < stages.index('about-to-quit')
assert 'shutdown-explicit-exit:0' in stages
''')


def test_teardown_exception_is_not_a_success():
    run_qt('''
class Page(QWidget):
    def defer_close(self): return False
    def shutdown(self): raise RuntimeError('teardown failed')
window.pages = [Page(window)]
QTimer.singleShot(0, lambda: ui._schedule_smoke_shutdown(app, window, timer, result))
assert app.exec() == 1
assert result['code'] == 1
assert 'shutdown-error:Page.shutdown' in stages
''')


def test_finished_thread_owner_waits_for_pending_callback():
    run_qt('''
class Work(QThread):
    def run(self): pass
class Page(QWidget):
    def __init__(self):
        super().__init__(window)
        self._worker = Work()
        self._worker.finished.connect(self.finished)
        self._worker.start()
        self._worker.wait()  # finished signal is queued, owner still pending
        assert not self._worker.isRunning()
    def finished(self):
        stages.append('finished-callback')
        self._worker = None
    def defer_close(self): return self._worker is not None
    def shutdown(self):
        assert self._worker is None
        stages.append('disposed')
window.pages = [Page()]
ui._schedule_smoke_shutdown(app, window, timer, result)
assert app.exec() == 0
assert stages.index('finished-callback') < stages.index('disposed')
''')


def test_deadline_never_exits_with_unresolved_owner():
    run_qt('''
class Page(QWidget):
    def defer_close(self): return True
    def shutdown(self): raise AssertionError('must preserve pending owner')
window.pages = [Page(window)]
ui._schedule_smoke_shutdown(app, window, timer, result, budget=0)
def inspect():
    assert result['code'] == 1
    assert window.isVisible()
    assert not any(s.startswith('shutdown-explicit-exit:') for s in stages)
    stages.append('test-stop')
    app.exit(0)  # harness only: no real worker was created
QTimer.singleShot(150, inspect)
assert app.exec() == 0
assert 'test-stop' in stages
assert any(s.startswith('shutdown-deadline-exceeded') for s in stages)
''')


def test_close_rejection_is_a_failure_and_is_not_bypassed():
    run_qt('''
window.pages = []
window.attempts = 0
def close_event(event):
    window.attempts += 1
    if window.attempts == 1: event.ignore()
    else: event.accept()
window.closeEvent = close_event
QTimer.singleShot(0, lambda: ui._schedule_smoke_shutdown(app, window, timer, result))
assert app.exec() == 1
assert window.attempts == 2
assert 'shutdown-close-rejected' in stages
assert stages[-1] == 'shutdown-explicit-exit:1'
''')
