"""Synthetic owned media only: real Qt clock/decoder, no speech-quality claim."""
import json
import subprocess
import time
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QEventLoop, QTimer
from PySide6.QtMultimedia import QMediaPlayer
from shiboken6 import isValid

from autodub_gui.pages.editor_page import EditorPage
from autodub_gui.video.player import VideoPlayer
from tests.test_editor_navigation_bridge import host


def pump(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(predicate, deadline, description, player):
    while not predicate() and time.monotonic() < deadline:
        pump(10)
    assert predicate(), (description, player.player.errorString(),
                         player.player.mediaStatus(), player.position())


@pytest.fixture(scope='module')
def synthetic_media(tmp_path_factory):
    path = tmp_path_factory.mktemp('synthetic-playback') / 'owned.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    'color=c=blue:s=160x90:r=25:d=4', '-f', 'lavfi', '-i',
                    'sine=frequency=440:duration=4', '-c:v', 'mpeg4',
                    '-c:a', 'aac', '-shortest', '-y', str(path)],
                   check=True, capture_output=True, timeout=10)
    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                            'format=duration', '-of', 'json', str(path)],
                           check=True, capture_output=True, timeout=5)
    assert float(json.loads(probe.stdout)['format']['duration']) == 4
    return path


@pytest.fixture
def live(synthetic_media, qapp):
    h = host((1, 2))
    p = h.player = VideoPlayer()
    # Explicit null audio output: exercise video decoder/clock without a device.
    p.player.setAudioOutput(None)
    h.review_replay = Mock()
    h._review_segment_id = 1
    h.timeline.set_position = Mock()
    h._segment = EditorPage._segment.__get__(h)
    h._segments = [dict(id=1, start=.6, end=1.5),
                   dict(id=2, start=2., end=2.8)]
    events = []
    p.player.positionChanged.connect(lambda ms: events.append(('position', ms)))
    p.player.playbackStateChanged.connect(lambda s: events.append(('state', s.name)))
    p.player.mediaStatusChanged.connect(lambda s: events.append(('status', s.name)))
    p.position_changed.connect(lambda seconds: EditorPage._on_position(h, seconds))
    deadline = time.monotonic() + 18
    try:
        assert p.open(str(synthetic_media))
        until(lambda: h.replay_segment(1, play=False), deadline, 'duration ready', p)
        pump(150)  # Complete automatic first-frame preview before normal replay.
        assert p.duration() == 4
        yield h, events, deadline
    finally:
        print('REAL_QT_EVENTS', events)
        resources = (p, p.player, p.audio, p.video_item.videoSink(),
                     p._timer, p._preview_timer)
        p.cleanup()
        assert not p._timer.isActive() and not p._preview_timer.isActive()
        assert p.player.source().isEmpty()
        p.deleteLater()
        # processEvents() alone does not deliver DeferredDelete outside exec().
        # Destroy the decoder and its outputs while the session app still lives.
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        qapp.processEvents()
        assert all(not isValid(resource) for resource in resources)


def progressing(h, deadline):
    assert h.replay_segment(1)
    assert abs(h.player.position() - .6) < .08
    until(lambda: h.player.position() > .85 and h.player.is_playing(),
          deadline, 'actual progression after seek', h.player)


def test_real_replay_stops_at_selected_end(live):
    h, events, deadline = live
    progressing(h, deadline)
    until(lambda: h._selection_end is None and not h.player.is_playing(),
          deadline, 'bounded replay pause', h.player)
    stopped = h.player.position()
    assert 1.5 <= stopped <= 1.68
    pump(220)
    assert abs(h.player.position() - stopped) < .03
    assert any(e[0] == 'position' and 850 < e[1] < 1500 for e in events)
    print('BOUNDED_STOP_SECONDS', stopped)


@pytest.mark.parametrize('handler', ['_on_segment_selected', '_on_timeline_click', '_review_seek'])
def test_real_selection_change_cancels_playback(live, handler):
    h, _, deadline = live
    progressing(h, deadline)
    getattr(EditorPage, handler)(h, .2 if handler == '_review_seek' else 2)
    assert h._selection_end is None
    assert not h.player.is_playing(), 'selection invalidation left old replay running'
    position = h.player.position()
    pump(200)
    assert abs(h.player.position() - position) < .03


def test_real_project_switch_and_missing_media(live, monkeypatch, tmp_path):
    import autodub.editor as backend
    import autodub_gui.projects as projects
    h, _, deadline = live
    progressing(h, deadline)
    h.has_unsaved_changes = lambda: False
    h._flush_edits = Mock()
    h._undo = Mock()
    for name in ('_dirty_ids', '_sub_dirty_ids', '_pending_edits', '_pending_subs'):
        setattr(h, name, {})
    monkeypatch.setattr(backend, 'load_work_dir', lambda _: NS(segments=[]))
    monkeypatch.setattr(projects, 'load_project', lambda _: NS(title='synthetic-new'))
    h._apply_state = lambda: h.player.open(str(tmp_path / 'missing.mp4'))
    assert h.open_work_dir(str(tmp_path))
    assert h._selection_end is None
    assert not h.player.source_path()
    assert h.player.player.source().isEmpty()
    assert not h.player.is_playing()
    assert not h.replay_segment(1)
    h.player.play()
    pump(220)
    assert not h.player.is_playing()
    assert h.player.player.source().isEmpty()


def test_real_replay_immediately_after_duration_ready(live):
    h, _, deadline = live
    assert h.player.open(h.player.source_path())
    until(lambda: h.replay_segment(1, play=False), deadline, 'new duration ready', h.player)
    assert h.replay_segment(1)
    pump(220)  # Cross the old 80-ms first-frame callback, without another seek.
    assert h.player.is_playing(), 'first-frame callback interrupted explicit replay'
    assert h.player.position() > .72
    until(lambda: h._selection_end is None and not h.player.is_playing(),
          deadline, 'early replay bounded stop', h.player)
    assert 1.5 <= h.player.position() <= 1.68
