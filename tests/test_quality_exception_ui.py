"""Quality review UI, offline. No providers, network, or real playback."""
import copy
from types import SimpleNamespace as NS
import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from PySide6.QtCore import Qt

from autodub.config import Settings
from autodub.workdir import data_path
from autodub_gui.pages.quality_page import QualityPage
from autodub_gui.quality_review import review_report
from autodub_gui.quality_copy import COPY
from autodub.timing_evidence import SCHEMA, SOURCE


pytestmark = pytest.mark.usefixtures("qapp")


def report():
    return dict(summary=dict(segments_total=1, segments_ok=1,
        segments_over_budget=0, segments_speed_fallback=0,
        segments_postprocess_fallback=0, max_shift_s=0,
        segments_shifted=0, segments_compressed=0, segments_overlapped=0,
        total_overlap_s=0), per_segment=[], measurement_evidence=dict(timing=dict(
        schema=SCHEMA, source=SOURCE, status='complete', segments_total=1,
        segments_measured=1, segment_ids=[7])))


def write(tmp_path, value):
    path = data_path(str(tmp_path), 'quality_report.json')
    from pathlib import Path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(value), encoding='utf8')
    return Path(path)


@pytest.mark.parametrize('status', ['pass', 'fail', 'not_evaluated'])
def test_strict_ui_and_current_policy(tmp_path, status):
    settings = Settings()
    value = report()
    if status == 'not_evaluated':
        del value['measurement_evidence']
    if status == 'fail':
        value['summary'].update(segments_total=2, segments_ok=1, segments_over_budget=1)
        value['measurement_evidence']['timing'].update(segments_total=2, segments_measured=2, segment_ids=[7, 8])
        value['per_segment'] = [dict(id=7, over_budget_chars=2)]
    write(tmp_path, value)
    page = QualityPage(lambda: settings)
    page._load_report(str(tmp_path))
    assert page._review_status == status
    assert COPY['naturalness'] in [x.text() for x in page.findChildren(__import__('PySide6.QtWidgets', fromlist=['QLabel']).QLabel)]
    before = copy.deepcopy(value)
    _, _, policy = review_report(value, settings)
    assert value == before
    assert policy['max_over_budget_ratio'] == settings.quality_gate_max_over_budget_ratio
    if status == 'fail':
        settings.quality_gate_max_over_budget_ratio = 1
        assert review_report(value, settings)[0].status == 'warn'


@pytest.mark.parametrize('ident', [7, '7', None, True, 7.0])
def test_typed_targets_and_project_issues(tmp_path, monkeypatch, ident):
    value = report()
    value['summary'].update(segments_ok=0, segments_over_budget=1)
    value['per_segment'] = [dict(id=ident, over_budget_chars=2)]
    write(tmp_path, value)
    page = QualityPage(Settings)
    page._load_report(str(tmp_path))
    monkeypatch.setattr(page, '_current_work_dir', lambda: str(tmp_path))
    opened = Mock()
    monkeypatch.setattr(page, 'window', lambda: type('Host', (), {'open_editor': staticmethod(opened)})())
    row = next(i for i, r in enumerate(page._exceptions) if r['code'] == 'over_budget_chars')
    page.exception_table.selectRow(row)
    page._open_exception()
    if type(ident) in (int, str):
        opened.assert_called_once_with(str(tmp_path), ident)
        assert type(opened.call_args.args[1]) is type(ident)
    else:
        opened.assert_not_called()
        assert not page.open_sentence.isEnabled()


def test_distinct_missing_invalid_denied_and_no_old_report(tmp_path, monkeypatch):
    page = QualityPage(Settings)
    page._load_report(str(tmp_path))
    assert page._read_state == 'missing'
    path = write(tmp_path, report())
    page._load_report(str(tmp_path))
    assert page._review_status == 'pass'
    path.write_text('{bad')
    page._load_report(str(tmp_path))
    assert page._read_state == 'invalid' and page._current_report == {}
    monkeypatch.setattr('builtins.open', Mock(side_effect=PermissionError()))
    page._load_report(str(tmp_path))
    assert page._read_state == 'denied' and page._current_report == {}


def test_stale_report_cannot_navigate(tmp_path, monkeypatch):
    value = report()
    value['summary'].update(segments_ok=0, segments_over_budget=1)
    value['per_segment'] = [dict(id=7, over_budget_chars=2)]
    path = write(tmp_path, value)
    page = QualityPage(Settings)
    page._load_report(str(tmp_path))
    monkeypatch.setattr(page, '_current_work_dir', lambda: str(tmp_path))
    opened = Mock()
    monkeypatch.setattr(page, '_open_in_editor', opened)
    monkeypatch.setattr('autodub_gui.pages.quality_page.TOASTS.warn', Mock())
    page.exception_table.selectRow(next(i for i,r in enumerate(page._exceptions) if r['segment_ids']))
    path.write_text('{}')
    page._open_exception()
    opened.assert_not_called()


def test_old_partial_keeps_observations_without_pass(tmp_path):
    value = dict(summary={'segments_total': 1}, per_segment=[dict(id=7, shift_s=.3)])
    write(tmp_path, value)
    page = QualityPage(Settings)
    page._load_report(str(tmp_path))
    assert page._review_status == 'not_evaluated'
    assert page._current_report['per_segment'] == value['per_segment']
    assert COPY['partial'] in page.review_state.text()


def test_editor_review_button_uses_bounded_api_and_invalidation():
    from types import SimpleNamespace as NS
    from autodub_gui.pages.editor_page import EditorPage
    button = Mock()
    h = NS(_review_segment_id=7, _selection_end=3, review_replay=button,
           replay_segment=Mock(return_value=True))
    EditorPage._replay_review_selection(h)
    h.replay_segment.assert_called_once_with(7)
    EditorPage._invalidate_review_replay(h)
    assert h._selection_end is None and h._review_segment_id is None
    button.setEnabled.assert_called_with(False)
    h.replay_segment.reset_mock()
    EditorPage._replay_review_selection(h)
    h.replay_segment.assert_not_called()


def test_readiness_check_never_plays():
    from PySide6.QtMultimedia import QMediaPlayer
    from autodub_gui.pages.editor_page import EditorPage
    h = NS(_segments=[dict(id=1, start=.25, end=.75)], _play_selection=Mock(),
           player=NS(source_path=lambda: 'existing.mp4', duration=lambda: 10.,
                     play=Mock(), seek=Mock(), player=NS(
                     error=lambda: QMediaPlayer.Error.NoError,
                     mediaStatus=lambda: QMediaPlayer.MediaStatus.LoadedMedia)))
    h._navigation_segment = EditorPage._navigation_segment.__get__(h)
    h.replay_segment = EditorPage.replay_segment.__get__(h)
    assert h.replay_segment(1, play=False)
    h.player.play.assert_not_called()
    h.player.seek.assert_not_called()
    h._play_selection.assert_not_called()


def settle_visible_tree(app):
    """Run real event turns, including deferred widget destruction, bounded."""
    from PySide6.QtCore import QTimer
    QTimer.singleShot(30, lambda: app.exit(0))
    app.exec()


def assert_body_state(page, state):
    from PySide6.QtWidgets import QLabel, QWidget
    from autodub_gui.ui.empty import EmptyState
    from shiboken6 import isValid

    assert isValid(page._loading)
    assert page._loading.parent() is page._body
    assert not page._loading.isVisible()
    visible = [w for w in page._body.findChildren(QWidget,
        options=Qt.FindChildOption.FindDirectChildrenOnly)
        if w.isVisible()]
    active = [page._body_layout.itemAt(i).widget()
              for i in range(page._body_layout.count())
              if page._body_layout.itemAt(i).widget() is not None]
    assert visible == active  # no visible widgets orphaned outside the layout
    labels = [w.text() for w in page._body.findChildren(QLabel) if w.isVisible()]
    if state:
        assert len(visible) == 1 and isinstance(visible[0], EmptyState)
        assert COPY[state] in labels
        assert COPY['scope'] not in labels
        for other in ('loading', 'missing', 'invalid', 'denied'):
            if other != state:
                assert COPY[other] not in labels
    else:
        assert COPY['scope'] in labels
        assert not any(isinstance(w, EmptyState) for w in visible)
        assert COPY['loading'] not in labels


def test_visible_state_lifecycle_repeated_with_deferred_deletes(tmp_path, monkeypatch, qapp):
    page = QualityPage(Settings)
    page.resize(1100, 850)
    page.show()
    settle_visible_tree(qapp)
    assert page._loading.isVisible()
    render = page._render_report
    transitions = []

    def checked_render():
        old = [page._body_layout.itemAt(i).widget()
               for i in range(page._body_layout.count())
               if page._body_layout.itemAt(i).widget() is not None]
        render()
        # Even before deferred deletes, removed content must be hidden.
        assert all(w.isHidden() for w in old)
        settle_visible_tree(qapp)
        assert_body_state(page, page._read_state)
        transitions.append(page._read_state)

    monkeypatch.setattr(page, '_render_report', checked_render)
    try:
        for _ in range(2):
            path = Path(data_path(str(tmp_path), 'quality_report.json'))
            path.unlink(missing_ok=True)
            page._load_report(str(tmp_path))
            path = write(tmp_path, report())
            path.write_text('{bad', encoding='utf8')
            page._load_report(str(tmp_path))
            write(tmp_path, report())
            page._load_report(str(tmp_path))
            assert page._review_status == 'pass'
            path.unlink()
            page._load_report(str(tmp_path))
        assert transitions == ['loading', 'missing', 'loading', 'invalid',
                               'loading', '', 'loading', 'missing'] * 2
    finally:
        page.close()
        page.deleteLater()
        settle_visible_tree(qapp)


def test_scan_failure_visible_error_then_empty_then_valid(tmp_path, monkeypatch, qapp):
    from autodub_gui import projects
    settings = Settings()
    settings.output_dir = str(tmp_path)
    page = QualityPage(lambda: settings)
    page.resize(1100, 850)
    page.show()
    try:
        write(tmp_path, report())
        page._load_report(str(tmp_path))
        settle_visible_tree(qapp)
        assert_body_state(page, '')
        monkeypatch.setattr(projects, 'scan', Mock(side_effect=PermissionError('scan denied')))
        page._scan_projects()
        settle_visible_tree(qapp)
        assert_body_state(page, 'denied')
        assert page._current_report == {} and page.project_combo.count() == 0
        monkeypatch.setattr(projects, 'scan', lambda *a, **kw: [])
        page._scan_projects()
        settle_visible_tree(qapp)
        assert_body_state(page, 'missing')
        monkeypatch.setattr(projects, 'scan', lambda *a, **kw: [
            NS(work_dir=str(tmp_path), title='Test', created_at=1)])
        page._scan_projects()
        settle_visible_tree(qapp)
        assert_body_state(page, '')
    finally:
        page.close()
        page.deleteLater()
        settle_visible_tree(qapp)
