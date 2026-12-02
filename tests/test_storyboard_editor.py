"""Local storyboard snapshot, threaded dispatch and renderer evidence."""
import copy
import json
import subprocess
import threading
import time

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QWidget

from autodub_gui import storyboard_editor as editor


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(app, monkeypatch, tmp_path):
    p = editor.StoryboardEditorPage()
    p.load_payload({"extra": {"keep": True}, "storyboard": {"custom": 7, "scenes": [
        {"scene_id": "a", "asset": "old", "duration_s": 1, "clip_end_s": 4,
         "unknown": [1, 2]}]}}, str(tmp_path / "board.json"))
    monkeypatch.setattr(editor.QMessageBox, "critical", lambda *a: None)
    monkeypatch.setattr(editor.QMessageBox, "information", lambda *a: None)
    yield p
    p.shutdown()
    app.processEvents()
    p.deleteLater()


def drain(app, predicate, timeout=15):
    until = time.monotonic() + timeout
    while not predicate() and time.monotonic() < until:
        app.processEvents()
        time.sleep(.005)
    assert predicate(), "worker did not finish"


def dialogs(monkeypatch, tmp_path):
    monkeypatch.setattr(editor.QFileDialog, "getExistingDirectory", lambda *a: str(tmp_path))
    monkeypatch.setattr(editor.QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "out.mp4"), ""))


def test_snapshot_roundtrip_wrapper_unknown_and_clear_end(page):
    before = copy.deepcopy(page._payload)
    page.table.item(0, 4).setText("")
    page.table.item(0, 2).setText("2.5")
    assert page.save_file() is True
    saved = json.loads(open(page._path).read())
    assert saved["extra"] == before["extra"]
    assert saved["storyboard"]["custom"] == 7
    scene = saved["storyboard"]["scenes"][0]
    assert scene["unknown"] == [1, 2]
    assert "clip_end_s" not in scene
    assert saved["storyboard"]["duration_s"] == 2.5


@pytest.mark.parametrize("column,value", [(2,"nan"),(2,"inf"),(2,"0"),(2,"-1"),
    (2,"bad"),(3,"-1"),(3,"nan"),(4,"0"),(4,"inf")])
def test_invalid_preserves_file_and_payload(page, column, value):
    assert page.save_file()
    before = copy.deepcopy(page._payload)
    data = open(page._path, "rb").read()
    page.table.item(0, column).setText(value)
    assert page.save_file() is False
    assert page._payload == before
    assert open(page._path, "rb").read() == data


def test_cancel_blocks_dispatch(page, monkeypatch):
    page._path = None
    monkeypatch.setattr(editor.QFileDialog, "getSaveFileName", lambda *a: ("", ""))
    monkeypatch.setattr(editor, "StoryboardRenderWorker", lambda *a: pytest.fail("dispatched"))
    page.render()
    assert page._worker is None


def test_write_error_blocks_dispatch(page, monkeypatch):
    def fail(*a):
        raise OSError("disk full")
    before = copy.deepcopy(page._payload)
    monkeypatch.setattr(editor, "save_json_atomic", fail)
    monkeypatch.setattr(editor, "StoryboardRenderWorker", lambda *a: pytest.fail("dispatched"))
    page.render()
    assert page._payload == before


@pytest.mark.parametrize("failure", [False, True])
def test_thread_responsive_duplicate_navigation_and_signals(page, app, monkeypatch, tmp_path, failure):
    dialogs(monkeypatch, tmp_path)
    entered, release = threading.Event(), threading.Event()
    observed, errors, success = [], [], []
    def render(path, output, **kw):
        observed.append(json.loads(open(path).read()))
        entered.set()
        assert release.wait(5)
        if failure:
            raise RuntimeError("ffmpeg failed")
        return {"output": output}
    monkeypatch.setattr(editor, "render_storyboard", render)
    monkeypatch.setattr(editor.QMessageBox, "critical", lambda *a: errors.append(a))
    monkeypatch.setattr(editor.QMessageBox, "information", lambda *a: success.append(a))
    page.table.item(0, 2).setText("3")
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(1)
    page.render()
    worker = page._worker
    try:
        drain(app, entered.is_set)
        assert not page.render_button.isEnabled()
        assert page.progress.maximum() == 0
        page.render()
        page.hide()  # navigation preserves ownership
        page.close()  # refused while rendering
        assert page._worker is worker
        drain(app, lambda: bool(ticks))
        assert observed[0]["storyboard"]["duration_s"] == 3
    finally:
        release.set()
        drain(app, lambda: page._worker is None)
        timer.stop()
    assert page.render_button.isEnabled()
    assert bool(errors) == failure
    assert bool(success) != failure


def test_shutdown_waits_without_terminate(page, monkeypatch):
    calls = []
    class Worker:
        def wait(self):
            calls.append("wait")
    page._worker = Worker()
    page.shutdown()
    assert calls == ["wait"] and page._closing
    page._worker = None


def test_real_edited_board_duration_colors_order(page, app, monkeypatch, tmp_path):
    assets = tmp_path / "asset tiếng Việt"
    assets.mkdir()
    paths = []
    for color in ("red", "blue"):
        path = assets / f"{color}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                        f"color={color}:s=32x32:r=30:d=2", "-c:v", "libx264", str(path)], check=True)
        paths.append(str(path))
    page.load_payload({"scenes": [{"asset": paths[0], "duration_s": 1},
                                    {"asset": paths[0], "duration_s": 1}]}, page._path)
    # Actual edits determine both timing and scene order (blue then red).
    page.table.item(0, 5).setText(paths[1])
    page.table.item(0, 2).setText("0.6")
    page.table.item(1, 2).setText("0.8")
    dialogs(monkeypatch, tmp_path)
    monkeypatch.setattr(editor.QFileDialog, "getExistingDirectory", lambda *a: str(assets))
    real = editor.render_storyboard
    monkeypatch.setattr(editor, "render_storyboard", lambda *a, **kw: real(*a, **kw, width=32, height=32))
    errors = []
    monkeypatch.setattr(editor.QMessageBox, "critical", lambda *a: errors.append(a))
    page.render()
    drain(app, lambda: page._worker is None, timeout=40)
    assert not errors
    out = tmp_path / "out.mp4"
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(out)]))
    stream = probe["streams"][0]
    assert (stream["width"], stream["height"], stream["r_frame_rate"]) == (32,32,"30/1")
    assert abs(float(probe["format"]["duration"]) - 1.4) <= 2/30
    for when, channel in (("0.3", 2), ("1.0", 0)):
        rgb = subprocess.check_output(["ffmpeg", "-v", "error", "-ss", when, "-i", str(out),
            "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"])
        assert rgb[channel] > 180
        assert all(rgb[c] < 60 for c in range(3) if c != channel)


def test_parent_close_deferred_before_shutdown(page):
    from autodub_gui.app import MainWindow
    class Running:
        def isRunning(self):
            return True
    class Parent:
        def _built_pages(self):
            return [page]
    class Event:
        ignored = False
        def ignore(self):
            self.ignored = True
    page._worker = Running()
    event = Event()
    try:
        MainWindow.closeEvent(Parent(), event)
        assert event.ignored
        assert page.hint.text() == editor.WAITING
    finally:
        page._worker = None


def test_atomic_replace_failure_preserves_existing_file(page, monkeypatch):
    from autodub import utils
    assert page.save_file()
    before = open(page._path, "rb").read()
    payload = copy.deepcopy(page._payload)
    page.table.item(0, 2).setText("7")
    def fail(*a):
        raise OSError("replace denied")
    monkeypatch.setattr(utils.os, "replace", fail)
    assert not page.save_file()
    assert open(page._path, "rb").read() == before
    assert page._payload == payload


def test_actual_worker_shutdown_joins(page, app, monkeypatch, tmp_path):
    dialogs(monkeypatch, tmp_path)
    entered, release = threading.Event(), threading.Event()
    def render(*a, **kw):
        entered.set()
        assert release.wait(5)
        return {"output": str(tmp_path / "out.mp4")}
    monkeypatch.setattr(editor, "render_storyboard", render)
    page.render()
    drain(app, entered.is_set)
    worker = page._worker
    releaser = threading.Timer(.05, release.set)
    releaser.start()
    try:
        page.shutdown()  # aboutToQuit path: renderer finishes before teardown
        assert not worker.isRunning()
        assert page._closing
    finally:
        release.set()
        releaser.join()
        app.processEvents()
