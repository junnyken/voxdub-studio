import copy
import json
import os

import pytest
from PySide6.QtWidgets import QFileDialog
from autodub.cli import main
from autodub import guided_script_session as g
from autodub_gui.flow_preview_panel import FlowPreviewDialog
from autodub_gui.guided_script_wizard import GuidedScriptWizard
from tests.test_cli_script_flow_preview import caller
from tests.test_guided_script_flow import session, artifact
from tests.test_s3_script_generator import _brief


@pytest.fixture
def editor(qapp, caller):
    root, args = caller
    artifact_path = root / 'artifact.json'
    value = json.loads(artifact_path.read_text())
    value['beats'].append(dict(startS=3, endS=6, beatType='proof', evidenceStatus='unconfirmed'))
    artifact_path.write_text(json.dumps(value))
    assert main(args) == 0
    wizard = GuidedScriptWizard()
    wizard.session = g.load_session(root, 'session.json')
    wizard._read_brief = lambda: copy.deepcopy(_brief())
    d = FlowPreviewDialog(wizard)
    d.import_path(root / 'preview.json')
    yield d, root
    d.watch.stop()
    d.draft_text.setEnabled(False)
    d.close()
    wizard.close()
    qapp.processEvents()


def create(d):
    d.create_draft.click()
    assert d.draft is not None
    d.draft_table.setCurrentCell(0, 0)


def test_create_edit_missing_and_audit(editor, monkeypatch):
    d, root = editor
    parent = copy.deepcopy(d.envelope)
    create(d)
    assert d.draft['content_required']
    d.draft_text.setPlainText('guaranteed cure')
    d.apply_draft.click()
    assert len(d.draft['edits']) == 1
    assert d.draft['validation_errors']
    assert d.draft['lines'][0]['line_id'] == 'line-0000'
    assert d.envelope == parent and d.table.item(0, 4).text() == ''
    d.draft_text.setPlainText('')
    d.apply_draft.click()
    assert d.draft['content_required']
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(root / 'new.json'), ''))
    d.save_draft.click()
    saved = json.loads((root / 'new.json').read_text())
    assert saved == d.draft
    assert len(saved['edits']) == 2
    assert saved['proof_status'] == 'USER_DECLARED_NOT_VERIFIED'
    assert not any(saved[k] for k in ('verified', 'confirmed', 'active_approval', 'export_ready'))


@pytest.mark.parametrize('kind', ['brief', 'session', 'attachment', 'envelope', 'mode', 'tamper'])
def test_stale_and_tamper_no_snapshot_save(editor, monkeypatch, kind):
    d, root = editor
    create(d)
    if kind == 'brief': d.owner._read_brief = lambda: dict(_brief(), cta='changed')
    if kind == 'session': d.owner.session = None
    if kind == 'attachment': d.attachment = None
    if kind == 'envelope': d.envelope['preview']['slots'][0]['text'] = 'forged'
    if kind == 'mode': d.mode.setCurrentIndex(1)
    if kind == 'tamper': d.draft['lines'][0]['text'] = 'forged'
    d._watch()
    d.validate_working()
    assert d.draft_table.rowCount() == 0
    assert not d.save_draft.isEnabled() and not d.draft_text.isEnabled()
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(root / 'bad.json'), ''))
    d.save_working()
    assert not (root / 'bad.json').exists()


def test_dirty_cancel_switch_and_close(editor, monkeypatch):
    d, root = editor
    create(d)
    d.draft_text.setPlainText('applied')
    d.apply_draft.click()
    audit = copy.deepcopy(d.draft['edits'])
    d.draft_text.setPlainText('pending')
    monkeypatch.setattr(d, 'discard_question', lambda: False)
    assert not d.cancel_working()
    d.reject()
    assert d.draft_text.toPlainText() == 'pending'
    d.draft_table.setCurrentCell(1, 0)
    assert d.draft_table.currentRow() == 0
    assert d._selected_id == "line-0000"
    assert d.draft_text.toPlainText() == 'pending'
    monkeypatch.setattr(d, 'discard_question', lambda: True)
    d.cancel_draft.click()
    assert d.draft_text.toPlainText() == 'applied'
    assert d.draft['edits'] == audit
    d.draft_table.setCurrentCell(1, 0)
    assert d._selected_id == 'line-0001'
    d.draft_text.setPlainText('proof do người dùng khai')
    d.apply_draft.click()
    assert d.draft['lines'][0]['text'] == 'applied'
    assert d.draft['lines'][1]['text'] == 'proof do người dùng khai'


@pytest.mark.parametrize('kind', ['existing', 'source', 'hardlink', 'symlink', 'directory', 'io', 'readback', 'published_readback', 'race'])
def test_save_failure_and_retry(editor, monkeypatch, kind):
    from autodub_gui import flow_draft_file as f
    d, root = editor
    create(d)
    destination = root / 'new.json'
    original = (root / 'source.mp4').read_bytes()
    if kind == 'existing': destination.write_text('keep')
    if kind == 'source': destination = root / 'source.mp4'
    if kind == 'hardlink': os.link(root / 'source.mp4', destination)
    if kind == 'symlink': destination.symlink_to(root / 'source.mp4')
    if kind == 'directory': destination.mkdir()
    before = copy.deepcopy(d.draft)
    with monkeypatch.context() as m:
        m.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(destination), ''))
        if kind == 'io': m.setattr(f, 'save_json_atomic', lambda *a: (_ for _ in ()).throw(PermissionError()))
        if kind == 'readback': m.setattr(f, '_object', lambda *a: {})
        if kind == 'published_readback':
            read = f._object
            m.setattr(f, '_object', lambda path: {} if path == destination else read(path))
        if kind == 'race':
            link = f.os.link
            def collision(src, dst):
                dst.write_text('concurrent')
                link(src, dst)
            m.setattr(f.os, 'link', collision)
        d.save_working()
    assert d.draft == before
    assert d.save_draft.isEnabled()
    assert (root / 'source.mp4').read_bytes() == original
    if kind in ('io', 'readback', 'published_readback'): assert not destination.exists()
    if kind == 'existing': assert destination.read_text() == 'keep'
    if kind == 'race': assert destination.read_text() == 'concurrent'
    assert not list(root.glob('.vg7-*'))
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(root / 'retry.json'), ''))
    d.save_working()
    assert json.loads((root / 'retry.json').read_text()) == before


def test_picker_cancel_revalidation_and_double_click(editor, monkeypatch):
    d, root = editor
    create(d)
    def picker(*a, **kw):
        d.save_working()  # Reentrant click is locked while the native dialog runs.
        d.owner._read_brief = lambda: dict(_brief(), cta='changed')
        return str(root / 'bad.json'), ''
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', picker)
    d.save_working()
    assert not (root / 'bad.json').exists()
    assert not d.save_draft.isEnabled()


def test_actual_themed_capture(editor, qapp):
    from autodub_gui import theme, tokens
    from PySide6.QtGui import QImage, QPainter, QColor
    d, root = editor
    qapp.setStyleSheet(theme.STYLESHEET)
    d.resize(1280, 1000)
    create(d)
    d.draft_text.setPlainText('Nội dung minh họa do người dùng sửa; proof chưa xác minh.')
    d.apply_draft.click()
    d.show()
    qapp.processEvents()
    qapp.processEvents()
    shot = d.grab()
    image = QImage(shot.width(), shot.height() + 48, QImage.Format_ARGB32)
    image.fill(QColor(tokens.BG_APP))
    painter = QPainter(image)
    painter.setPen(QColor(tokens.WARNING))
    painter.drawText(16, 30, 'SYNTHETIC FIXTURE · Dữ liệu tổng hợp, không phải kết quả phân tích video')
    painter.drawPixmap(0, 48, shot)
    painter.end()
    assert image.save(str(root / 'vg7-working-draft-qt.png'))


def test_dirty_save_and_picker_cancel_keep_draft(editor, monkeypatch):
    d, root = editor
    create(d)
    before = copy.deepcopy(d.draft)
    d.draft_text.setPlainText('chưa áp dụng')
    def forbidden(*a, **kw):
        pytest.fail('dirty save must not open picker')
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', forbidden)
    d.save_working()
    assert d.draft == before and d.is_dirty()
    monkeypatch.setattr(d, 'discard_question', lambda: True)
    d.cancel_working()
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: ('', ''))
    d.save_working()
    assert d.draft == before and d.save_draft.isEnabled()


def test_bounded_save_retains_draft(editor, monkeypatch):
    from autodub_gui import flow_draft_file as f
    d, root = editor
    create(d)
    before = copy.deepcopy(d.draft)
    monkeypatch.setattr(QFileDialog, 'getSaveFileName', lambda *a, **kw: (str(root / 'large.json'), ''))
    # Exercise persistence cap without constructing unbounded input or changing validator limits.
    class Bounds:
        MAX_BYTES = 1
        _tree = staticmethod(g._tree)
    monkeypatch.setattr(f, 'S', Bounds)
    d.save_working()
    assert not (root / 'large.json').exists()
    assert d.draft == before and d.save_draft.isEnabled()
