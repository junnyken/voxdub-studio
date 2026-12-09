"""Bounded source Qt automation. Never packaged GUI or human/audio acceptance.

Run once per DPI in a fresh process; Windows workflow owns the 180s tree deadline.
Offscreen requires --diagnostic-offscreen and produces diagnostic evidence only.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import threading
import time
import traceback
import wave

ROOT = Path(__file__).resolve().parents[1]


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def wait_until(app, predicate, seconds, label):
    deadline = time.monotonic() + seconds
    while not predicate():
        if time.monotonic() >= deadline:
            raise TimeoutError(label)
        app.processEvents()
        time.sleep(.01)
    app.processEvents()


def keyboard_diagnostics(app, target, scroll=None):
    """Read-only failure evidence; never focus, activate, or scroll the UI."""
    from PySide6.QtWidgets import QScrollArea, QAbstractSpinBox

    def identity(widget):
        if widget is None:
            return None
        return dict(class_name=widget.metaObject().className(),
                    object_name=widget.objectName())

    if scroll is None:
        ancestor = target.parentWidget()
        while ancestor is not None:
            if isinstance(ancestor, QScrollArea):
                scroll = ancestor
                break
            ancestor = ancestor.parentWidget()
    focused = app.focusWidget()
    proxy = target.focusProxy()
    window = target.window()
    handle = window.windowHandle()
    state = dict(platform=app.platformName(), target=identity(target),
                 focus=identity(focused), focus_proxy=identity(proxy),
                 exact_focus=focused == target,
                 proxy_focus=proxy is not None and focused == proxy,
                 descendant_focus=focused is not None and target.isAncestorOf(focused),
                 target_visible=target.isVisible(), target_enabled=target.isEnabled(),
                 target_has_focus=target.hasFocus(), focus_policy=int(target.focusPolicy()),
                 target_rect=list(target.rect().getRect()),
                 window_rect=list(window.rect().getRect()),
                 window_active=window.isActiveWindow(),
                 active_window=identity(app.activeWindow()),
                 focus_window_active=bool(app.focusWindow() and app.focusWindow().isActive()),
                 window_exposed=handle.isExposed() if handle else None)
    if isinstance(target, QAbstractSpinBox):
        editor = target.lineEdit()
        state['spin_editor'] = dict(identity=identity(editor), focused=focused == editor,
                                    has_focus=editor.hasFocus(),
                                    rect_in_target=list(editor.geometry().getRect()))
    if scroll is not None:
        viewport = scroll.viewport()
        rect = target.rect().translated(target.mapTo(viewport, target.rect().topLeft()))
        def bar_state(bar):
            return dict(value=bar.value(), minimum=bar.minimum(), maximum=bar.maximum(),
                        page_step=bar.pageStep())
        state.update(target_in_viewport=list(rect.getRect()),
                     viewport=list(viewport.rect().getRect()),
                     center_visible=viewport.rect().contains(rect.center()),
                     full_rect_visible=viewport.rect().contains(rect),
                     oversized=rect.width() > viewport.width() or rect.height() > viewport.height(),
                     horizontal_scroll=bar_state(scroll.horizontalScrollBar()),
                     vertical_scroll=bar_state(scroll.verticalScrollBar()))
    return state


def tab_to(app, target, limit=80):
    """Use real Tab events; never substitute setFocus for keyboard reachability."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    history = []
    for count in range(limit + 1):
        focused = app.focusWidget()
        if focused == target:
            return count
        history.append(keyboard_diagnostics(app, target)['focus'])
        require(focused is not None, 'Tab traversal lost focus: ' +
                json.dumps(keyboard_diagnostics(app, target)))
        QTest.keyClick(focused, Qt.Key_Tab)
        app.processEvents()
    raise RuntimeError('Keyboard target unreachable by Tab: ' + json.dumps(dict(
        tabs=limit, recent_focus=history[-12:], state=keyboard_diagnostics(app, target))))


def visible_target(app, scroll, target, *, full_control=True):
    """Capture each actual control, not its containing Advanced group."""
    scroll.ensureWidgetVisible(target, 0, 0)
    app.processEvents()
    # Spin boxes expose an editor focus proxy: Qt may reveal only its cursor.
    # Also reveal the actual target bounds, including the step buttons.
    content_rect = target.rect().translated(target.mapTo(scroll.widget(), target.rect().topLeft()))
    scroll.ensureVisible(content_rect.right(), content_rect.bottom(), 1, 1)
    scroll.ensureVisible(content_rect.left(), content_rect.top(), 1, 1)
    app.processEvents()
    viewport = scroll.viewport()
    rect = target.rect().translated(target.mapTo(viewport, target.rect().topLeft()))
    require(target.isVisible() and (viewport.rect().contains(rect) if full_control
                                   else viewport.rect().contains(rect.center())),
            'Target control outside captured viewport: ' +
            json.dumps(keyboard_diagnostics(app, target, scroll)))
    return dict(rect=[rect.x(), rect.y(), rect.width(), rect.height()],
                viewport=[viewport.width(), viewport.height()],
                scroll=[scroll.horizontalScrollBar().value(), scroll.verticalScrollBar().value()])


@contextmanager
def chosen_file(dialog, method, path):
    """Only replace the OS file chooser, not lifecycle/player/render behavior."""
    original = getattr(dialog, method)
    setattr(dialog, method, staticmethod(lambda *a, **kw: (str(path), '')))
    try:
        yield
    finally:
        setattr(dialog, method, original)


def create_fixtures(directory):
    from PIL import Image, ImageDraw
    directory.mkdir()
    image = directory / 'Ảnh tự tạo #1.png'
    canvas = Image.new('RGB', (480, 320), 'navy')
    ImageDraw.Draw(canvas).rectangle((330, 30, 460, 300), fill='orange')
    canvas.save(image)
    clip = directory / 'Đoạn phim ngắn.mp4'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-f', 'lavfi',
                    '-i', 'testsrc2=size=320x240:rate=30', '-t', '1.5',
                    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(clip)],
                   check=True, timeout=20, capture_output=True)
    audio = directory / 'Âm thanh tự tạo.wav'
    with wave.open(str(audio), 'wb') as stream:
        stream.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b''.join(struct.pack('<h', int(4000 * math.sin(2 * math.pi * 440 * i / 24000)))
                                   for i in range(12000)))
    return image, clip, audio


def exercise(output, report, diagnostic):
    sys.path.insert(0, str(ROOT))
    import PySide6
    from PySide6.QtCore import Qt, qVersion
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QPushButton
    from autodub_gui import quick_template_panel as ui

    app = QApplication([])
    report['versions'] = dict(python=sys.version, pyside=PySide6.__version__, qt=qVersion())
    report['qt_platform'] = app.platformName()
    require(app.platformName() == ('offscreen' if diagnostic else 'windows'), 'Unexpected Qt platform')
    for tool in ('ffmpeg', 'ffprobe'):
        report['versions'][tool] = subprocess.check_output([tool, '-version'], timeout=10, text=True).splitlines()[0]
    report['source_hashes'] = {name: sha256(ROOT / name) for name in (
        'scripts/verify_quick_native_acceptance.py', 'autodub_gui/quick_template_panel.py',
        'autodub/quick_template_project.py', 'autodub/quick_template_renderer.py')}
    panel = ui.QuickTemplatePanel()
    report['checks'] = checks = {}
    report['screenshots'] = shots = {}

    def stage(name):
        report['stage'] = name
        (output / 'status.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    def idle():
        wait_until(app, lambda: not panel.is_running() and panel._image_worker is None
                   and panel._image_pending is None, 90, 'worker completion timeout')

    def shot(name):
        app.processEvents()
        pixmap = panel.grab()
        path = output / (name + '.png')
        require(pixmap.save(str(path)), 'Screenshot save failed')
        shots[name] = dict(path=path.name, sha256=sha256(path),
                           pixels=[pixmap.width(), pixmap.height()],
                           logical=[panel.width(), panel.height()],
                           actual_dpr=pixmap.devicePixelRatio(),
                           window_dpr=panel.devicePixelRatioF(),
                           screen_dpr=panel.screen().devicePixelRatio())
        require(abs(pixmap.width() - panel.width() * pixmap.devicePixelRatio()) <= 1,
                'Screenshot width/DPR mismatch')
        require(abs(pixmap.height() - panel.height() * pixmap.devicePixelRatio()) <= 1,
                'Screenshot height/DPR mismatch')
        if not diagnostic:
            require(abs(panel.devicePixelRatioF() - float(report['scale'])) < .05, 'Requested DPI was not realized')

    def activate(widget):
        widget.setFocus(Qt.TabFocusReason)
        app.processEvents()
        require(app.focusWidget() == widget, 'Keyboard target did not gain focus')
        QTest.keyClick(widget, Qt.Key_Space)
        app.processEvents()

    try:
        stage('gallery')
        panel.resize(*report.get('diagnostic_logical_size', [1100, 850])); panel.show(); idle()
        entries = ui.read_catalog(panel.catalog_root)
        require(len(entries) == 3 and all(m and not e for _, _, m, e in entries), 'Gallery not hash-ready')
        require(len(panel._cards) == 3, 'Gallery cards missing')
        report['gallery'] = [dict(profile=p, manifest_sha256=sha256(folder / 'manifest.json'),
                                  files=m['files']) for p, folder, m, _ in entries]
        checks['gallery3_hash_readiness'] = True
        shot('gallery')
        use = next(b for b in panel._cards[0].findChildren(QPushButton) if b.text() == ui.C.ACTIONS['use'])
        activate(use)
        require(panel.stack.currentIndex() == 1, 'Keyboard profile selection failed')
        panel.headline.setFocus(); app.processEvents()
        before = app.focusWidget(); QTest.keyClick(before, Qt.Key_Tab); app.processEvents()
        require(app.focusWidget() is not None and app.focusWidget() != before, 'Tab did not advance focus')
        stage('media')
        image, clip, audio = create_fixtures(output / 'Nguồn tự tạo')
        originals = {str(p): sha256(p) for p in (image, clip, audio)}
        report['source_media'] = originals
        panel.source.setText('Self-created acceptance fixtures'); panel.owner.setText('Automation fixture')
        panel.license.setText('Self-owned test use'); panel.consent.setChecked(True)
        panel.copy_consent.setChecked(True)
        panel.add_paths([str(image), str(clip)]); idle()
        panel.files.setCurrentRow(1); panel.files.setFocus(); app.processEvents()
        require(app.focusWidget() == panel.files, 'Media list focus failed')
        QTest.keyClick(panel.files, Qt.Key_Up, Qt.AltModifier)
        require(Path(panel.items[0]['path']) == clip, 'Keyboard reorder failed')
        QTest.keyClick(panel.files, Qt.Key_Down)
        require(panel.files.currentRow() == 1, 'Keyboard row navigation failed')
        checks['keyboard_focus_tab_select_reorder_navigation'] = True
        idle(); shot('media')
        activate(panel.advanced)
        require(panel.advanced.isChecked(), 'Keyboard advanced toggle failed')
        for row in range(2):
            panel.files.setCurrentRow(row); panel.duration.setValue(30)
        with chosen_file(ui.QFileDialog, 'getOpenFileName', audio):
            panel.pick_wav()
        require(panel.wav and panel.wav['path'] == str(audio), 'WAV chooser binding failed')
        idle()
        scroll = panel.stack.widget(1)
        wav_button = next(b for b in panel.advanced.findChildren(QPushButton)
                          if b.text() == ui.C.ACTIONS['wav'])
        # Return to the toggle, then traverse actual keyboard focus order.
        panel.advanced.setFocus(Qt.TabFocusReason); app.processEvents()
        report['advanced_targets'] = targets = {}
        for name, control in (('duration', panel.duration), ('trim', panel.trim), ('wav_button', wav_button)):
            tabs = tab_to(app, control)
            viewport = scroll.viewport()
            require(viewport.rect().contains(control.mapTo(viewport, control.rect().center())),
                    'Keyboard-focused control outside viewport: ' +
                    json.dumps(dict(tabs=tabs, state=keyboard_diagnostics(app, control, scroll))))
            targets[name] = dict(tabs=tabs, **visible_target(app, scroll, control))
            shot('advanced-' + name)
        targets['wav_label'] = visible_target(app, scroll, panel.wav_label, full_control=False)
        shot('advanced-wav')
        checks['advanced_keyboard_reachable_visible'] = True
        stage('render')
        panel.render_preview(); idle()
        require(panel._receipt is not None, 'Render failed: ' + panel.status.text())
        require(not panel.export_button.isEnabled() and not panel.review_button.isEnabled(), 'Premature review/export')
        report['render_receipt'] = panel._receipt
        frame_evidence = []

        def frame_seen(frame):
            if frame.isValid() and len(frame_evidence) < 3:
                frame_evidence.append(dict(width=frame.width(), height=frame.height(), start_us=frame.startTime()))
        panel.video.videoSink().videoFrameChanged.connect(frame_seen)
        stage('playback')
        activate(panel.play_button)
        wait_until(app, lambda: len(frame_evidence) >= 2 or panel._play_error, 15, 'Actual video frames timeout')
        shot('preview')
        frame_image = panel.video.videoSink().videoFrame().toImage()
        frame_path = output / 'decoded-player-frame.png'
        require(not frame_image.isNull() and frame_image.save(str(frame_path)), 'Decoded frame evidence missing')
        report['decoded_frame'] = dict(path=frame_path.name, sha256=sha256(frame_path),
                                       pixels=[frame_image.width(), frame_image.height()])
        wait_until(app, lambda: panel.review_button.isEnabled() or panel._play_error, 20, 'Real playback gate timeout')
        report['playback'] = dict(frames=panel._frames, observed_ms=panel._observed,
                                 duration_ms=panel.player.duration(), error=panel.player.errorString(),
                                 frame_samples=frame_evidence, source=panel.player.source().toLocalFile())
        require(not panel._play_error and panel.review_button.isEnabled() and len(frame_evidence) >= 2,
                'Actual frames/playback did not unlock review')
        checks['real_render_player_frames'] = True
        report['review_acknowledgment'] = 'Explicit automated test action; no human viewing/listening claim'
        activate(panel.review_button); idle()
        require(panel.export_button.isEnabled(), 'Test acknowledgment failed')
        stage('export')
        exported = output / 'Bản xuất chính xác.mp4'
        with chosen_file(ui.QFileDialog, 'getSaveFileName', exported):
            panel.export_video(); idle()
        require(exported.read_bytes() == Path(panel._binding).read_bytes(), 'Export bytes differ')
        report['export'] = dict(path=exported.name, sha256=sha256(exported), bytes=exported.stat().st_size)
        checks['exactbyte_export'] = True
        # A real edit invalidates both the UI and lifecycle review, not just a disabled button.
        panel.stack.setCurrentIndex(1); panel.files.setCurrentRow(1)
        panel.duration.setValue(31)
        require(panel._receipt is None and not panel.export_button.isEnabled(), 'Edit retained UI review')
        panel.review(); panel.export_video(); idle()
        require(not panel.export_button.isEnabled(), 'Stale UI acknowledgment accepted')
        panel._prepare(panel.model())
        rejected = output / 'stale-must-not-exist.mp4'
        try:
            panel._session.export(rejected)
        except ValueError as exc:
            report['stale_rejection'] = str(exc)
        else:
            raise RuntimeError('Lifecycle exported stale review')
        require(not rejected.exists(), 'Stale export created output')
        checks['edit_stale_review_rejected'] = True
        stage('save-reopen')
        expected = panel.model()
        expected_hashes = [sha256(x['path']) for x in expected['items'] + [expected['wav']]]
        snapshot = output / 'Bản nháp mới'
        with chosen_file(ui.QFileDialog, 'getSaveFileName', snapshot):
            panel.save_as(); idle()
        require((snapshot / 'manifest.json').is_file(), 'Save failed: ' + panel.status.text())
        with chosen_file(ui.QFileDialog, 'getOpenFileName', snapshot / 'manifest.json'):
            panel.load(); idle()
        reopened = panel.model()
        require(reopened['profile'] == expected['profile'] and len(reopened['items']) == 2
                and reopened['wav'] is not None and reopened['text'] == expected['text']
                and [x['edit'] for x in reopened['items']] == [x['edit'] for x in expected['items']], 'Snapshot content mismatch')
        require([sha256(x['path']) for x in reopened['items'] + [reopened['wav']]] == expected_hashes,
                'Reopened media bytes/order mismatch')
        report['snapshot'] = dict(manifest_sha256=sha256(snapshot / 'manifest.json'),
                                  reopened_media_sha256=expected_hashes)
        require(not panel._receipt and not panel.export_button.isEnabled(), 'Reload restored review')
        checks['save_reopen_no_review'] = True
        # Hold an actual lifecycle save worker after completion until the close attempt.
        stage('close-worker')
        entered, release = threading.Event(), threading.Event()
        close_snapshot = output / 'Worker close snapshot'
        def save_worker():
            panel._session.save_as(close_snapshot)
            entered.set()
            require(release.wait(5), 'Close worker release deadline')
        require(panel._run(save_worker, lambda _: None), 'Could not launch close worker')
        try:
            wait_until(app, entered.is_set, 30, 'Close save worker timeout')
            panel.close(); app.processEvents()
            require(panel.isVisible() and panel.is_running() and not panel._closing, 'Close was not deferred')
        finally:
            release.set()
        idle()
        checks['close_during_lifecycle_worker_deferred'] = True
        private_root = panel._session.asset_root
        panel.close(); app.processEvents()
        require(panel._closing and not panel.isVisible() and not private_root.exists(), 'Close cleanup failed')
        require(all(sha256(p) == digest for p, digest in originals.items()), 'Original media changed')
        checks['source_unchanged_cleanup'] = True
        stage('complete')
    finally:
        report['terminal_panel'] = dict(status_text=panel.status.text(), closing=panel._closing,
                                        frames=panel._frames, observed_ms=panel._observed,
                                        player_error=panel.player.errorString() if panel.player else 'unavailable')
        panel.shutdown()
        app.processEvents()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--scale', choices=('1', '1.5', '2'), required=True)
    parser.add_argument('--diagnostic-offscreen', action='store_true')
    parser.add_argument('--diagnostic-logical-size', type=int, nargs=2, metavar=('WIDTH', 'HEIGHT'))
    args = parser.parse_args(argv)
    if args.diagnostic_logical_size and (not args.diagnostic_offscreen or min(args.diagnostic_logical_size) <= 0):
        parser.error('--diagnostic-logical-size requires offscreen and positive dimensions')
    args.output.mkdir(parents=True, exist_ok=False)
    report = dict(status='running', scale=args.scale, platform=sys.platform, errors=[],
                  evidence_kind='offscreen-diagnostic' if args.diagnostic_offscreen else 'windows-source-automation',
                  human_uat_verified=False, packaged_gui_uat_verified=False, audio_listened=False)
    if args.diagnostic_logical_size:
        report['diagnostic_logical_size'] = args.diagnostic_logical_size
    started = time.monotonic()
    report['stage'] = 'initializing'
    (args.output / 'status.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    code = 1
    try:
        require(args.diagnostic_offscreen or sys.platform == 'win32', 'Actual Windows required (or explicit diagnostic flag)')
        os.environ['QT_QPA_PLATFORM'] = 'offscreen' if args.diagnostic_offscreen else 'windows'
        os.environ['QT_SCALE_FACTOR'] = args.scale
        os.environ['QT_SCALE_FACTOR_ROUNDING_POLICY'] = 'PassThrough'
        # No application/provider configuration is loaded by this source-panel harness.
        for key in ('VOXDUB_API_URL', 'VOXDUB_API_KEY'):
            os.environ.pop(key, None)
        exercise(args.output, report, args.diagnostic_offscreen)
        report['status'] = 'diagnostic-passed' if args.diagnostic_offscreen else 'passed'
        code = 0
    except Exception:
        report['status'] = 'failed'
        report['errors'].append(traceback.format_exc())
    finally:
        report.update(exit_code=code, elapsed_seconds=round(time.monotonic() - started, 3))
        (args.output / 'status.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
