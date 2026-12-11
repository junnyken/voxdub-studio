"""Invisible navigation contract; Qt offscreen, no DB/media/network workers."""
from types import SimpleNamespace as NS
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QListWidget, QListWidgetItem
from PySide6.QtMultimedia import QMediaPlayer

from autodub_gui.app import MainWindow, ROW_EDITOR, ROW_EDITOR_LAUNCHER
from autodub_gui.pages.editor_page import EditorPage


pytestmark = pytest.mark.usefixtures("qapp")


def host(ids=(1, "1", "chapter-a")):
    segments = [dict(id=i, start=n + .25, end=n + .75)
                for n, i in enumerate(ids)]
    rows = QListWidget()
    for i in ids:
        item = QListWidgetItem(str(i), rows)
        item.setData(Qt.ItemDataRole.UserRole, i)
    h = NS(_segments=segments, _selection_end=None, _work_dir="old",
           _show_tab=Mock(), timeline=NS(set_selected=Mock()),
           subtitles=NS(_filtered=list(segments), list=rows, highlight=Mock()),
           player=NS(seek=Mock(), play=Mock(), pause=Mock(), release=Mock(),
                     duration=lambda: 10., source_path=lambda: "existing.mp4",
                     player=NS(error=lambda: QMediaPlayer.Error.NoError,
                               mediaStatus=lambda: QMediaPlayer.MediaStatus.LoadedMedia)))
    for name in ("_navigation_segment", "navigate_to_segment", "replay_segment",
                 "_play_selection", "open_work_dir"):
        setattr(h, name, getattr(EditorPage, name).__get__(h))
    return h


def window(editor):
    launcher = NS(set_current_project=Mock())
    w = NS(switch_page=Mock(), _ensure_page=lambda row: editor,
           _page_widgets={ROW_EDITOR_LAUNCHER: launcher})
    return w, launcher


@pytest.mark.parametrize("segment_id", [1, "1", "chapter-a"])
def test_open_then_exact_typed_segment(segment_id, tmp_path):
    h = host()
    path = str(tmp_path)
    def load(work):
        h._work_dir = work
        return True
    h.open_work_dir = Mock(side_effect=load)
    w, launcher = window(h)
    MainWindow.open_editor(w, path, segment_id)
    h.timeline.set_selected.assert_called_once_with(segment_id)
    assert type(h.timeline.set_selected.call_args.args[0]) is type(segment_id)
    expected = next(s for s in h._segments if type(s['id']) is type(segment_id)
                    and s['id'] == segment_id)
    h.player.seek.assert_called_once_with(expected['start'])
    h.player.play.assert_not_called()
    launcher.set_current_project.assert_called_once()


@pytest.mark.parametrize("segment_id", [None, 99, True, 1.0, "01"])
def test_unknown_id_has_no_effect(segment_id):
    h = host()
    assert not h.navigate_to_segment(segment_id)
    h.player.seek.assert_not_called()
    h.subtitles.highlight.assert_not_called()


def test_filtered_segment_has_no_effect():
    h = host()
    h.subtitles._filtered.clear()
    assert not h.navigate_to_segment(1)
    h.player.seek.assert_not_called()


@pytest.mark.parametrize("status,identity", [(False, 'old'), (None, 'old'), (True, 'old')])
def test_open_cancel_failure_or_wrong_identity_never_navigates(status, identity, tmp_path):
    h = host()
    h.open_work_dir = Mock(return_value=status)
    h._work_dir = identity
    h.navigate_to_segment = Mock()
    w, launcher = window(h)
    MainWindow.open_editor(w, str(tmp_path), 1)
    h.navigate_to_segment.assert_not_called()
    launcher.set_current_project.assert_not_called()
    h.player.seek.assert_not_called()


def test_project_only_caller(tmp_path):
    h = host()
    h._work_dir = str(tmp_path)
    h.open_work_dir = Mock(return_value=True)
    h.navigate_to_segment = Mock()
    w, launcher = window(h)
    MainWindow.open_editor(w, str(tmp_path))
    h.open_work_dir.assert_called_once_with(str(tmp_path))
    h.navigate_to_segment.assert_not_called()
    launcher.set_current_project.assert_called_once()


@pytest.mark.parametrize("cancel", [True, False])
def test_loader_cancel_or_error_preserves_old_state(monkeypatch, cancel):
    import autodub.editor as backend
    import autodub_gui.pages.editor_page as module
    h = host()
    h._state = old_state = object()
    h.has_unsaved_changes = lambda: cancel
    h._flush_edits = Mock()
    monkeypatch.setattr(module, 'confirm_discard', lambda *a: False)
    monkeypatch.setattr(module.ConfirmDialog, 'show_error', Mock())
    monkeypatch.setattr(backend, 'load_work_dir', Mock(side_effect=backend.EditorError('bad')))
    assert h.open_work_dir('new') is False
    assert h._work_dir == 'old' and h._state is old_state
    h.player.release.assert_not_called()
    h._flush_edits.assert_not_called()


def test_success_loader_contract(monkeypatch):
    import autodub.editor as backend
    import autodub_gui.projects as projects
    h = host()
    state = NS(segments=[dict(id=7, start=2., end=3.)])
    h.has_unsaved_changes = lambda: False
    h._flush_edits = Mock()
    h._undo = Mock()
    for name in ('_dirty_ids', '_sub_dirty_ids', '_pending_edits', '_pending_subs'):
        setattr(h, name, {})
    h._apply_state = Mock()
    monkeypatch.setattr(backend, 'load_work_dir', lambda _: state)
    monkeypatch.setattr(projects, 'load_project', lambda _: NS(title='project'))
    assert h.open_work_dir('new') is True
    assert h._work_dir == 'new' and h._segments is state.segments
    assert h.navigate_to_segment(1) is False
    h._apply_state.assert_called_once()


def test_replay_exact_bounds_and_stop():
    h = host()
    assert h.replay_segment('1')
    h.player.seek.assert_called_once_with(1.25)
    h.player.play.assert_called_once()
    assert h._selection_end == 1.75
    h.timeline.set_position = Mock()
    h.player.current_segment = lambda: None
    EditorPage._on_position(h, 1.75)
    h.player.pause.assert_called_once()
    assert h._selection_end is None


@pytest.mark.parametrize('bounds', [(-1, 1), (2, 2), (3, 2), (0, 11),
                                    (float('nan'), 1), (0, float('inf')), (None, 1)])
def test_replay_rejects_unsafe_bounds(bounds):
    h = host()
    h._segments[0].update(start=bounds[0], end=bounds[1])
    assert not h.replay_segment(1)
    h.player.play.assert_not_called()
    h.player.seek.assert_not_called()


@pytest.mark.parametrize('reason', ['source', 'player', 'loading', 'error', 'duration', 'unknown'])
def test_replay_unavailable(reason):
    h = host()
    if reason == 'source': h.player.source_path = lambda: ''
    if reason == 'player': h.player.player = None
    if reason == 'loading': h.player.player.mediaStatus = lambda: QMediaPlayer.MediaStatus.LoadingMedia
    if reason == 'error': h.player.player.error = lambda: QMediaPlayer.Error.ResourceError
    if reason == 'duration': h.player.duration = lambda: 0
    assert not h.replay_segment(99 if reason == 'unknown' else 1)
    h.player.seek.assert_not_called()
    h.player.play.assert_not_called()
