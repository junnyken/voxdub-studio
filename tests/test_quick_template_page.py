"""Native QT3 boundary tests. Offscreen playback is not human visual UAT."""
import copy
import os
from pathlib import Path, PureWindowsPath
import threading
import time

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
from PySide6.QtCore import Qt, QMimeData, QUrl, qVersion
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from autodub_gui import quick_template_panel as ui

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


def drain(app, page, timeout=25):
    deadline = time.monotonic() + timeout
    while page.is_running() and time.monotonic() < deadline:
        app.processEvents(); time.sleep(.01)
    app.processEvents()
    assert not page.is_running(), 'worker timeout'


@pytest.fixture
def panel(app):
    p = ui.QuickTemplatePanel()
    drain(app, p)
    yield p
    p.shutdown(); app.processEvents(); p.deleteLater()


def test_actual_catalog_and_tamper(tmp_path):
    entries = ui.read_catalog(ROOT / 'templates/quick/demos/candidates')
    assert len(entries) == 3 and all(m and not e for _, _, m, e in entries)
    import shutil
    shutil.copytree(ROOT / 'templates/quick/demos/candidates/product-clean', tmp_path / 'product-clean')
    (tmp_path / 'product-clean/thumbnail.png').write_bytes(b'tampered')
    assert ui.read_catalog(tmp_path)[0][2] is None


def test_empty_consent_rights_and_keyboard(panel, app, tmp_path):
    panel.render_preview()
    assert panel._session is None and not panel.is_running()
    panel.select_profile('product-clean')
    panel.add_paths(['a.png', 'b.mp4'])
    assert len(panel.items) == 2
    assert panel.items[0]['declaration']['owner'] == ''
    panel.show(); app.processEvents()
    panel.files.setCurrentRow(1); panel.files.setFocus(); app.processEvents()
    QTest.keyClick(panel.files, Qt.Key_Up, Qt.AltModifier)
    assert panel.items[0]['path'] == 'b.mp4'
    QTest.keyClick(panel.files, Qt.Key_Delete)
    assert len(panel.items) == 1
    panel.add_paths(['c.png'] * 8)
    assert len(panel.items) == 1
    panel.copy_consent.setChecked(True)
    from PIL import Image
    path = tmp_path / 'real.png'; Image.new('RGB', (64, 64)).save(path)
    panel.items[0]['path'] = str(path)
    panel.render_preview(); drain(app, panel)
    assert panel._receipt is None and ui.C.DECLARATION in panel.status.text()


def test_per_file_explicit_declarations(panel):
    panel.source.setText('Tự chụp'); panel.owner.setText('Người dùng khai báo'); panel.license.setText('Cho phép dùng')
    panel.consent.setChecked(True)
    panel.add_paths(['a.png', 'b.png'])
    panel.files.setCurrentRow(1); panel.owner.setText('Chủ thứ hai')
    assert panel.items[0]['declaration']['owner'] == 'Người dùng khai báo'
    assert panel.items[1]['declaration']['owner'] == 'Chủ thứ hai'
    panel.headline.setText('Sửa')
    assert panel._receipt is None and not panel.export_button.isEnabled()


def test_worker_off_main_stale_and_shutdown(panel, app):
    main = threading.get_ident(); ids = []; callbacks = []
    assert panel._run(lambda: (time.sleep(.05), ids.append(threading.get_ident())), callbacks.append)
    panel.invalidate()
    drain(app, panel)
    assert ids[0] != main and callbacks == []
    assert panel._run(lambda: time.sleep(.1), callbacks.append)
    assert panel.defer_close()
    start = time.monotonic(); panel.shutdown()
    assert time.monotonic() - start >= .07
    app.processEvents()
    assert not callbacks


def test_errors_never_unlock_review(panel):
    panel._media_status(panel.player.MediaStatus.EndOfMedia)
    assert not panel.review_button.isEnabled()
    panel._playback_error()
    panel._media_status(panel.player.MediaStatus.EndOfMedia)
    assert not panel.review_button.isEnabled() and not panel.export_button.isEnabled()


def test_windows_local_url_lexical_identity():
    # Portable Qt URL check; actual Windows Path normalization is checked below.
    binding = PureWindowsPath(r'C:\Users\runner\draft space#1\render.mp4')
    source = QUrl('file:///C:/Users/runner/draft%20space%231/render.mp4')
    assert source.toLocalFile() != str(binding)
    assert source == QUrl.fromLocalFile(binding.as_posix())
    assert source != QUrl.fromLocalFile('C:/Users/other/draft space#1/render.mp4')


def test_playback_binding_requires_exact_local_url(panel, tmp_path):
    binding = tmp_path / 'draft space#1' / 'render.mp4'
    binding.parent.mkdir()
    binding.write_bytes(b'fixture')
    other = tmp_path / 'other' / binding.name
    other.parent.mkdir()
    other.write_bytes(binding.read_bytes())  # Same basename and bytes are insufficient.
    panel._binding = str(binding)
    panel._receipt = {'fixture': True}
    panel.player.setSource(QUrl.fromLocalFile(binding.as_posix()))
    assert panel._source_matches_binding() and panel._exact_playback()
    panel._receipt = None
    assert not panel._exact_playback()
    panel._receipt = {'fixture': True}
    panel._play_error = True
    assert not panel._exact_playback()
    panel._play_error = False
    for source in (QUrl.fromLocalFile(other.as_posix()),
                   QUrl.fromLocalFile(str(binding.with_name('wrong.mp4'))),
                   QUrl('https://example.invalid/render.mp4'), QUrl(),
                   QUrl.fromLocalFile(binding.as_posix() + '.extra')):
        panel.player.setSource(source)
        assert not panel._source_matches_binding()
        assert not panel._exact_playback()
    panel.invalidate()
    assert not panel._exact_playback()


@pytest.mark.skipif(os.name != 'nt', reason='Actual Windows Path normalization')
def test_windows_playback_binding_slash_spellings(panel, tmp_path):
    binding = tmp_path / 'draft space#1' / 'render.mp4'
    panel._binding = str(binding)
    panel._receipt = {'fixture': True}
    assert '\\' in panel._binding
    panel.player.setSource(QUrl.fromLocalFile(binding.as_posix()))
    assert panel._source_matches_binding() and panel._exact_playback()
    panel._binding = binding.as_posix()
    assert panel._source_matches_binding() and panel._exact_playback()


def test_real_render_play_review_export(panel, app, tmp_path, monkeypatch):
    from PIL import Image
    path = tmp_path / 'source.png'
    Image.new('RGB', (360, 640), 'navy').save(path)
    original = path.read_bytes()
    panel.source.setText('Test image created locally'); panel.owner.setText('Test author')
    panel.license.setText('Test use permitted'); panel.consent.setChecked(True)
    panel.copy_consent.setChecked(True)
    panel.add_paths([str(path)])
    panel.duration.setValue(30)
    panel.render_preview(); drain(app, panel, 90)
    assert panel._receipt, panel.status.text()
    assert not panel.review_button.isEnabled()
    panel.show(); panel.play()
    deadline = time.monotonic() + 12
    while not panel.review_button.isEnabled() and time.monotonic() < deadline and not panel._play_error:
        app.processEvents(); time.sleep(.01)
    if not panel.review_button.isEnabled():
        import PySide6
        player = panel.player
        # Report only the local test fixture source, never an environment dump.
        diagnostics = dict(
            qt_version=qVersion(), pyside_version=PySide6.__version__,
            platform=app.platformName(), media_status=str(player.mediaStatus()),
            playback_state=str(player.playbackState()),
            source=player.source().toLocalFile(),
            binding=panel._binding,
            source_matches_binding=panel._source_matches_binding(),
            position=player.position(), duration=player.duration(),
            player_error=str(player.error()), error_string=player.errorString(),
            video_output_attached=player.videoOutput() == panel.video,
            video_frame_valid=panel.video.videoSink().videoFrame().isValid(),
            panel_visible=panel.isVisible(), video_visible=panel.video.isVisible(),
        )
        pytest.fail(f'Actual Qt playback did not unlock: frames={panel._frames}, observed={panel._observed}, error={panel._play_error}, status={panel.status.text()}, diagnostics={diagnostics!r}')
    panel.review(); drain(app, panel)
    assert panel.export_button.isEnabled()
    output = tmp_path / 'export.mp4'
    monkeypatch.setattr(ui.QFileDialog, 'getSaveFileName', lambda *a: (str(output), ''))
    panel.export_video(); drain(app, panel)
    assert output.read_bytes() == Path(panel._binding).read_bytes()
    assert path.read_bytes() == original
    # Save/reopen resets playback and review; re-render from private loaded copies.
    snapshot = tmp_path / 'saved'
    monkeypatch.setattr(ui.QFileDialog, 'getSaveFileName', lambda *a: (str(snapshot), ''))
    panel.save_as(); drain(app, panel)
    assert (snapshot / 'manifest.json').exists(), panel.status.text()
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: (str(snapshot / 'manifest.json'), ''))
    panel.load(); drain(app, panel)
    assert not panel._receipt and not panel.export_button.isEnabled()
    panel.headline.setText('')
    panel.render_preview(); drain(app, panel, 90)
    assert panel._receipt, panel.status.text()
    panel.duration.setValue(31)
    assert not panel._receipt and not panel.export_button.isEnabled()
    assert path.read_bytes() == original


def test_unavailable_player_honest_and_drop(app, monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, 'PySide6.QtMultimedia', None)
    p = ui.QuickTemplatePanel()
    try:
        drain(app, p)
        assert p.player is None and not p.play_button.isEnabled()
        mime = QMimeData(); mime.setUrls([QUrl.fromLocalFile('/tmp/local.png')])
        from PySide6.QtCore import QPointF
        event = QDropEvent(QPointF(5, 5), Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
        p.dropEvent(event)
        assert len(p.items) == 1
        assert not p.review_button.isEnabled()
    finally:
        p.shutdown()


def test_cleanup_waits_and_originals_survive(panel, app, tmp_path):
    from PIL import Image
    path = tmp_path / 'source.png'; Image.new('RGB', (64, 64)).save(path)
    panel.source.setText('Fixture'); panel.owner.setText('Fixture author')
    panel.license.setText('Test permission'); panel.consent.setChecked(True)
    panel.add_paths([str(path)]); panel.copy_consent.setChecked(True)
    # Save invokes actual hash/probe/copy/compile outside the UI thread.
    model = panel.model(); main = threading.get_ident(); ids = []
    def operation():
        ids.append(threading.get_ident())
        panel._prepare(model)
        return str(panel._session.asset_root)
    roots = []; panel._run(operation, roots.append); drain(app, panel)
    assert ids[0] != main and Path(roots[0]).is_dir()
    assert panel._run(lambda: time.sleep(.06), lambda value: None)
    panel.shutdown(); app.processEvents()
    assert path.exists() and not Path(roots[0]).exists()


def drain_images(app, panel, timeout=15):
    deadline = time.monotonic() + timeout
    while (panel._image_worker or panel._image_pending) and time.monotonic() < deadline:
        app.processEvents(); time.sleep(.01)
    app.processEvents()
    assert panel._image_worker is None and panel._image_pending is None


def test_seconds_display_retains_exact_frame_api(panel, app):
    panel.add_paths(['timing.mp4'])
    panel.duration.setValue(31)  # legacy API is still frames
    assert panel.duration.text() == '1.033333 giây'
    assert panel.items[0]['edit']['duration_frames'] == 31
    assert '31/30 giây = 31 khung' in panel.timing_label.text()
    panel.duration.lineEdit().setText('2,5 giây')
    panel.duration.interpretText()
    assert panel.duration.value() == 75
    panel.duration.stepUp()
    assert panel.duration.value() == 76
    assert panel.duration.valueFromText(panel.duration.text()) == 76
    panel.trim.lineEdit().setText('0.033333 giây')
    panel.trim.interpretText()
    assert panel.model()['items'][0]['edit']['trim_in_frames'] == 1
    panel.duration.setValue(0)
    assert 'duration_frames' not in panel.items[0]['edit']
    # All supported durations round-trip despite a repeating decimal display.
    for frames in range(1801):
        assert panel.duration.valueFromText(panel.duration.textFromValue(frames)) == frames
    assert panel.trim.valueFromText(panel.trim.textFromValue(100000000)) == 100000000


def test_edits_selection_back_and_replace_preserved(panel, monkeypatch):
    panel.add_paths(['a.mp4', 'b.mp4'])
    panel.files.setCurrentRow(1)
    panel.duration.setValue(47); panel.trim.setValue(3)
    panel.fit.setCurrentText('cover'); panel.fx.setValue(.8)
    panel.owner.setText('Chủ cảnh hai')
    expected = copy.deepcopy(panel.items[1])
    panel.stack.setCurrentIndex(0); panel.stack.setCurrentIndex(1)
    assert panel.files.currentRow() == 1
    panel.files.setCurrentRow(0); panel.files.setCurrentRow(1)
    assert panel.duration.value() == 47 and panel.fx.value() == .8
    panel.duration.lineEdit().setText('1.6 giây')
    panel.files.setCurrentRow(0)
    assert panel.items[1]['edit']['duration_frames'] == 48
    assert panel.items[0]['edit'] == {}
    panel.files.setCurrentRow(1)
    expected = copy.deepcopy(panel.items[1])
    panel.add_paths(['c.mp4'])
    assert panel.files.currentRow() == 1
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: ('replacement.mp4', ''))
    panel.replace_item()
    assert panel.items[1]['edit'] == expected['edit']
    assert panel.items[1]['declaration'] == expected['declaration']
    panel.move(-1)
    assert panel.files.currentRow() == 0 and panel.duration.value() == 48


def test_source_image_preview_thumbnails_and_video_truth(panel, app, tmp_path):
    from PIL import Image
    image = tmp_path / 'wide.png'; second = tmp_path / 'second.jpg'
    Image.new('RGB', (800, 400), 'navy').save(image)
    Image.new('RGB', (400, 800), 'orange').save(second)
    original = image.read_bytes()
    panel.add_paths([str(image), str(second), 'actual.mp4'])
    drain_images(app, panel)
    assert not panel.source_preview.image.isNull()
    assert all(not panel.files.item(row).icon().isNull() for row in (0, 1))
    panel.fit.setCurrentText('cover'); panel.fx.setValue(1)
    window = ui.crop_window(800, 400, 'cover', 1, .5)
    assert window.width() == 225 and window.x() == 575
    assert ui.crop_window(800, 400, 'contain').width() == 800
    assert panel.source_preview.fx == 1
    panel.files.setCurrentRow(2)
    assert panel.source_preview.image.isNull()
    assert panel.source_preview_note.text() == ui.C.VIDEO_PREVIEW
    assert panel.files.item(2).icon().isNull()
    assert image.read_bytes() == original


def test_source_preview_stale_completion_and_shutdown(panel, app, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    main = threading.get_ident(); ids = []
    def decode(path):
        ids.append(threading.get_ident()); entered.set(); release.wait(2)
        image = ui.QImage(20, 10, ui.QImage.Format_RGB32)
        image.fill(Qt.red)
        return image, 20, 10
    monkeypatch.setattr(ui, 'read_source_image', decode)
    panel.add_paths(['slow.png', 'actual.mp4'])
    assert entered.wait(2)
    panel.files.setCurrentRow(1)
    release.set(); drain_images(app, panel)
    assert ids[0] != main
    assert panel.source_preview.image.isNull()
    assert panel.source_preview_note.text() == ui.C.VIDEO_PREVIEW
    release.clear(); entered.clear()
    panel.files.setCurrentRow(0)
    assert entered.wait(2)
    release.set(); panel.shutdown(); app.processEvents()
    assert panel._closing and panel.source_preview.image.isNull()


def test_source_preview_rejects_huge_header_before_decode(tmp_path, monkeypatch):
    from PIL import Image
    path = tmp_path / 'huge.png'
    Image.new('1', (6000, 5000)).save(path)
    calls = []
    monkeypatch.setattr(ui.tm.Budget, 'run', lambda *a, **kw: calls.append(a))
    with pytest.raises(ValueError, match='24'):
        ui.read_source_image(path)
    assert calls == []


def test_catalog_preference_requires_complete_family(tmp_path, monkeypatch):
    monkeypatch.setattr(ui, 'bundled_file', lambda *parts: str(tmp_path.joinpath(*parts)))
    base = tmp_path / 'templates/quick/demos'
    for family in ('polished-v2', 'text-safe-v3', 'contrast-v4'):
        root = base / family; root.mkdir(parents=True)
        (root / 'catalog.json').write_text('{}')
        for profile in ui.qt.PROFILE_HASHES:
            folder = root / profile; folder.mkdir()
            for file in ('manifest.json', 'candidate.mp4', 'thumbnail.png'):
                (folder / file).write_bytes(b'placeholder')
    assert ui.preferred_catalog().name == 'contrast-v4'
    (base / 'contrast-v4/product-clean/thumbnail.png').unlink()
    assert ui.preferred_catalog().name == 'text-safe-v3'
    (base / 'text-safe-v3/product-clean/thumbnail.png').unlink()
    assert ui.preferred_catalog().name == 'polished-v2'
    (base / 'polished-v2/catalog.json').unlink()
    assert ui.preferred_catalog().name == 'candidates'
    # Catalog choice does not bypass read_catalog's real per-file hash checks.
    assert all(manifest is None for _, _, manifest, _ in ui.read_catalog(base / 'text-safe-v3'))


@pytest.mark.parametrize('width,height', [(514, 375), (685, 499)])
def test_responsive_controls_full_bounds_and_long_labels(panel, app, width, height):
    import importlib.util
    from PySide6.QtWidgets import QPushButton
    spec = importlib.util.spec_from_file_location('layout_acceptance', ROOT / 'scripts/verify_quick_native_acceptance.py')
    h = importlib.util.module_from_spec(spec); spec.loader.exec_module(h)
    panel.setFixedSize(width, height)
    panel.show(); panel.stack.setCurrentIndex(1)
    panel.advanced.setChecked(True)
    panel.scene_label.setText('Đang chỉnh cảnh · ' + 'Ảnh_nguồn_Unicode_' * 80)
    panel.wav_label.setText('Âm thanh · ' + 'đường_dẫn_' * 80)
    # Height-for-width propagation takes multiple layout events after text edits.
    for _ in range(10):
        app.processEvents()
    scroll = panel.stack.widget(1)
    assert scroll.horizontalScrollBar().maximum() == 0
    panel.advanced.setFocus(Qt.TabFocusReason); app.processEvents()
    wav = next(b for b in panel.advanced.findChildren(QPushButton) if b.text() == ui.C.ACTIONS['wav'])
    for target in (panel.duration, panel.trim, panel.fit, panel.fx, panel.fy, wav):
        h.tab_to(app, target)
        state = h.keyboard_diagnostics(app, target, scroll)
        assert state['exact_focus'] and state['center_visible'], state
        h.visible_target(app, scroll, target)
        assert h.keyboard_diagnostics(app, target, scroll)['full_rect_visible']
    for checkbox in (panel.consent, panel.copy_consent, panel.ai_origin):
        assert checkbox.isVisible()
        assert checkbox.label.wordWrap()
        assert checkbox.label.height() >= checkbox.label.heightForWidth(checkbox.label.width())
    # The visual hint must stay bounded even when accepted frame ranges grow.
    old = panel.trim.sizeHint().width()
    panel.trim.setRange(0, 2147483647)
    assert panel.trim.sizeHint().width() == old
    assert panel.trim.valueFromText(panel.trim.textFromValue(2147483647)) == 2147483647


@pytest.mark.parametrize('width,height', [(514, 375), (685, 499)])
@pytest.mark.parametrize('style_name', ['Windows', 'Fusion'])
def test_large_font_stacked_form_keyboard_bounds(panel, app, width, height, style_name):
    """Stress native style metrics locally; actual Windows still needs CI."""
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QStyleFactory, QPushButton, QFormLayout
    style = QStyleFactory.create(style_name)
    if style is None:
        pytest.skip(f'Qt style {style_name} unavailable')
    # Keep the style alive until this panel is destroyed by its fixture.
    style.setParent(panel)
    panel.setStyle(style)
    panel.setStyleSheet(panel.styleSheet() + '\nQWidget {font-size: 20px;}')
    panel.setFixedSize(width, height)
    panel.stack.setCurrentIndex(1)
    panel.advanced.setChecked(True)
    panel.fit.setCurrentText('cover')
    panel.scene_label.setText('Ảnh_' * 300)
    panel.wav_label.setText('WAV_' * 300)
    panel.show()
    for _ in range(12):
        app.processEvents()
    scroll = panel.stack.widget(1)
    viewport = scroll.viewport()
    assert panel.duration.fontMetrics().height() >= 20
    assert scroll.widget().width() == viewport.width()
    assert scroll.horizontalScrollBar().maximum() == 0
    for form in scroll.widget().findChildren(QFormLayout):
        assert form.rowWrapPolicy() == QFormLayout.WrapAllRows
    wav = next(b for b in panel.advanced.findChildren(QPushButton)
               if b.text() == ui.C.ACTIONS['wav'])
    targets = (panel.headline, panel.cta, panel.source, panel.owner, panel.license,
               panel.consent, panel.ai_origin, panel.copy_consent, panel.advanced,
               panel.duration, panel.trim, panel.fit, panel.fx, panel.fy, wav)
    panel.files.setFocus(Qt.TabFocusReason)
    app.processEvents()
    for target in targets:
        for _ in range(80):
            QTest.keyClick(app.focusWidget(), Qt.Key_Tab)
            app.processEvents()
            if app.focusWidget() == target:
                break
        assert app.focusWidget() == target, target
        # The expandable group is taller than the viewport by design; check
        # every actual field/declaration without capture-side scrolling.
        if target is not panel.advanced:
            bounds = QRect(target.mapTo(viewport, target.rect().topLeft()), target.size())
            assert viewport.rect().contains(bounds), (target, bounds, viewport.rect())
        assert scroll.horizontalScrollBar().maximum() == 0
    for checkbox in (panel.consent, panel.ai_origin, panel.copy_consent):
        assert checkbox.label.height() >= checkbox.label.heightForWidth(checkbox.label.width())
    assert panel.duration.maximum() == 1800
    assert panel.trim.maximum() == 100000000


@pytest.fixture
def disjoint_import(tmp_path, monkeypatch):
    """Real separate source directories, same basenames, explicit fixture rights."""
    import wave
    from PIL import Image
    image = tmp_path / 'pictures' / 'selected.png'
    wav = tmp_path / 'audio' / 'selected.wav'
    image.parent.mkdir(); wav.parent.mkdir()
    Image.new('RGB', (64, 64), 'navy').save(image)
    with wave.open(str(wav), 'wb') as stream:
        stream.setnchannels(1); stream.setsampwidth(2); stream.setframerate(48000)
        stream.writeframes(b'\0\0' * 48000)
    declaration = dict(source='Locally generated test fixture', owner='Fixture author',
                       license='Test use permitted', consent=True, ai_origin=False)
    model = dict(profile='product-clean', revision=0, text=dict(headline='', cta=''),
                 items=[dict(path=str(image), declaration=declaration.copy(),
                             edit=dict(duration_frames=30))],
                 wav=dict(path=str(wav), declaration=declaration.copy(), edit={}))
    roots = []
    original = ui.tempfile.mkdtemp
    def tracked(*args, **kwargs):
        name = original(*args, **kwargs)
        if kwargs.get('prefix') == 'voxdub-quick-import-':
            roots.append(Path(name).resolve(strict=True))
        return name
    monkeypatch.setattr(ui.tempfile, 'mkdtemp', tracked)
    yield model, image, wav, roots
    assert roots and all(not root.exists() for root in roots)


def test_disjoint_image_wav_save_and_render(disjoint_import, tmp_path):
    import shutil
    model, image, wav, roots = disjoint_import
    originals = [path.read_bytes() for path in (image, wav)]
    session = ui.create_session(model)
    private = session.asset_root
    try:
        assert all(not root.exists() for root in roots)
        assert image in session._sources and wav in session._sources
        assert session.project['audio'] == dict(mode='wav', asset='asset1')
        assert all(Path(a['path']).parent == Path('.') for a in session.project['assets'].values())
        saved = session.save_as(tmp_path / 'snapshot')
        loaded = ui.life.QuickTemplateProject.load(saved)
        try:
            assert loaded.project == session.project
        finally:
            loaded.cleanup()
        reserve = sum(a['size'] for a in session.project['assets'].values()) + 30 * 200000 + 288*1024*1024
        if shutil.disk_usage(private).free < reserve:
            pytest.skip('Real disjoint image/WAV import + save/load passed; render disk reserve unavailable')
        assert session.render()['result']['output']
    finally:
        session.cleanup()
        assert not private.exists()
        assert [path.read_bytes() for path in (image, wav)] == originals


def test_portable_controlled_windows_crossdrive_import(disjoint_import, monkeypatch):
    """Portable controlled regression, NOT native Windows C:/D: filesystem evidence.

    ntpath demonstrates the old failure; real local sources exercise the import
    with commonpath forbidden, without emulating Windows security/path checks.
    """
    import ntpath
    with pytest.raises(ValueError):
        ntpath.commonpath([r'C:\pictures', r'D:\audio'])
    def forbidden(*args, **kwargs):
        raise AssertionError('Selected files must not require a common drive/root')
    monkeypatch.setattr(ui.os.path, 'commonpath', forbidden)
    model, image, wav, roots = disjoint_import
    session = ui.create_session(model)
    try:
        assert image in session._sources and wav in session._sources
    finally:
        session.cleanup()


@pytest.mark.parametrize('failure', ['partial_copy', 'private_import', 'disk', 'rights', 'symlink', 'hardlink'])
def test_import_staging_failure_preserves_sources(disjoint_import, monkeypatch, tmp_path, failure):
    model, image, wav, roots = disjoint_import
    originals = [path.read_bytes() for path in (image, wav)]
    if failure == 'partial_copy':
        transfer = ui.life._transfer
        def fail(source, target=None, **kwargs):
            if target is not None:
                with Path(target).open('xb') as stream:
                    kwargs['on_create'](Path(target))
                    stream.write(b'partial')
                raise ValueError('injected partial copy')
            return transfer(source, target, **kwargs)
        monkeypatch.setattr(ui.life, '_transfer', fail)
    elif failure == 'private_import':
        def fail(*args, **kwargs):
            raise ValueError('injected private import')
        monkeypatch.setattr(ui.life.QuickTemplateProject, '_compile', fail)
    elif failure == 'disk':
        def fail(*args):
            raise ValueError('injected disk reserve')
        monkeypatch.setattr(ui.life, '_reserve', fail)
    elif failure == 'rights':
        model['wav']['declaration']['consent'] = False
    else:
        alias = tmp_path / 'alias.png'
        try:
            if failure == 'symlink':
                alias.symlink_to(image)
            else:
                os.link(image, alias)
        except OSError as exc:
            # No staging was attempted on hosts without link support.
            roots.append(tmp_path / 'not-created')
            pytest.skip(f'Host cannot create fixture link: {exc}')
        model['items'][0]['path'] = str(alias)
    expected = ui.tm.TemplateMediaError if failure == 'symlink' else ValueError
    with pytest.raises(expected):
        ui.create_session(model)
    assert [path.read_bytes() for path in (image, wav)] == originals
    assert all(not root.exists() for root in roots)
