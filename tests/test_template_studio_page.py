"""T3 native UI: run offscreen AFTER the main T2 regression has finished.

QT_QPA_PLATFORM=offscreen pytest -q tests/test_template_studio_page.py
No network, paid/model/provider calls. Real flows live in test_template_studio_integration.py.
"""
import copy
import hashlib
import os
from pathlib import Path
import threading
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QMessageBox
from PIL import Image

from autodub import template_studio as ts
from autodub_gui import template_studio_page as ui


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def drain(app, predicate, timeout=20):
    deadline = time.monotonic() + timeout
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.005)
    assert predicate(), 'worker did not finish'


@pytest.fixture
def page(app, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.Yes)
    root = tmp_path / 'project'
    root.mkdir()
    (root / 'assets').mkdir()
    (root / 'renders').mkdir()
    p = ui.TemplateStudioPage()
    p._new_ready(root)
    p.select_template('announcement')
    p.source.setText('Ảnh tự tạo trong bộ kiểm thử')
    p.owner.setText('Tác giả fixture kiểm thử')
    p.license.setText('Cho phép sử dụng cho kiểm thử local')
    p.rights.setChecked(True)
    p.non_ai.setChecked(True)
    p._texts['title'].setPlainText('Thông báo')
    p._texts['cta'].setPlainText('Xem chi tiết')
    p.duration.setValue(1)
    source = tmp_path / 'source.png'
    Image.new('RGB', (64, 64), 'blue').save(source)
    p._assets['media1'] = ui.import_asset(source, root / 'assets', 'image', p._declaration())
    p._sources.add(str(source))
    yield p
    p.shutdown()
    app.processEvents()
    p.deleteLater()


def test_strict_contract_save_and_reopen(page, app, monkeypatch):
    original = page._project()
    ts.validate_project(original, page._root / 'assets')
    page.save_project()
    drain(app, lambda: not page.is_running())
    path = page._root / 'project.json'
    assert path.is_file() and not page._dirty
    page._texts['title'].setPlainText('Đã sửa')
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: (str(path), ''))
    page.open_project()
    drain(app, lambda: not page.is_running())
    assert page._project() == original
    assert page._preview is None
    assert not page.review.isEnabled()
    assert not page.export_button.isEnabled()


def test_navigation_drafts_brand_and_warning(page, monkeypatch):
    page.back()
    page.next()
    assert page._texts['title'].toPlainText() == 'Thông báo'
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.No)
    page.select_template('service-steps')
    assert page._template == 'announcement'
    monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.Yes)
    page.color.setCurrentIndex(1)
    page.select_template('service-steps')
    page._texts['step1'].setPlainText('Một')
    page.select_template('announcement')
    assert page._texts['title'].toPlainText() == 'Thông báo'
    assert 'media1' in page._assets
    assert page.color.currentIndex() == 1
    page.select_template('service-steps')
    assert page._texts['step1'].toPlainText() == 'Một'


def test_reviewed_script_handoff_updates_slots_and_invalidates_preview(page, app):
    from autodub.script_template_adapter import adapt_reviewed_script
    from tests.test_script_review import approved
    script, brief, evidence, approval = approved()
    page.duration.setValue(4)
    base, root = page._script_review_base()
    result = adapt_reviewed_script(script, brief, evidence, approval, base,
                                    {'title': [0], 'cta': [1]}, asset_root=root)
    page._preview = {'old': True}
    page._apply_script_handoff(result)
    assert page._texts['title'].toPlainText() == script['lines'][0]['text']
    assert page._texts['cta'].toPlainText() == script['lines'][1]['text']
    assert page._preview is None and not page.export_button.isEnabled()
    assert page._script_mapping_manifest == result['mapping_manifest']


def test_reviewed_script_handoff_rejects_changed_parent(page):
    from autodub.script_template_adapter import adapt_reviewed_script
    from tests.test_script_review import approved
    script, brief, evidence, approval = approved()
    page.duration.setValue(4)
    base, root = page._script_review_base()
    result = adapt_reviewed_script(script, brief, evidence, approval, base,
                                    {'title': [0], 'cta': [1]}, asset_root=root)
    page._texts['title'].setPlainText('Parent changed')
    page._apply_script_handoff(result)
    assert page._texts['title'].toPlainText() == 'Parent changed'
    assert page.status.text() == ui.C.SCRIPT_BASE_CHANGED


def test_rights_missing_and_overflow_fail_without_dispatch(page):
    page.rights.setChecked(False)
    page.render()
    assert page._worker is None
    page.rights.setChecked(True)
    page._texts['title'].setPlainText('a' * 81)
    page.render()
    assert page._worker is None
    assert '81/80' in page.slots_layout.labelForField(page._texts['title']).text()


def test_rejected_import_preserves_previous_source(page, app, tmp_path, monkeypatch):
    previous = copy.deepcopy(page._assets)
    source = tmp_path / 'bad.svg'
    source.write_text('<svg/>')
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: (str(source), ''))
    page.pick_asset('media1')
    drain(app, lambda: not page.is_running())
    assert page._assets == previous
    assert source.read_text() == '<svg/>'
    assert ui.C.UNSUPPORTED in page.status.text()


def test_import_bounded_private_copy(tmp_path, monkeypatch):
    root = tmp_path / 'assets'
    root.mkdir()
    source = tmp_path / 'own.png'
    source.write_bytes(b'12345')
    declaration = dict(source='Fixture', owner='Fixture author', license='Test only', consent=True, ai_origin=False)
    monkeypatch.setattr(ui, 'MAX_ASSET_BYTES', 4)
    with pytest.raises(ValueError, match='256'):
        ui.import_asset(source, root, 'image', declaration)
    assert not list(root.iterdir())
    monkeypatch.setattr(ui, 'MAX_ASSET_BYTES', 8)
    asset = ui.import_asset(source, root, 'image', declaration)
    assert (root / asset['path']).read_bytes() == source.read_bytes()
    assert asset['sha256'] == hashlib.sha256(b'12345').hexdigest()
    assert 'declared_metadata' not in asset  # no fabricated codec/probe evidence


def fake_result(project, output, **kwargs):
    Path(output).write_bytes(b'proven-preview')
    plan = ts.compile_project(project, kwargs['asset_root'])
    return dict(status='ready_for_review', output=str(output), plan_sha256=ts._hash(plan))


@pytest.mark.parametrize('failure', [False, True])
def test_render_freeze_thread_close_lifecycle(page, app, monkeypatch, failure):
    entered, release = threading.Event(), threading.Event()
    observed = []
    main_thread = threading.get_ident()
    def renderer(project, output, **kwargs):
        assert threading.get_ident() != main_thread
        observed.append(copy.deepcopy(project))
        entered.set()
        assert release.wait(10)
        if failure:
            raise RuntimeError('TIMING resource preflight failed')
        return fake_result(project, output, **kwargs)
    monkeypatch.setattr(ts, 'render_project', renderer)
    calls = []
    original = page._rendered
    def done(result):
        calls.append(threading.get_ident())
        original(result)
    monkeypatch.setattr(page, '_rendered', done)
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start(1)
    page.render()
    worker = page._worker
    try:
        drain(app, entered.is_set)
        assert not page.controls.isEnabled()
        assert page.progress.maximum() == 0
        assert page.defer_close()
        page.close()
        page.render()
        assert page._worker is worker
        drain(app, lambda: bool(ticks))
    finally:
        release.set()
        drain(app, lambda: not page.is_running())
        timer.stop()
    assert page.controls.isEnabled()
    assert observed[0]['bindings']['title'] == 'Thông báo'
    if failure:
        assert 'TIMING' in page.status.text()
        assert page._preview is None
    else:
        assert calls == [main_thread]
        assert page._preview['plan_sha256']
        page._texts['title'].setPlainText('Đổi nội dung')
        assert page._preview is None
        assert not page.review.isChecked()
        assert not page.export_button.isEnabled()


def test_export_exact_bytes_hash_atomic_and_sources(page, tmp_path, monkeypatch):
    project = page._project()
    output = page._root / 'renders' / 'preview.mp4'
    result = fake_result(project, output, asset_root=page._root / 'assets')
    result['output_sha256'] = ui._digest(output)
    destination = tmp_path / 'export.mp4'
    ui.export_preview(project, page._root, result, destination, page._sources)
    assert destination.read_bytes() == output.read_bytes()
    with pytest.raises(ValueError):
        ui.export_preview(project, page._root, result, destination)
    source = tmp_path / 'source.png'
    before = source.read_bytes()
    with pytest.raises(ValueError):
        ui.export_preview(project, page._root, result, source, page._sources)
    assert source.read_bytes() == before
    output.write_bytes(b'tampered')
    other = tmp_path / 'other.mp4'
    with pytest.raises(ValueError):
        ui.export_preview(project, page._root, result, other)
    assert not other.exists()
    assert not list(tmp_path.glob('.voxdub-export-*'))


def test_export_rejects_changed_plan(page, tmp_path):
    project = page._project()
    output = page._root / 'renders' / 'preview.mp4'
    result = fake_result(project, output, asset_root=page._root / 'assets')
    result['output_sha256'] = ui._digest(output)
    project['bindings']['title'] = 'Changed'
    with pytest.raises(ValueError):
        ui.export_preview(project, page._root, result, tmp_path / 'new.mp4')


def test_shutdown_joins_owned_worker(page):
    calls = []
    class Worker:
        def wait(self):
            calls.append('wait')
    page._worker = Worker()
    page.shutdown()
    assert calls == ['wait'] and page._closing
    page._worker = None


def test_ui_unreviewed_export_is_blocked(page, app, monkeypatch):
    calls = []
    def renderer(*args, **kwargs):
        calls.append(1)
        return fake_result(*args, **kwargs)
    monkeypatch.setattr(ts, 'render_project', renderer)
    page.render()
    drain(app, lambda: not page.is_running())
    assert not page.review.isChecked()
    assert not page.export_button.isEnabled()
    def unexpected_dialog(*args):
        pytest.fail('Unreviewed export must not ask for a destination')
    monkeypatch.setattr(ui.QFileDialog, 'getSaveFileName', unexpected_dialog)
    page.export_file()
    assert not page.is_running()
    assert calls == [1]
    page.duration.setValue(2)
    assert page._preview is None
    assert not page.review.isEnabled()
    page.export_file()
    assert not page.is_running()
    assert calls == [1]


def test_invalid_renderer_evidence_cannot_be_reviewed(page, app, monkeypatch):
    def renderer(*args, **kwargs):
        result = fake_result(*args, **kwargs)
        result['plan_sha256'] = '0' * 64
        return result
    monkeypatch.setattr(ts, 'render_project', renderer)
    page.render()
    drain(app, lambda: not page.is_running())
    assert page._preview is None
    assert not page.review.isEnabled()
    assert not page.export_button.isEnabled()


def test_private_project_symlink_rejected(page, tmp_path):
    target = tmp_path / 'outside'
    target.mkdir()
    (page._root / 'renders').rmdir()
    try:
        (page._root / 'renders').symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip('OS does not permit test symlinks')
    with pytest.raises(ValueError):
        ui._project_root(page._root)
