"""Exercise session teardown in a fresh interpreter, including its exit status."""
import os
from pathlib import Path
import shutil
import subprocess
import sys


def test_dirty_template_session_teardown_exits_cleanly(tmp_path):
    root = Path(__file__).resolve().parents[1]
    # Copy the actual fixture, rather than reproducing its cleanup in the test.
    shutil.copyfile(root / 'tests/conftest.py', tmp_path / 'conftest.py')
    marker = tmp_path / 'destroyed'
    child = tmp_path / 'test_session.py'
    child.write_text('''
import time
import pytest
from PySide6.QtWidgets import QMessageBox
from autodub_gui.template_studio_page import TemplateStudioPage

# A close confirmation at final shutdown is a regression, never an answer to
# the user's unsaved-work question. Raising also bounds the old abort path.
def unexpected_confirmation(*args, **kwargs):
    raise AssertionError('session teardown entered unsaved workflow')
QMessageBox.question = unexpected_confirmation

pages = []  # Retain Python wrappers through the session's final cleanup.

@pytest.fixture
def owned_page(qapp):
    page = TemplateStudioPage()
    pages.append(page)
    page.select_template('announcement')
    page._changed()
    assert page._dirty
    assert page.player is not None
    page.destroyed.connect(lambda: open(MARKER, 'a').write('page\\n'))
    page.player.destroyed.connect(lambda: open(MARKER, 'a').write('media\\n'))
    yield page
    # The owner joins its real QThread before the session deletes survivors.
    worker = page._worker
    page.shutdown()
    assert not worker.isRunning()
    qapp.processEvents()  # Deliver finished: no running-work guard masks close.
    assert page._worker is None
    assert page._dirty  # Cleanup must not rewrite application state.
    # Intentionally omit deleteLater: this dirty page reaches the fallback.


def test_leftover(owned_page):
    owned_page._start(lambda: time.sleep(.05), lambda result: None)
    assert owned_page._worker is not None
'''.replace('MARKER', repr(str(marker))))
    env = os.environ.copy()
    env.setdefault('QT_QPA_PLATFORM', 'windows' if os.name == 'nt' else 'offscreen')
    env['PYTHONPATH'] = str(root) + os.pathsep + env.get('PYTHONPATH', '')
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', '--confcutdir', str(tmp_path),
         str(child)], cwd=root, env=env, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert '1 passed' in result.stdout
    assert sorted(marker.read_text().splitlines()) == ['media', 'page']
