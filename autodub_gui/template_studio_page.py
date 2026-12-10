"""Native local-only Template Studio. No live brand/cloud or executable templates.

Integration: TemplateStudioPage(parent=None, *, ffmpeg_path='ffmpeg',
ffprobe_path='ffprobe'), is_running(), defer_close(),
shutdown(). Host must call defer_close before closing, shutdown on final quit.
All file hashing, copying, snapshot validation and rendering run in one owned
QThread. No cancellation/terminate: renderer has bounded subprocess timeouts.
"""
from __future__ import annotations

import copy
import hashlib
import os
from pathlib import Path
import tempfile
import uuid

from PySide6.QtCore import QThread, Signal, Slot, QUrl
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog,
    QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
    QProgressBar, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QGroupBox,
    QVBoxLayout, QWidget)

from autodub import template_studio as ts
from . import template_studio_copy as C, tokens as T

MAX_ASSET_BYTES = 256 * 1024 * 1024


def _digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def _project_root(root):
    root = Path(root).resolve(strict=True)
    for name in ('assets', 'renders', 'project.json'):
        candidate = root / name
        if candidate.is_symlink():
            raise ValueError(C.PRIVATE)
    if not (root / 'assets').is_dir():
        raise ValueError(C.NO_PROJECT)
    return root


def import_asset(source, asset_root, kind, declaration):
    """Bounded streaming copy; no media-support claim until T2 preflight."""
    if Path(asset_root).is_symlink():
        raise ValueError(C.PRIVATE)
    source, root = Path(source), Path(asset_root).resolve(strict=True)
    allowed = {'image': {'.png', '.jpg', '.jpeg'}, 'video': {'.mp4'},
               'logo': {'.png'}, 'voice': {'.wav'}}
    if source.suffix.lower() not in allowed[kind]:
        raise ValueError(C.UNSUPPORTED)
    if source.is_symlink() or not source.is_file():
        raise ValueError(C.UNSUPPORTED)
    if not 0 < source.stat().st_size <= MAX_ASSET_BYTES:
        raise ValueError(C.RESOURCE)
    name = uuid.uuid4().hex + source.suffix.lower()
    target = root / name
    digest, size = hashlib.sha256(), 0
    try:
        with source.open('rb') as src, target.open('xb') as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b''):
                size += len(chunk)
                if size > MAX_ASSET_BYTES:
                    raise ValueError(C.RESOURCE)
                digest.update(chunk)
                dst.write(chunk)
        if not size:
            raise ValueError(C.RESOURCE)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return {'path': name, 'sha256': digest.hexdigest(), 'size': size,
            'kind': kind, 'declaration': copy.deepcopy(declaration)}


def export_preview(project, root, preview, destination, source_paths=()):
    """Verify current compile and exact rendered bytes before atomic copy."""
    root = _project_root(root)
    plan = ts.compile_project(project, root / 'assets')
    if ts._hash(plan) != preview['plan_sha256']:
        raise ValueError(C.REVIEW_REQUIRED)
    target = Path(destination).resolve()
    if target.exists() or target.is_relative_to(root.resolve()) or target in {Path(p).resolve() for p in source_paths}:
        raise ValueError(C.PRIVATE)
    source = Path(preview['output'])
    handle, temporary = tempfile.mkstemp(prefix='.voxdub-export-', suffix='.mp4', dir=target.parent)
    try:
        digest = hashlib.sha256()
        with os.fdopen(handle, 'wb') as dst, source.open('rb') as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b''):
                digest.update(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        if digest.hexdigest() != preview['output_sha256']:
            raise ValueError(C.REVIEW_REQUIRED)
        # Atomic no-clobber publication; a destination created during copying
        # must never be overwritten (it could now be a user's source file).
        os.link(temporary, target)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return str(target)


class TemplateSketch(QWidget):
    """Original native layout schematic; never displayed as rendered evidence."""
    def __init__(self, template_id, parent=None):
        super().__init__(parent)
        self.template_id = template_id
        self.setFixedSize(72, 128)
        self.setAccessibleName(C.SCHEMATIC)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(T.BG_PANEL))
        painter.setPen(QColor(T.PRIMARY))
        painter.drawRect(1, 1, self.width() - 3, self.height() - 3)
        media_y = 20 if self.template_id == 'service-steps' else 34
        painter.fillRect(8, media_y, 56, 52, QColor(T.BG_SELECTED))
        painter.fillRect(12, 12 if media_y == 34 else 86, 48, 4, QColor(T.TEXT_PRIMARY))
        painter.fillRect(16, 104, 40, 4, QColor(T.ACCENT_PURPLE))
        painter.end()


class StudioWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            result = self.function()
        except Exception as exc:
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class TemplateStudioPage(QWidget):
    def __init__(self, parent=None, *, ffmpeg_path='ffmpeg', ffprobe_path='ffprobe'):
        super().__init__(parent)
        self._ffmpeg_path = str(ffmpeg_path)
        self._ffprobe_path = str(ffprobe_path)
        self._worker = None
        self._closing = False
        self._root = None
        self._template = None
        self._drafts = {}
        self._assets = {}
        self._sources = set()
        self._dirty = False
        self._preview = None
        self._revision = 0
        self._render_revision = None
        self._loading = False
        self._texts = {}
        self._files = {}
        self._success = None
        self._script_review_panel = None
        self._guided_wizard = None
        self._build()
        # Additive navigation: retain the legacy widget tree and contracts.
        from PySide6.QtWidgets import QTabWidget
        from .quick_template_panel import QuickTemplatePanel
        outer = self.layout()
        legacy = QWidget()
        legacy_layout = QVBoxLayout(legacy)
        while outer.count():
            legacy_layout.addItem(outer.takeAt(0))
        tabs = QTabWidget()
        self.quick_panel = QuickTemplatePanel(self)
        tabs.addTab(self.quick_panel, 'Tạo nhanh')
        tabs.addTab(legacy, 'Studio truyền thống')
        outer.addWidget(tabs)
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    def _button(self, text, callback, layout):
        button = QPushButton(text)
        button.clicked.connect(callback)
        layout.addWidget(button)
        return button

    def _build(self):
        outer = QVBoxLayout(self)
        outer.setSpacing(T.SP_3)
        title = QLabel(C.TITLE)
        title.setObjectName('pageTitle')
        outer.addWidget(title)
        hint = QLabel(C.LIMITS)
        hint.setWordWrap(True)
        outer.addWidget(hint)
        self.controls = QWidget()
        outer.addWidget(self.controls, 1)
        body = QVBoxLayout(self.controls)
        actions = QHBoxLayout()
        body.addLayout(actions)
        self.new_button = self._button(C.NEW, self.new_project, actions)
        self.open_button = self._button(C.OPEN, self.open_project, actions)
        self.save_button = self._button(C.SAVE, self.save_project, actions)
        self.script_review_button = self._button(C.SCRIPT_REVIEW, self.open_script_review, actions)
        self.guided_script_button = self._button(C.GUIDED_SCRIPT, self.open_guided_script, actions)
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        self.gallery = QWidget()
        gallery = QVBoxLayout(self.gallery)
        gallery.addWidget(QLabel(C.STEPS[0]))
        for template in ts.list_templates():
            tid = template['id']
            card = QGroupBox(C.TEMPLATES[tid])
            row = QHBoxLayout(card)
            row.addWidget(TemplateSketch(tid))
            detail = QVBoxLayout()
            summary = QLabel(C.SUMMARIES[tid])
            summary.setWordWrap(True)
            detail.addWidget(summary)
            caption = QLabel(C.SCHEMATIC)
            caption.setWordWrap(True)
            detail.addWidget(caption)
            self._button(C.STEPS[0], lambda checked=False, key=tid: self.select_template(key), detail)
            row.addLayout(detail, 1)
            gallery.addWidget(card)
        gallery.addStretch()
        gallery_scroll = QScrollArea()
        gallery_scroll.setWidgetResizable(True)
        gallery_scroll.setWidget(self.gallery)
        self.stack.addWidget(gallery_scroll)
        self.slots_page = QWidget()
        self.slots_layout = QFormLayout(self.slots_page)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.slots_page)
        self.stack.addWidget(scroll)
        self.brand_page = QWidget()
        brand = QFormLayout(self.brand_page)
        self.color = QComboBox()
        self.color.addItems(C.COLORS)
        self.color.currentIndexChanged.connect(self._changed)
        brand.addRow(C.COLOR, self.color)
        brand.addRow(QLabel(C.FONT))
        for key in ('logo', 'voice'):
            brand.addRow(C.SLOTS[key], self._file_row(key))
        self.stack.addWidget(self.brand_page)
        self.preview_page = QWidget()
        preview = QVBoxLayout(self.preview_page)
        self.render_button = self._button(C.RENDER, self.render, preview)
        self.player = None
        try:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget()
            self.video.setMinimumHeight(180)
            preview.addWidget(self.video, 1)
            self.audio = QAudioOutput(self)
            self.player = QMediaPlayer(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video)
            self.player.errorOccurred.connect(self._player_error)
            self.play_button = self._button(C.PLAY, self._play, preview)
        except ImportError:
            preview.addWidget(QLabel(C.PLAYER_ERROR.format(error='QtMultimedia')))
        self.review = QCheckBox(C.REVIEW)
        self.review.toggled.connect(self._update_review)
        preview.addWidget(self.review)
        self.export_button = self._button(C.EXPORT, self.export_file, preview)
        self.stack.addWidget(self.preview_page)
        navigation = QHBoxLayout()
        body.addLayout(navigation)
        self.back_button = self._button(C.BACK, self.back, navigation)
        self.next_button = self._button(C.NEXT, self.next, navigation)
        self.status = QLabel(C.NO_PROJECT)
        self.status.setWordWrap(True)
        self.status.setTextInteractionFlags(self.status.textInteractionFlags())
        outer.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        outer.addWidget(self.progress)
        self._invalidate()

    def _file_row(self, key):
        row = QWidget()
        layout = QHBoxLayout(row)
        label = QLabel(C.EMPTY)
        label.setWordWrap(True)
        layout.addWidget(label, 1)
        self._files[key] = label
        self._button(C.PICK, lambda: self.pick_asset(key), layout)
        self._button(C.REMOVE, lambda: self.remove_asset(key), layout)
        return row

    def _invalidate(self):
        self._preview = None
        if hasattr(self, 'review'):
            self.review.setChecked(False)
            self.review.setEnabled(False)
            self.export_button.setEnabled(False)
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())

    def _changed(self, *args):
        if self._loading:
            return
        self._revision += 1
        self._dirty = True
        self._invalidate()
        self.status.setText(C.STALE)

    def _confirm_switch(self):
        return not self._dirty or QMessageBox.question(self, C.TITLE, C.UNSAVED) == QMessageBox.Yes

    def new_project(self):
        if self._worker or not self._confirm_switch():
            return
        directory = QFileDialog.getExistingDirectory(self, C.NEW)
        if not directory:
            return
        def create():
            root = Path(tempfile.mkdtemp(prefix='voxdub-project-', dir=directory))
            (root / 'assets').mkdir()
            (root / 'renders').mkdir()
            return root
        self._start(create, self._new_ready)

    def _new_ready(self, root):
        self._root = root
        self._drafts.clear()
        self._assets.clear()
        self._sources.clear()
        self._template = None
        self._loading = True
        self.color.setCurrentIndex(0)
        for key in ('logo', 'voice'):
            self._files[key].setText(C.EMPTY)
        self._loading = False
        self._changed()
        self._dirty = False
        self.stack.setCurrentIndex(0)
        self.status.setText(str(root))

    def _capture(self):
        if self._template:
            self._drafts[self._template] = {
                'text': {key: field.toPlainText() for key, field in self._texts.items()},
                'duration': self.duration.value(),
                'media': {k: copy.deepcopy(v) for k, v in self._assets.items() if k.startswith('media')},
                'declaration': [self.source.text(), self.owner.text(), self.license.text(), self.rights.isChecked(), self.non_ai.isChecked()]}

    def select_template(self, template_id, *, confirm=True):
        if self._worker:
            return
        if self._root is None:
            self.status.setText(C.NO_PROJECT)
            return
        if template_id != self._template and confirm and not self._confirm_switch():
            return
        self._capture()
        self._loading = True
        self._template = template_id
        self._texts = {}
        while self.slots_layout.rowCount():
            self.slots_layout.removeRow(0)
        self._files = {k: v for k, v in self._files.items() if k in ('logo', 'voice')}
        self._assets = {k: v for k, v in self._assets.items() if k in ('logo', 'voice')}
        draft = self._drafts.get(template_id, {})
        self._assets.update(copy.deepcopy(draft.get('media', {})))
        for slot in ts.load_template(template_id)['slots']:
            key = slot['id']
            if slot['kind'] == 'text':
                field = QPlainTextEdit()
                field.setMaximumHeight(90)
                field.setPlainText(draft.get('text', {}).get(key, ''))
                self._texts[key] = field
                label = QLabel()
                label.setWordWrap(True)
                def update(field=field, label=label, slot=slot):
                    label.setText(C.TEXT_LIMIT.format(label=C.SLOTS[slot['id']], count=len(field.toPlainText()), maximum=slot['max_length'], lines=slot['max_lines']))
                update()
                field.textChanged.connect(update)
                field.textChanged.connect(self._changed)
                self.slots_layout.addRow(label, field)
            elif slot['required']:
                self.slots_layout.addRow(C.SLOTS[key], self._file_row(key))
                if key in self._assets:
                    self._files[key].setText(self._assets[key]['path'])
        self.duration = QSpinBox()
        self.duration.setRange(1, 60)
        self.duration.setValue(draft.get('duration', 6))
        self.duration.valueChanged.connect(self._changed)
        self.slots_layout.addRow(C.DURATION, self.duration)
        declaration = draft.get('declaration', ['', '', '', False, False])
        self.source, self.owner, self.license = QLineEdit(declaration[0]), QLineEdit(declaration[1]), QLineEdit(declaration[2])
        for label, field in ((C.SOURCE, self.source), (C.OWNER, self.owner), (C.LICENSE, self.license)):
            field.setMaxLength(4096)
            field.textChanged.connect(self._changed)
            self.slots_layout.addRow(label, field)
        self.rights = QCheckBox(C.RIGHTS)
        self.rights.setChecked(declaration[3])
        self.rights.toggled.connect(self._changed)
        self.slots_layout.addRow(self.rights)
        self.non_ai = QCheckBox(C.NON_AI)
        self.non_ai.setChecked(declaration[4])
        self.non_ai.toggled.connect(self._changed)
        self.slots_layout.addRow(self.non_ai)
        note = QLabel(C.DECLARATION)
        note.setWordWrap(True)
        self.slots_layout.addRow(note)
        self._loading = False
        self._changed()
        self.stack.setCurrentIndex(1)

    def _declaration(self):
        values = [self.source.text().strip(), self.owner.text().strip(), self.license.text().strip()]
        if not all(values) or not self.rights.isChecked() or not self.non_ai.isChecked():
            raise ValueError(C.MISSING)
        return dict(zip(('source', 'owner', 'license'), values), consent=True, ai_origin=False)

    def pick_asset(self, key):
        if self._worker or not self._template:
            return
        try:
            declaration = self._declaration()
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        slot = next(s for s in ts.load_template(self._template)['slots'] if s['id'] == key)
        patterns = {'image': '*.png *.jpg *.jpeg', 'media': '*.png *.jpg *.jpeg *.mp4', 'logo': '*.png', 'voice': '*.wav'}
        source, _ = QFileDialog.getOpenFileName(self, C.PICK, '', f"{C.SLOTS[key]} ({patterns[slot['kind']]})")
        if not source:
            return
        kind = slot['kind']
        if kind == 'media':
            kind = 'video' if Path(source).suffix.lower() == '.mp4' else 'image'
        def done(asset):
            self._assets[key] = asset
            self._sources.add(str(Path(source).resolve()))
            self._files[key].setText(asset['path'])
            self._changed()
            self.status.setText(C.READY)
        self._start(lambda: import_asset(source, self._root / 'assets', kind, declaration), done)

    def remove_asset(self, key):
        if self._worker:
            return
        self._assets.pop(key, None)
        self._files[key].setText(C.EMPTY)
        self._changed()

    def _project(self):
        if self._root is None or not self._template:
            raise ValueError(C.NO_PROJECT)
        self._declaration()
        template = ts.load_template(self._template)
        bindings = {key: field.toPlainText() for key, field in self._texts.items()}
        for slot in template['slots']:
            if slot['required'] and slot['kind'] != 'text' and slot['id'] not in self._assets:
                raise ValueError(C.MISSING)
            if slot['kind'] == 'text':
                value = bindings[slot['id']]
                if not value.strip() or len(value) > slot['max_length'] or len(value.splitlines()) > slot['max_lines']:
                    raise ValueError(C.MISSING + ' ' + C.SLOTS[slot['id']])
        bindings.update({k: k for k in self._assets})
        # Public exact-byte template hash; never add UI state to T1 schema.
        template_hash = hashlib.sha256((ts.TEMPLATE_DIR / (self._template + '.json')).read_bytes()).hexdigest()
        voice = {'snapshot_version': 1, 'mode': 'file' if 'voice' in self._assets else 'none'}
        if voice['mode'] == 'file':
            voice['asset'] = 'voice'
        return {'schema_version': 'voxdub.template-project.v1',
                'template': {'id': self._template, 'version': 1, 'sha256': template_hash},
                'duration_seconds': self.duration.value(), 'bindings': bindings,
                'assets': copy.deepcopy(self._assets),
                'brand': {'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': ('indigo', 'purple')[self.color.currentIndex()]},
                'voice': voice}

    def back(self):
        if not self._worker:
            self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))

    def next(self):
        if self._worker or not self._template:
            return
        try:
            self._project()
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self.stack.setCurrentIndex(min(3, self.stack.currentIndex() + 1))

    def save_project(self):
        if self._worker:
            return
        try:
            project = self._project()
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self._start(lambda: ts.save_snapshot(project, _project_root(self._root) / 'project.json', self._root / 'assets'), self._saved)

    def _saved(self, result):
        self._dirty = False
        self.status.setText(C.SAVED)

    def open_project(self):
        if self._worker or not self._confirm_switch():
            return
        path, _ = QFileDialog.getOpenFileName(self, C.OPEN, '', 'JSON (*.json)')
        if path:
            root = Path(path).resolve().parent
            self._start(lambda: (root, ts.load_snapshot(path, _project_root(root) / 'assets')), self._opened)

    def _opened(self, result):
        root, snapshot = result
        project = snapshot['project']
        self._root, self._template = root, None
        self._drafts.clear()
        self._sources.clear()
        self._assets = {k: copy.deepcopy(project['assets'][v]) for k, v in project['bindings'].items() if v in project['assets'] and k in ('logo', 'voice')}
        declaration = next(iter(project['assets'].values()))['declaration']
        self._drafts[project['template']['id']] = {
            'text': {s['id']: project['bindings'][s['id']] for s in ts.load_template(project['template']['id'])['slots'] if s['kind'] == 'text'},
            'media': {k: copy.deepcopy(project['assets'][v]) for k, v in project['bindings'].items() if k.startswith('media')},
            'duration': project['duration_seconds'],
            'declaration': [declaration['source'], declaration['owner'], declaration['license'], declaration['consent'], not declaration['ai_origin']]}
        # _finished releases worker ownership before rebuilding the native form.
        self._loading = True
        self.color.setCurrentIndex(('indigo', 'purple').index(project['brand']['color_id']))
        self._loading = False
        self.select_template(project['template']['id'], confirm=False)
        for key in ('logo', 'voice'):
            self._files[key].setText(self._assets[key]['path'] if key in self._assets else C.EMPTY)
        self._dirty = False
        self.status.setText(C.SAVED)

    def render(self):
        if self._worker:
            return
        try:
            project = copy.deepcopy(self._project())
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        self._invalidate()
        self._render_revision = self._revision
        root = self._root
        def run():
            _project_root(root)
            (root / 'renders').mkdir(exist_ok=True)
            snapshot = ts.save_snapshot(project, root / 'project.json', root / 'assets')
            output = root / 'renders' / (uuid.uuid4().hex + '.mp4')
            result = ts.render_project(project, str(output), asset_root=root / 'assets',
                                       ffmpeg_path=self._ffmpeg_path, ffprobe_path=self._ffprobe_path)
            if result.get('status') != 'ready_for_review' or result.get('plan_sha256') != snapshot['plan_sha256'] or Path(result.get('output', '')).resolve() != output.resolve():
                raise ValueError(C.REVIEW_REQUIRED)
            return dict(result, output_sha256=_digest(output), project=project)
        self._start(run, self._rendered)

    def _rendered(self, result):
        if self._revision != self._render_revision:
            self.status.setText(C.STALE)
            return
        self._preview = result
        self._dirty = False
        self.stack.setCurrentIndex(3)
        self.status.setText(C.PREVIEW_READY)
        if self.player:
            self.player.setSource(QUrl.fromLocalFile(result['output']))
            self.player.play()
            self.review.setEnabled(True)

    def _play(self):
        if self.player:
            if self.player.playbackState() == self.player.PlaybackState.PlayingState:
                self.player.pause()
            else:
                self.player.play()

    def _player_error(self, error, message):
        self.review.setChecked(False)
        self.review.setEnabled(False)
        self.status.setText(C.PLAYER_ERROR.format(error=message))

    def _update_review(self, *args):
        self.export_button.setEnabled(bool(self._preview and self.review.isChecked() and self.review.isEnabled() and not self._worker))

    def export_file(self):
        if self._worker or not self._preview or not self.review.isChecked() or not self.review.isEnabled():
            self.status.setText(C.REVIEW_REQUIRED)
            return
        path, _ = QFileDialog.getSaveFileName(self, C.EXPORT, 'video.mp4', 'MP4 (*.mp4)')
        if not path:
            return
        try:
            project = self._project()
        except (ValueError, OSError) as exc:
            self.status.setText(str(exc))
            return
        preview = copy.deepcopy(self._preview)
        self._start(lambda: export_preview(project, self._root, preview, path, self._sources), lambda output: self.status.setText(C.EXPORTED.format(path=output)))

    def _start(self, function, success):
        if self._worker or self._closing:
            return
        self._result = None
        self._success = success
        self._worker = StudioWorker(function, self)
        self._worker.succeeded.connect(self._received)
        self._worker.failed.connect(self._failed)
        self._worker.finished.connect(self._finished)
        self.controls.setEnabled(False)
        self.progress.show()
        self.status.setText(C.BUSY)
        self._worker.start()

    @Slot(object)
    def _received(self, result):
        self._result = (result,)

    @Slot(str)
    def _failed(self, message):
        self.status.setText(C.ERROR + ': ' + message)

    @Slot()
    def _finished(self):
        worker, self._worker = self._worker, None
        self.controls.setEnabled(True)
        self.progress.hide()
        if self._result is not None and not self._closing:
            try:
                self._success(self._result[0])
            except Exception as exc:
                self.status.setText(C.ERROR + ': ' + str(exc))
        self._success = None
        if worker:
            worker.deleteLater()
        self._update_review()

    def open_guided_script(self):
        if self._worker or self._root is None:
            self.status.setText(C.NO_PROJECT)
            return
        from .guided_script_wizard import GuidedScriptWizard
        if self._guided_wizard is None:
            # Explicit installed paths only; auto model selection never triggers download.
            from autodub.config import Settings
            from autodub.guided_script_asr import GuidedWhisperASR
            from autodub.guided_script_ocr import GuidedOCRAdapter
            settings = Settings.load()
            asr = None
            name = settings.whisper_model.strip()
            if name and name != 'auto':
                snapshots = Path(settings.whisper_model_dir_path()) / ('models--Systran--faster-whisper-' + name) / 'snapshots'
                refs = snapshots.parent / 'refs' / 'main'
                if refs.is_file():
                    revision = refs.read_text(encoding='utf-8').strip()
                    if len(revision) == 40 and all(c in '0123456789abcdef' for c in revision):
                        model = snapshots / revision
                        if model.is_dir():
                            asr = GuidedWhisperASR(settings.whisper_venv_python_path(), model)
            ocr = GuidedOCRAdapter(settings.ocr_venv_python_path()) if settings.ocr_configured() else None
            self._guided_wizard = GuidedScriptWizard(
                self, project_root=self._root, asr_adapter=asr, ocr_adapter=ocr,
                settings_provider=lambda: Settings.load(), base_project_provider=self._script_review_base)
            from PySide6.QtCore import Qt
            self._guided_wizard.setWindowFlag(Qt.WindowType.Window, True)
            self._guided_wizard.handoff_ready.connect(self._apply_script_handoff)
        elif self._guided_wizard.project_root != self._root:
            self.status.setText(C.SCRIPT_BASE_CHANGED)
            return
        self._guided_wizard.show()
        self._guided_wizard.raise_()

    def open_script_review(self):
        if self._worker:
            return
        from .script_review_panel import ScriptReviewPanel
        if self._script_review_panel is None:
            self._script_review_panel = ScriptReviewPanel(
                self, base_project_provider=self._script_review_base)
            from PySide6.QtCore import Qt
            self._script_review_panel.setWindowFlag(Qt.WindowType.Window, True)
            self._script_review_panel.resize(1000, 800)
            self._script_review_panel.handoff_ready.connect(self._apply_script_handoff)
        self._script_review_panel.show()
        self._script_review_panel.raise_()

    def _script_review_base(self):
        if self._worker:
            raise ValueError(C.BUSY)
        project = self._project()
        self._script_base_hash = ts._hash(project)
        return project, self._root / 'assets'

    def _apply_script_handoff(self, result):
        project = result['project']
        manifest = result['mapping_manifest']
        # The panel's worker may finish after the parent project was edited.
        if (self._worker or ts._hash(self._project()) != getattr(self, '_script_base_hash', None)
                or ts._hash(project) != manifest['project_hash']):
            self.status.setText(C.SCRIPT_BASE_CHANGED)
            return
        template = ts.load_template(self._template)
        if project['template']['id'] != self._template:
            self.status.setText(C.SCRIPT_BASE_CHANGED)
            return
        for slot in template['slots']:
            if slot['kind'] == 'text':
                self._texts[slot['id']].setPlainText(project['bindings'][slot['id']])
        self._changed()
        self._script_mapping_manifest = copy.deepcopy(manifest)
        self.stack.setCurrentIndex(1)
        self.status.setText(C.SCRIPT_APPLIED)

    def is_running(self):
        return (self.quick_panel.is_running() or self._worker is not None or bool(self._script_review_panel
                and self._script_review_panel.is_running()) or bool(self._guided_wizard
                and self._guided_wizard.is_running()))

    def defer_close(self):
        if self.is_running():
            self.status.setText(C.WAITING)
            return True
        return False

    @Slot()
    def shutdown(self):
        self._closing = True
        stage = getattr(self, '_smoke_shutdown_stage', lambda _message: None)

        def dispose(name, operation):
            stage(f'shutdown-begin:TemplateStudioPage.{name}')
            operation()
            stage(f'shutdown-end:TemplateStudioPage.{name}')

        dispose('quick_panel.shutdown', self.quick_panel.shutdown)
        if self._script_review_panel:
            dispose('script_review.shutdown', self._script_review_panel.shutdown)
        if self._guided_wizard:
            dispose('guided_wizard.shutdown', self._guided_wizard.shutdown)
        if self.player:
            dispose('player.stop', self.player.stop)
        if self._worker:
            dispose('worker.wait', self._worker.wait)

    def closeEvent(self, event):
        if self.defer_close():
            event.ignore()
        elif self._confirm_switch():
            super().closeEvent(event)
        else:
            event.ignore()
