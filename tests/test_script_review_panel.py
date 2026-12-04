"""Offscreen native contract tests; T1 bytes are not media/render/UAT proof."""
import copy
import json
import time

import pytest
from PySide6.QtWidgets import QApplication

from autodub_gui.script_review_panel import ScriptReviewPanel, MAX_JSON_BYTES
from autodub_gui import script_review_copy as C
from tests.test_script_review import inputs
from tests.test_script_template_adapter import base


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def wait(app, panel):
    end = time.monotonic() + 10
    while panel.is_running() and time.monotonic() < end:
        app.processEvents()
        time.sleep(.001)
    app.processEvents()
    assert not panel.is_running()


@pytest.fixture
def panel(app):
    widget = ScriptReviewPanel(reviewer='explicit-caller')
    widget.set_inputs(*inputs())
    widget.note.setText('Read exact lines and declared claims')
    widget.mapping.setPlainText('{"title":[0],"cta":[1]}')
    yield widget
    widget.shutdown()
    app.processEvents()
    widget.close()


def review(app, panel):
    panel.review()
    wait(app, panel)
    return panel.report


def approve(app, panel):
    assert review(app, panel)['status'] == 'ready_for_user_review'
    panel.approve()
    wait(app, panel)
    assert panel.approval['reviewer'] == 'explicit-caller'


def test_empty_missing_and_invalid(app):
    p = ScriptReviewPanel()
    p.review()
    assert p.report is None and C.ERROR in p.status.text()
    p.approve()
    assert p.status.text() == C.NEED_REVIEW
    assert not p.approve_button.isEnabled()
    p.shutdown()


@pytest.mark.parametrize('kind', ['missing', 'noisy', 'ref', 'copy'])
def test_blocked(app, panel, kind):
    s, b, e, g = inputs()
    if kind == 'missing':
        e['records'] = []
    elif kind == 'noisy':
        e['records'][0]['quality'] = 'noisy'
    elif kind == 'ref':
        g[0]['refs'] = ['evidence:absent']
    else:
        text = 'one two three four five six seven eight'
        s['lines'][0]['text'] = text
        e['records'][0]['text'] = text
        g[0]['claims'] = []
    panel.set_inputs(s, b, e, g)
    report = review(app, panel)
    assert report['status'] == 'blocked'
    assert report['errors']
    if kind == 'copy':
        assert report['copy_segments']
    panel.approve()
    assert panel.approval is None
    assert panel.status.text() == C.NEED_REVIEW


def test_exact_handoff_and_detached_inputs(app, panel, tmp_path):
    s, b, e, g = inputs()
    panel.set_inputs(s, b, e, g)
    s['lines'][0]['text'] = 'mutated caller'
    project = base(tmp_path)
    original = copy.deepcopy(project)
    panel.base_project_provider = lambda: (project, tmp_path)
    emitted = []
    panel.handoff_ready.connect(emitted.append)
    approve(app, panel)
    panel.handoff()
    wait(app, panel)
    assert len(emitted) == 1
    result = emitted[0]
    assert result['project']['bindings']['title'] == 'Meet Acme'
    assert result['project']['bindings']['cta'] == 'Learn more'
    assert result['project']['assets'] == project['assets']
    assert project == original
    assert result['mapping_manifest']['mapping'] == {'title': [0], 'cta': [1]}
    assert result['mapping_manifest']['review_hash'] == panel.approval['review_hash']
    assert result['requires_human_review']


@pytest.mark.parametrize('field', ['script', 'brief', 'evidence', 'grounding', 'mapping', 'note', 'reviewer'])
def test_any_change_invalidates(app, panel, field):
    approve(app, panel)
    if field in panel.editors:
        panel.editors[field].insertPlainText(' ')
    elif field == 'mapping':
        panel.mapping.insertPlainText(' ')
    else:
        getattr(panel, field).setText('changed')
    assert panel.report is panel.approval is panel.adapted is None
    panel.handoff()
    assert panel.status.text() == C.NEED_APPROVAL


def test_line_edit_preserves_roles_duration_and_whitespace(app, panel):
    before = inputs()[0]
    panel.lines.item(0, 3).setText('  New exact line\n')
    after = json.loads(panel.editors['script'].toPlainText())
    assert after['lines'][0] == {**before['lines'][0], 'text': '  New exact line\n'}
    assert after['lines'][1] == before['lines'][1]
    report = review(app, panel)
    assert report['status'] == 'blocked'  # old declared claim no longer bound


def test_reviewer_and_note_mandatory(app, panel):
    panel.note.clear()
    review(app, panel)
    panel.approve()
    assert panel.approval is None and panel.status.text() == C.IDENTITY
    panel.note.setText('reason')
    panel.reviewer.clear()
    review(app, panel)
    panel.approve()
    assert panel.approval is None and panel.status.text() == C.IDENTITY


@pytest.mark.parametrize('target', ['report', 'approval', 'asset'])
def test_tamper_blocks(app, panel, tmp_path, target):
    project = base(tmp_path)
    panel.base_project_provider = lambda: (project, tmp_path)
    got = []
    panel.handoff_ready.connect(got.append)
    if target == 'report':
        review(app, panel)
        panel.report['warnings'].append('tampered')
        panel.approve()
        wait(app, panel)
        assert panel.approval is None
    else:
        approve(app, panel)
        if target == 'approval':
            panel.approval['note'] += 'tampered'
        else:
            asset = next(iter(project['assets'].values()))
            (tmp_path / asset['path']).write_bytes(b'changed')
        panel.handoff()
        wait(app, panel)
    assert not got and panel.adapted is None
    assert C.ERROR in panel.status.text()


def test_overflow_and_missing_base(app, panel, tmp_path):
    approve(app, panel)
    panel.handoff()
    assert C.MISSING_BASE in panel.status.text()
    s, b, e, g = inputs()
    s['lines'][0]['text'] = 'x' * 81
    g[0]['claims'] = []
    panel.set_inputs(s, b, e, g)
    panel.base_project_provider = lambda: (base(tmp_path), tmp_path)
    approve(app, panel)
    got = []
    panel.handoff_ready.connect(got.append)
    panel.handoff()
    wait(app, panel)
    assert not got and panel.adapted is None
    assert 'TEXT_OVERFLOW' in panel.status.text()


def test_file_snapshot_limits_and_no_automatic_reread(app, panel, tmp_path):
    path = tmp_path / 'script.json'
    path.write_text(json.dumps(inputs()[0]), encoding='utf-8')
    panel.load_json('script', path)
    wait(app, panel)
    path.write_text('{}', encoding='utf-8')
    assert review(app, panel)['status'] == 'ready_for_user_review'
    assert json.loads(panel.editors['script'].toPlainText()) == inputs()[0]
    panel.load_json('script', path)
    wait(app, panel)
    assert panel.report is None
    assert review(app, panel) is None
    path.write_bytes(b' ' * (MAX_JSON_BYTES + 1))
    panel.load_json('script', path)
    wait(app, panel)
    assert C.TOO_LARGE in panel.status.text()


def test_pending_result_stale_and_close_lifecycle(app, panel, monkeypatch):
    import threading
    import autodub_gui.script_review_panel as module
    entered, release = threading.Event(), threading.Event()
    original = module.build_review
    def slow(*args):
        entered.set()
        assert release.wait(3)
        return original(*args)
    monkeypatch.setattr(module, 'build_review', slow)
    panel.review()
    assert entered.wait(3)
    assert panel.defer_close()
    panel.note.setText('changed while checking')
    release.set()
    wait(app, panel)
    assert panel.report is None
    assert not panel.defer_close()


def test_duplicate_and_nonfinite_json_rejected(app, panel):
    for text in ('{"x":1,"x":2}', '{"x":NaN}'):
        panel.editors['brief'].setPlainText(text)
        assert review(app, panel) is None
        assert C.ERROR in panel.status.text()


def test_warning_visible_and_adapter_runs_off_ui_thread(app, panel, tmp_path, monkeypatch):
    import threading
    import autodub_gui.script_review_panel as module
    s, b, e, g = inputs()
    s['lines'][0]['text'] = 'A reference about'
    g[0]['claims'] = []
    panel.set_inputs(s, b, e, g)
    panel.base_project_provider = lambda: (base(tmp_path), tmp_path)
    approve(app, panel)
    assert panel.report['warnings']
    assert 'three-word' in panel.output.toPlainText()
    ui_thread = threading.get_ident()
    called = []
    original = module.adapt_reviewed_script
    def wrapped(*args, **kwargs):
        called.append(threading.get_ident())
        return original(*args, **kwargs)
    monkeypatch.setattr(module, 'adapt_reviewed_script', wrapped)
    panel.handoff()
    wait(app, panel)
    assert panel.adapted is not None
    assert called and called[0] != ui_thread


def test_incomplete_mapping_rejects_without_signal(app, panel, tmp_path):
    panel.mapping.setPlainText('{"title":[0],"cta":[0]}')
    panel.base_project_provider = lambda: (base(tmp_path), tmp_path)
    got = []
    panel.handoff_ready.connect(got.append)
    approve(app, panel)
    panel.handoff()
    wait(app, panel)
    assert not got and panel.adapted is None
    assert C.ERROR in panel.status.text()
