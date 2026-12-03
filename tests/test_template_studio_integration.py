"""Real native flows, run serially by main before full regression/Windows build.

QT_QPA_PLATFORM=offscreen pytest -q tests/test_template_studio_integration.py
No fake renderer/player or review override. Helper export verifies file integrity;
offscreen execution does not establish that a human watched/heard the preview.
"""
import copy
from fractions import Fraction
import hashlib
import math
import os
from pathlib import Path
import shutil
import struct
import time
import wave

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import pytest
from PIL import Image
from PySide6.QtWidgets import QApplication, QMessageBox

from autodub import template_studio as ts
from autodub_gui import template_studio_page as ui


def wait_idle(app, page, timeout=270):
    deadline = time.monotonic() + timeout
    while page.is_running() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.005)
    assert not page.is_running(), page.status.text()


@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def native(app, tmp_path, monkeypatch):
    assert shutil.which('ffmpeg') and shutil.which('ffprobe'), 'Native verification requires real FFmpeg/ffprobe'
    monkeypatch.setattr(QMessageBox, 'question', lambda *a: QMessageBox.Yes)
    monkeypatch.setattr(ui.QFileDialog, 'getExistingDirectory', lambda *a: str(tmp_path))
    page = ui.TemplateStudioPage()
    try:
        page.new_button.click()
        wait_idle(app, page)
        assert page._root is not None, page.status.text()
        assert page._root.parent == tmp_path
        assert all((page._root / name).is_dir() for name in ('assets', 'renders'))
        yield page
    finally:
        page.shutdown()
        app.processEvents()
        page.deleteLater()
        app.processEvents()


def import_generated(page, app, monkeypatch, key, path):
    before = path.read_bytes()
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: (str(path), ''))
    page.pick_asset(key)
    assert page.is_running(), page.status.text()
    wait_idle(app, page)
    assert key in page._assets, page.status.text()
    asset = page._assets[key]
    assert (page._root / 'assets' / asset['path']).read_bytes() == before
    assert asset['sha256'] == hashlib.sha256(before).hexdigest()
    assert asset['size'] == len(before)
    assert asset['declaration'] == page._declaration()
    assert asset['declaration']['consent'] is True
    assert asset['declaration']['ai_origin'] is False
    assert 'declared_metadata' not in asset
    assert str(path.resolve()) in page._sources
    assert path.read_bytes() == before


@pytest.mark.parametrize('template_id', ['announcement', 'product-focus', 'service-steps'])
def test_native_full_flow(native, app, tmp_path, monkeypatch, template_id):
    page = native
    page.select_template(template_id)
    template = ts.load_template(template_id)
    assert page._template == template_id
    page.source.setText('Generated local test fixtures')
    page.owner.setText('Integration fixture author')
    page.license.setText('Local verification only')
    page.rights.setChecked(True)
    page.non_ai.setChecked(True)
    for key, field in page._texts.items():
        field.setPlainText('Tiếng Việt ' + key)
    page.duration.setValue(1)
    sources = {}
    for index, slot in enumerate(template['slots']):
        key, kind = slot['id'], slot['kind']
        if kind == 'text' or (not slot['required'] and template_id != 'announcement'):
            continue
        path = tmp_path / (key + ('.wav' if kind == 'voice' else '.png'))
        if kind == 'voice':
            # Audible 440 Hz PCM, shorter than the one-second timeline.
            with wave.open(str(path), 'wb') as wav:
                wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                wav.writeframes(b''.join(struct.pack('<h', int(5000 * math.sin(2 * math.pi * 440 * n / 16000)))
                                         for n in range(8000)))
        else:
            Image.new('RGBA' if kind == 'logo' else 'RGB', (96, 64),
                      (240, 80, 20, 180) if kind == 'logo' else (30 * index, 80, 180)).save(path)
        sources[path] = path.read_bytes()
        import_generated(page, app, monkeypatch, key, path)
    page.next_button.click()
    assert page.stack.currentIndex() == 2
    page.color.setCurrentIndex(1)
    page.next_button.click()
    assert page.stack.currentIndex() == 3
    project = copy.deepcopy(page._project())
    page.save_button.click()
    wait_idle(app, page)
    snapshot_path = page._root / 'project.json'
    snapshot = ts.load_snapshot(snapshot_path, page._root / 'assets')
    assert snapshot['project'] == project
    assert snapshot['plan']['media_evidence'] == 'unprobed-declarations'
    assert not page._dirty
    next(iter(page._texts.values())).setPlainText('Unsaved change')
    monkeypatch.setattr(ui.QFileDialog, 'getOpenFileName', lambda *a: (str(snapshot_path), ''))
    page.open_button.click()
    wait_idle(app, page)
    assert page._project() == project, page.status.text()
    assert page._preview is None and not page.review.isEnabled()
    assert not page.export_button.isEnabled()
    page.render_button.click()
    assert page.is_running()
    wait_idle(app, page)
    result = page._preview
    assert result is not None, page.status.text()
    assert result['status'] == 'ready_for_review'
    assert result['requires_human_review'] is True
    assert result['project'] == project
    assert result['plan_sha256'] == snapshot['plan_sha256']
    assert result['total_frames'] == 30 and result['duration_s'] == 1
    assert len(result['font']['sha256']) == 64
    assert set(result['assets']) == set(project['assets'])
    for key, evidence in result['assets'].items():
        assert evidence['sha256'] == project['assets'][key]['sha256']
        assert evidence['probe']['streams']
    streams = result['output_probe']['streams']
    video, = [s for s in streams if s['codec_type'] == 'video']
    assert (video['codec_name'], video['width'], video['height']) == ('h264', 1080, 1920)
    assert Fraction(video['avg_frame_rate']) == 30
    assert int(video['nb_read_frames']) == 30
    audio = [s for s in streams if s['codec_type'] == 'audio']
    assert len(audio) == (1 if template_id == 'announcement' else 0)
    if audio:
        assert abs(float(audio[0]['duration']) - 1) < .05
        assert result['voice_policy'] == 'reject-longer-pad-shorter-with-silence-v1'
    assert not page.review.isChecked() and not page.export_button.isEnabled()
    # Explicit integrity-helper export: no assertion of successful Qt playback.
    destination = tmp_path / 'verified-export.mp4'
    ui.export_preview(page._project(), page._root, result, destination, sources)
    assert ui._digest(destination) == result['output_sha256']
    assert destination.read_bytes() == Path(result['output']).read_bytes()
    assert ts.load_snapshot(snapshot_path, page._root / 'assets')['project'] == project

    next(iter(page._texts.values())).setPlainText('Stale content')
    assert page._preview is None
    assert not page.review.isEnabled() and not page.export_button.isEnabled()
    stale = tmp_path / 'stale.mp4'
    with pytest.raises(ValueError, match=ui.C.REVIEW_REQUIRED):
        ui.export_preview(page._project(), page._root, result, stale)
    assert not stale.exists()
    asset = page._root / 'assets' / project['assets']['media1']['path']
    original = asset.read_bytes()
    try:
        asset.write_bytes(b'tampered asset')
        with pytest.raises(ValueError, match='ASSET_CHANGED'):
            ui.export_preview(project, page._root, result, tmp_path / 'tampered.mp4')
        assert not (tmp_path / 'tampered.mp4').exists()
    finally:
        asset.write_bytes(original)
    assert all(path.read_bytes() == data for path, data in sources.items())
    assert not list(tmp_path.glob('.voxdub-export-*'))
    assert not list(page._root.rglob('.template-render-*'))
