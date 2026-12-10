"""Native QT3 adapter. Lifecycle is synchronous and exclusively worker-owned.

No render review receipt is restored. Qt playback observations are UI evidence, not a
claim of human acceptance. Catalog root is injectable, independent of profiles.
"""
from __future__ import annotations

import copy
import io
import json
import os
import stat
from pathlib import Path
import tempfile
import time
import uuid
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from fractions import Fraction

from PySide6.QtCore import Qt, QThread, Signal, QUrl, QRectF, QSize, QPoint, QStandardPaths
from PySide6.QtGui import QPixmap, QImage, QPainter, QColor, QPen, QIcon, QValidator
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QStackedWidget, QGridLayout, QListWidget, QListWidgetItem, QLineEdit, QCheckBox, QFormLayout,
    QComboBox, QSpinBox, QDoubleSpinBox, QGroupBox, QFileDialog, QScrollArea, QSizePolicy, QStyle)

from autodub import quick_template as qt, quick_template_project as life
from autodub.utils import bundled_file
from autodub import template_media as tm
from autodub import quick_template_ai as qai, saas_client
from . import tokens as T, quick_template_copy as C

KINDS = {'.png': 'image', '.jpg': 'image', '.jpeg': 'image', '.mp4': 'video', '.wav': 'voice'}


class ViewportWidthScrollArea(QScrollArea):
    """The edit page grows vertically; content cannot widen its viewport."""
    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.widget() is not None:
            self.widget().setFixedWidth(self.viewport().width())


class WrappingLabel(QLabel):
    """Long paths and words may wrap without imposing a horizontal minimum."""
    def __init__(self, *args):
        super().__init__(*args)
        self.setWordWrap(True)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        hint.setWidth(0)
        return hint


class WrappingCheckBox(QCheckBox):
    """Keep declarations readable when their text exceeds the available row."""
    def __init__(self, text):
        super().__init__()
        self.setAccessibleName(text)
        self.label = WrappingLabel(text, self)
        self.label.setWordWrap(True)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.label.setBuddy(self)
        layout = QHBoxLayout(self)
        inset = (self.style().pixelMetric(QStyle.PM_IndicatorWidth)
                 + self.style().pixelMetric(QStyle.PM_CheckBoxLabelSpacing))
        layout.setContentsMargins(inset, 0, 0, 0)
        layout.addWidget(self.label)
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

    def text(self):
        return self.label.text()

    def minimumSizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance('000000'), super().sizeHint().height())

    def sizeHint(self):
        return self.minimumSizeHint()

    def hitButton(self, position):
        return self.rect().contains(position)


class SecondsSpinBox(QSpinBox):
    """Retain the integer-frame API; display/edit seconds at CFR30."""
    def __init__(self):
        super().__init__()
        self.setSuffix(' giây')
        self.setKeyboardTracking(False)

    def sizeHint(self):
        # QSpinBox estimates width from the integer range, although our text is
        # fractional seconds. Keep a useful editor width independent of that
        # range; the line editor scrolls longer values without losing precision.
        hint = super().sizeHint()
        hint.setWidth(self.fontMetrics().horizontalAdvance('0000.000000 giây')
                      + hint.height() * 2)
        return hint

    def minimumSizeHint(self):
        return self.sizeHint()

    def textFromValue(self, frames):
        return f'{frames / 30:.6f}'.rstrip('0').rstrip('.') or '0'

    def valueFromText(self, text):
        try:
            seconds = Decimal(text.replace(self.suffix(), '').strip().replace(',', '.'))
            if not seconds.is_finite():
                return self.value()
            if seconds <= 0:
                return self.minimum()
            if seconds >= Decimal(self.maximum()) / 30:
                return self.maximum()
            frames = int((seconds * 30).to_integral_value(rounding=ROUND_HALF_UP))
            return max(self.minimum(), min(self.maximum(), frames))
        except (InvalidOperation, ValueError, OverflowError):
            return self.value()

    def validate(self, text, position):
        raw = text.replace(self.suffix(), '').strip().replace(',', '.')
        if raw in ('', '.') or text == self.specialValueText():
            return QValidator.Intermediate, text, position
        try:
            seconds = Decimal(raw)
            valid = seconds.is_finite() and 0 <= seconds <= Decimal(self.maximum()) / 30
        except InvalidOperation:
            valid = False
        return (QValidator.Acceptable if valid else QValidator.Invalid), text, position


class FitComboBox(QComboBox):
    """Human labels, with the previous contain/cover programmatic API."""
    def __init__(self):
        super().__init__()
        self.addItem(C.FIT_CONTAIN, 'contain')
        self.addItem(C.FIT_COVER, 'cover')

    def currentText(self):
        return self.currentData()

    def setCurrentText(self, text):
        index = self.findData(text)
        if index >= 0:
            self.setCurrentIndex(index)
        else:
            super().setCurrentText(text)


def crop_window(width, height, fit, focal_x=.5, focal_y=.5):
    """Static cover geometry: crop offset = available excess * focal."""
    if fit != 'cover':
        return QRectF(0, 0, width, height)
    w, h = min(width, height * 9 / 16), min(height, width * 16 / 9)
    return QRectF((width-w)*focal_x, (height-h)*focal_y, w, h)


class SourceImagePreview(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.fit, self.fx, self.fy = 'contain', .5, .5
        self.setMinimumHeight(220)
        self.setAccessibleName(C.SOURCE_PREVIEW)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(T.BG_VIDEO))
        if self.image.isNull():
            return
        size = self.image.size().scaled(self.size() - QSize(16, 16), Qt.KeepAspectRatio)
        target = QRectF((self.width()-size.width())/2, (self.height()-size.height())/2, size.width(), size.height())
        painter.drawImage(target, self.image)
        region = crop_window(target.width(), target.height(), self.fit, self.fx, self.fy)
        region.translate(target.topLeft())
        painter.setPen(QPen(QColor(T.WARNING), 3, Qt.DashLine))
        painter.drawRect(region)
        if self.fit == 'cover':
            center = region.center()
            painter.drawLine(center.toPoint() - QPoint(7, 0), center.toPoint() + QPoint(7, 0))
            painter.drawLine(center.toPoint() - QPoint(0, 7), center.toPoint() + QPoint(0, 7))


def read_source_image(path):
    """Bounded immutable snapshot; pixel decode runs in a timed subprocess."""
    from PIL import Image
    path = Path(path)
    if path.suffix.lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValueError('PNG/JPEG only')
    descriptor = os.open(path, os.O_RDONLY | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(descriptor, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 32 * 1024 * 1024:
            raise ValueError('chỉ xem tệp ảnh thường tối đa 32 MiB')
        raw = stream.read(32 * 1024 * 1024 + 1)
    if len(raw) > 32 * 1024 * 1024:
        raise ValueError('ảnh vượt giới hạn xem trước 32 MiB')
    with Image.open(io.BytesIO(raw)) as header:
        width, height = header.size
        if header.format not in ('PNG', 'JPEG') or min(width, height) < 1 or width * height > 24000000 or getattr(header, 'n_frames', 1) != 1:
            raise ValueError('chỉ xem ảnh PNG/JPEG tĩnh tối đa 24 triệu điểm ảnh')
    budget = tm.Budget(10, 8)
    with tempfile.TemporaryDirectory(prefix='voxdub-source-preview-') as folder:
        source = Path(folder) / ('source' + path.suffix.lower())
        source.write_bytes(raw)
        data = budget.run([tm.tool_path('ffmpeg'), '-v', 'error', '-nostdin', '-threads', '1',
            '-protocol_whitelist', 'file,pipe', '-f', 'image2', '-pattern_type', 'none',
            '-i', str(source), '-frames:v', '1',
            '-vf', 'scale=480:480:force_original_aspect_ratio=decrease',
            '-threads', '1', '-f', 'image2pipe', '-vcodec', 'png', 'pipe:1'])
    image = QImage.fromData(data, 'PNG')
    if image.isNull():
        raise ValueError('không giải mã được ảnh')
    return image, width, height


def preferred_catalog():
    for name in ('contrast-v4', 'text-safe-v3', 'polished-v2'):
        root = Path(bundled_file('templates', 'quick', 'demos', name))
        if (root / 'catalog.json').is_file() and all(
                all((root / profile / file).is_file() for file in ('manifest.json', 'candidate.mp4', 'thumbnail.png'))
                for profile in qt.PROFILE_HASHES):
            return root
    return Path(bundled_file('templates', 'quick', 'demos', 'candidates'))


class MediaList(QListWidget):
    move_requested = Signal(int)
    remove_requested = Signal()

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.AltModifier and event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.move_requested.emit(-1 if event.key() == Qt.Key_Up else 1)
            event.accept()
        elif event.key() == Qt.Key_Delete:
            self.remove_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)


class QuickWorker(QThread):
    """Only one bounded synchronous operation may own the lifecycle at a time."""
    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function
        self.value = None
        self.error = None

    def run(self):
        try:
            self.value = self.function()
        except Exception as exc:
            self.error = exc


@life._bounded
def read_catalog(root):
    result = []
    for profile in qt.PROFILE_HASHES:
        folder = Path(root) / profile
        try:
            manifest = life._json(folder / 'manifest.json')
            if manifest['profile'] != dict(id=profile, version=1, sha256=qt.PROFILE_HASHES[profile]):
                raise ValueError('Demo profile mismatch')
            for name in ('candidate.mp4', 'thumbnail.png'):
                digest = life._transfer(folder / name)
                if digest['sha256'] != manifest['files'][name]:
                    raise ValueError('Demo hash mismatch')
            result.append((profile, folder, manifest, None))
        except Exception as exc:
            result.append((profile, folder, None, C.error(exc)))
    return result


@life._bounded
def create_session(model):
    entries = model['items'] + ([model['wav']] if model['wav'] else [])
    if not 1 <= len(model['items']) <= 8:
        raise ValueError(C.LIMIT)
    paths = [Path(e['path']).absolute() for e in entries]
    # Explicit selections may span Windows drives. Keep containment confined
    # to verified copies under one canonical app-owned staging root.
    root = Path(tempfile.mkdtemp(prefix='voxdub-quick-import-')).resolve(strict=True)
    identity = life._directory_stamp(root)
    owned = []
    session = None
    try:
        sources = [life._path(path) for path in paths]
        life._reserve(root, sum(life._regular(path).st_size for path in sources))
        assets, media, edits = {}, [], {}
        for index, (entry, path) in enumerate(zip(entries, sources)):
            key = f'asset{index}'
            kind = KINDS.get(path.suffix.lower())
            if not kind or (index < len(model['items']) and kind == 'voice'):
                raise ValueError(C.LIMIT)
            d = entry['declaration']
            if not d.get('consent') or d.get('ai_origin') or any(not d.get(k, '').strip() for k in ('source', 'owner', 'license')):
                raise ValueError(f'{C.DECLARATION} · Tệp {index + 1}: {path.name}')
            name = key + path.suffix.lower()
            life._same_directory(root, identity)
            binding = life._transfer(path, root / name,
                                     on_create=lambda target: life._register(target, owned))
            assets[key] = dict(path=name, kind=kind,
                               declaration=entry['declaration'], **binding)
            if index < len(model['items']):
                media.append(key)
                edits[key] = entry['edit']
        p = dict(schema_version='voxdub.quick-project.v1', revision=model['revision'],
                 profile=dict(id=model['profile'], version=1, sha256=qt.PROFILE_HASHES[model['profile']]),
                 assets=assets, media=media, edits=edits, text=model['text'], brand={},
                 audio=dict(mode='wav', asset=f'asset{len(entries)-1}') if model['wav'] else dict(mode='none'))
        session = life.QuickTemplateProject.create(p, asset_root=root)
        # Retain original selections for lifecycle export alias protection.
        session._sources.extend(sources)
    finally:
        try:
            life._same_directory(root, identity)
            life._remove_registered(owned)
            root.rmdir()
        except BaseException:
            if session is not None:
                session.cleanup()
            raise
    return session


class QuickTemplatePanel(QWidget):
    def __init__(self, parent=None, *, catalog_root=None):
        super().__init__(parent)
        if catalog_root is None:
            catalog_root = preferred_catalog()
        self.catalog_root = Path(catalog_root)
        self._worker = None
        self._ai_worker = None
        self._ai = None
        self._ai_project = None
        self._ai_revision = None
        self._ai_generation = 0
        self._ai_checks = []
        self._image_worker = None
        self._image_pending = None
        self._image_generation = 0
        self._thumbnails = {}
        self._image_attempted = set()
        self._session = None
        self._closing = False
        self._revision = 0
        self._receipt = None
        self._reviewed = False
        self._binding = None
        self._started = None
        self._last_position = 0
        self._observed = 0
        self._play_error = False
        self._frames = 0
        self._loading = False
        self._editing_item = None
        self._cards = []
        self._nav = []
        self.items = []
        self.wav = None
        self.profile = 'product-clean'
        self.player = None
        self.setAcceptDrops(True)
        self._build()
        self._ai_restore()
        self._run(lambda: read_catalog(self.catalog_root), self._catalog_ready)

    def _button(self, text, callback, layout):
        b = QPushButton(text)
        b.clicked.connect(callback)
        layout.addWidget(b)
        return b

    def _build(self):
        self.setStyleSheet(f'''QWidget {{color:{T.TEXT_PRIMARY}; background:{T.BG_PANEL}; font-size:{T.FS_BODY}px;}}
            QPushButton, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{padding:{T.SP_2}px; border:1px solid {T.BORDER_DEFAULT}; border-radius:{T.RADIUS_SM}px;}}
            QPushButton:focus, QLineEdit:focus, QListWidget:focus {{border:2px solid {T.PRIMARY};}}
            QPushButton:disabled {{color:{T.TEXT_SECONDARY};}}
            QLabel#quickTitle {{font-size:{T.FS_PAGE_TITLE}px;}}
            QPushButton:checked, QPushButton#quickPrimary {{background:{T.PRIMARY_DARK}; color:{T.TEXT_ON_ACCENT};}}
            QPushButton#quickPrimary:disabled {{background:{T.PRIMARY_DISABLED_BG}; color:{T.TEXT_SECONDARY};}}''')
        outer = QVBoxLayout(self)
        title = WrappingLabel(C.TITLE); title.setObjectName('quickTitle')
        outer.addWidget(title)
        outer.addWidget(WrappingLabel(C.STATUS))
        nav = QHBoxLayout()
        outer.addLayout(nav)
        self.stack = QStackedWidget()
        for i, label in enumerate(C.STEPS):
            button = self._button(label, lambda checked=False, n=i: self.stack.setCurrentIndex(n), nav)
            button.setCheckable(True)
            self._nav.append(button)
            page = QWidget()
            layout = QVBoxLayout(page)
            scroll = ViewportWidthScrollArea() if i == 1 else QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(page)
            self.stack.addWidget(scroll)
            setattr(self, f'page{i}', layout)
        self.stack.currentChanged.connect(self._step_changed)
        self._step_changed(0)
        outer.addWidget(self.stack)
        self.status = WrappingLabel(C.EMPTY)
        self.status.setWordWrap(True)
        outer.addWidget(self.status)
        self.gallery = QGridLayout()
        self.gallery.setSpacing(T.SP_4)
        self.page0.addLayout(self.gallery)
        self.page0.addStretch()
        self.selected_label = WrappingLabel()
        self.page1.addWidget(self.selected_label)
        hint = WrappingLabel(C.EMPTY); hint.setWordWrap(True)
        self.page1.addWidget(hint)
        self._button(C.ACTIONS['add'], self.pick_media, self.page1)
        self.files = MediaList()
        self.files.move_requested.connect(self.move)
        self.files.remove_requested.connect(self.remove_item)
        self.files.setMaximumHeight(180)
        self.files.setIconSize(QSize(64, 64))
        self.files.setAccessibleName('Danh sách tệp theo thứ tự dựng')
        self.files.currentRowChanged.connect(self._select_item)
        self.page1.addWidget(self.files)
        row = QHBoxLayout()
        self.page1.addLayout(row)
        self._button(C.ACTIONS['up'], lambda: self.move(-1), row)
        self._button(C.ACTIONS['down'], lambda: self.move(1), row)
        self._button(C.ACTIONS['remove'], self.remove_item, row)
        self._button(C.ACTIONS['replace'], self.replace_item, row)
        self.scene_label = WrappingLabel(C.IMAGE_EMPTY)
        self.page1.addWidget(self.scene_label)
        self.source_preview = SourceImagePreview()
        self.page1.addWidget(self.source_preview)
        self.source_preview_note = WrappingLabel(C.SOURCE_PREVIEW)
        self.source_preview_note.setWordWrap(True)
        self.page1.addWidget(self.source_preview_note)
        warning = WrappingLabel(C.EMBEDDED_TEXT); warning.setWordWrap(True)
        self.page1.addWidget(warning)
        form = QFormLayout()
        self.page1.addLayout(form)
        self.headline = QLineEdit(); self.headline.setMaxLength(80)
        self.cta = QLineEdit(); self.cta.setMaxLength(120)
        form.addRow('Tiêu đề (tùy chọn)', self.headline)
        form.addRow('Lời kêu gọi (tùy chọn)', self.cta)
        self.headline.textChanged.connect(self.invalidate)
        self.cta.textChanged.connect(self.invalidate)
        rights = QGroupBox()
        rf = QFormLayout(rights)
        rf.addRow(WrappingLabel('Khai báo cho tệp đang chọn · có thể dùng lại cho tệp mới'))
        self.source, self.owner, self.license = QLineEdit(), QLineEdit(), QLineEdit()
        self.consent, self.ai_origin = WrappingCheckBox(C.RIGHTS), WrappingCheckBox('Tệp có nguồn gốc AI (chưa hỗ trợ)')
        for label, w in [('Nguồn', self.source), ('Chủ sở hữu', self.owner), ('Quyền sử dụng', self.license), ('', self.consent), ('', self.ai_origin)]:
            rf.addRow(label, w)
            (w.textChanged if isinstance(w, QLineEdit) else w.toggled).connect(self._declaration_changed)
        self.page1.addWidget(rights)
        self.copy_consent = WrappingCheckBox(C.COPY)
        self.copy_consent.toggled.connect(self.invalidate)
        self.page1.addWidget(self.copy_consent)
        advanced = QGroupBox('Nâng cao · chỉnh tệp đang chọn')
        advanced.setCheckable(True); advanced.setChecked(False)
        advanced_layout = QVBoxLayout(advanced)
        advanced_content = QWidget()
        advanced_layout.addWidget(advanced_content)
        af = QFormLayout(advanced_content)
        # Stack labels above fields: WrapLongRows can retain two columns on
        # Windows when field/label minimum hints make the page itself wider.
        # No fixed pixel breakpoint or reduced font is needed for this form.
        for responsive_form in (form, rf, af):
            responsive_form.setRowWrapPolicy(QFormLayout.WrapAllRows)
            responsive_form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        advanced_content.setVisible(False)
        advanced.toggled.connect(advanced_content.setVisible)
        self.advanced = advanced
        self.duration, self.trim = SecondsSpinBox(), SecondsSpinBox()
        self.duration.setRange(0, 1800); self.duration.setSpecialValueText('Tự động')
        self.trim.setRange(0, 100000000)
        self.fit = FitComboBox()
        self.fx, self.fy = QDoubleSpinBox(), QDoubleSpinBox()
        for w in (self.fx, self.fy):
            w.setRange(0, 1); w.setSingleStep(.05); w.setValue(.5)
        for label, w in [(C.DURATION, self.duration), (C.TRIM, self.trim), ('Khung hình', self.fit), ('Tâm ngang (cover)', self.fx), ('Tâm dọc (cover)', self.fy)]:
            af.addRow(label, w)
            (w.currentIndexChanged if w is self.fit else w.valueChanged).connect(self._edit_changed)
        self.timing_label = WrappingLabel(); self.timing_label.setWordWrap(True)
        af.addRow(self.timing_label)
        self._button(C.ACTIONS['wav'], self.pick_wav, af)
        self._button(C.ACTIONS['clear_wav'], self.clear_wav, af)
        self.wav_label = WrappingLabel('Không có WAV · âm thanh gốc tắt')
        af.addRow(self.wav_label)
        # Labels may later contain Unicode paths, validation or timing details.
        # Their longest word must never set the scroll area's minimum width.
        for label in self.stack.widget(1).widget().findChildren(QLabel):
            label.setWordWrap(True)
            label.setMinimumWidth(0)
            label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.page1.addWidget(advanced)
        group = QGroupBox(C.AI_TITLE)
        ai_layout = QVBoxLayout(group)
        ai_layout.addWidget(WrappingLabel(C.AI_SCOPE))
        self.ai_text = WrappingCheckBox(C.AI_TEXT)
        self.ai_order = WrappingCheckBox(C.AI_ORDER)
        for widget in (self.ai_text, self.ai_order):
            ai_layout.addWidget(widget)
            widget.toggled.connect(self._ai_invalidate)
        self.ai_quote = self._button(C.AI_QUOTE, self._ai_quote_request, ai_layout)
        self.ai_status = WrappingLabel(C.AI_IDLE)
        ai_layout.addWidget(self.ai_status)
        self.ai_accept = WrappingCheckBox(C.AI_ACCEPT)
        ai_layout.addWidget(self.ai_accept)
        self.ai_send = self._button(C.AI_SEND, self._ai_execute, ai_layout)
        self.ai_lookup = self._button(C.AI_LOOKUP, self._ai_status_request, ai_layout)
        self.ai_diffs = QVBoxLayout()
        ai_layout.addLayout(self.ai_diffs)
        self.ai_apply = self._button(C.AI_APPLY, self._ai_apply_selected, ai_layout)
        self._button(C.AI_REJECT, self._ai_reject, ai_layout)
        self.page1.addWidget(group)
        self.render_button = self._button(C.ACTIONS['render'], self.render_preview, self.page1)
        self.render_button.setObjectName('quickPrimary')
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget(); self.video.setMinimumHeight(240)
            self.player = QMediaPlayer(self)
            if not self.player.isAvailable():
                self.player.deleteLater()
                self.player = None
                raise RuntimeError('QtMultimedia unavailable')
            self.audio_output = QAudioOutput(self)
            self.player.setAudioOutput(self.audio_output); self.player.setVideoOutput(self.video)
            self.video.videoSink().videoFrameChanged.connect(self._frame)
            self.player.positionChanged.connect(self._position)
            self.player.mediaStatusChanged.connect(self._media_status)
            self.player.errorOccurred.connect(self._playback_error)
            self.page2.addWidget(self.video)
        except (ImportError, RuntimeError):
            self.page2.addWidget(WrappingLabel(C.PLAYER))
        self.play_button = self._button(C.ACTIONS['play'], self.play, self.page2)
        self.play_button.setEnabled(False)
        self.review_button = self._button(C.ACTIONS['review'], self.review, self.page2)
        self.export_button = self._button(C.ACTIONS['export'], self.export_video, self.page2)
        self.review_button.setEnabled(False); self.export_button.setEnabled(False)
        self._button(C.ACTIONS['edit'], lambda: self.stack.setCurrentIndex(1), self.page2)
        row = QHBoxLayout(); outer.addLayout(row)
        self.save_button = self._button(C.ACTIONS['save'], self.save_as, row)
        self.load_button = self._button(C.ACTIONS['load'], self.load, row)
        self._update_summary()
        self._update_timing()

    def _ai_path(self):
        location = QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation)
        if not location or not Path(location).is_absolute():
            raise ValueError('Private application data directory unavailable')
        return Path(location) / 'quick-ai' / 'latest.json'

    def _ai_safe_path(self):
        path = self._ai_path().absolute()
        # Never follow a redirected recovery directory or replace a linked file.
        if any(part.is_symlink() for part in (path, *path.parents)):
            raise ValueError('Linked AI recovery path')
        if path.exists() and not stat.S_ISREG(path.stat().st_mode):
            raise ValueError('Invalid AI recovery file')
        return path

    def _ai_save(self):
        # One bounded metadata record, never a token, project, path or media bytes.
        raw = json.dumps(self._ai, ensure_ascii=False, allow_nan=False).encode('utf-8')
        if len(raw) > 65536:
            raise ValueError('AI metadata limit')
        path = self._ai_safe_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(path.parent, 0o700)
        fd, name = tempfile.mkstemp(dir=path.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw); stream.flush(); os.fsync(stream.fileno())
            os.replace(name, path)
        finally:
            if os.path.exists(name): os.unlink(name)

    def _ai_restore(self):
        try:
            path = self._ai_safe_path()
            with path.open('rb') as stream:
                raw = stream.read(65537)
            if len(raw) > 65536: return
            value = json.loads(raw)
            if set(value) != {'request', 'quote', 'consent', 'receipt'}: return
            qai._quote(value['request'], value['quote'], check_expiry=False)
            qai._consent(value['quote'], value['consent'])
            self._ai = value
            self._ai_revision = None
            self._ai_project = None
            self._ai_clear_diffs()
            self.ai_accept.setChecked(False)
            # Restored evidence is status-only, never permission to execute/apply.
            self.ai_status.setText(C.AI_STATES['usage_unknown'])
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def _ai_clear_diffs(self):
        self._ai_checks = []
        while self.ai_diffs.count():
            widget = self.ai_diffs.takeAt(0).widget()
            if widget: widget.deleteLater()

    def _ai_invalidate(self, *args):
        self._ai_generation += 1
        self._ai_revision = None
        self.ai_accept.setChecked(False)
        self._ai_clear_diffs()
        notice = C.AI_STALE
        if self._ai and self._ai.get('consent'):
            status = (self._ai.get('receipt') or {}).get('status', 'usage_unknown')
            if status in ('usage_unknown', 'reserved'):
                notice += '\n' + C.AI_STATES[status].format(price=self._ai['quote']['priceVox'])
        self.ai_status.setText(notice)

    def _ai_run(self, function, callback):
        if self._closing or self._ai_worker or self.is_running(): return
        self.ai_status.setText(C.AI_BUSY)
        worker = QuickWorker(function, self)
        self._ai_worker = worker
        def done():
            self._ai_worker = None
            if not self._closing:
                if worker.error:
                    self.ai_status.setText(C.AI_STATES['usage_unknown'] if self._ai and self._ai.get('consent') else C.AI_UNAVAILABLE)
                else:
                    try:
                        callback(worker.value)
                    except (ValueError, TypeError, KeyError):
                        self._ai_clear_diffs()
                        self.ai_status.setText(C.AI_STATES['usage_unknown'] if self._ai and self._ai.get('consent') else C.AI_UNAVAILABLE)
            worker.deleteLater()
        worker.finished.connect(done)
        worker.start()

    def _ai_quote_request(self):
        if self._ai_worker or self.is_running() or self._closing: return
        if self._ai and self._ai.get('consent'):
            status = (self._ai.get('receipt') or {}).get('status', 'usage_unknown')
            if status in ('usage_unknown', 'reserved'):
                self.ai_status.setText(C.AI_STATES[status].format(price=self._ai['quote']['priceVox']))
                return
        kinds = [kind for kind, widget in [('text', self.ai_text), ('order', self.ai_order)] if widget.isChecked()]
        identity = saas_client.get_client().device.get('fingerprint') if saas_client.is_configured() else None
        if not identity or not kinds or not self.copy_consent.isChecked():
            self.ai_status.setText(C.AI_UNAVAILABLE); return
        self._ai_invalidate()
        revision, model = self._revision, self.model()
        generation = self._ai_generation
        # Preparing verified local assets uses the normal exclusive lifecycle worker.
        def prepare():
            project = self._prepare(model).project
            request = qai.build_request(project, user_id=identity, kinds=kinds)
            return project, request
        def prepared(value):
            project, request = value
            def quoted(quote):
                if revision != self._revision or generation != self._ai_generation: return
                self._ai_project = project
                self._ai_revision = revision
                self._ai = dict(request=request, quote=quote, consent=None, receipt=None)
                self.ai_accept.setChecked(False)
                try: self._ai_save()
                except (OSError, ValueError):
                    self._ai_revision = None
                    self.ai_status.setText(C.AI_STORAGE); return
                self.ai_status.setText(C.AI_PRICE.format(price=quote['priceVox'], cap=quote['maxChargeVox'], expiry=quote['expiresAt']))
            self._ai_run(lambda: qai.request_quick_quote(project, request), quoted)
        self._run(prepare, prepared)

    def _ai_execute(self):
        if self._ai_worker or self.is_running() or not self._ai or self._ai['consent'] is not None: return
        if self._ai_revision != self._revision or not self.ai_accept.isChecked(): return
        try:
            qai._quote(self._ai['request'], self._ai['quote'])
            qai._bound(self._session.project, self._ai['request'])
        except (ValueError, TypeError, KeyError):
            self._ai_invalidate(); return
        try:
            self._ai['consent'] = dict(consentId=uuid.uuid4().hex, jobId=uuid.uuid4().hex,
                quote_sha256=qai.digest(self._ai['quote']), accepted=True)
            # Save BEFORE sending: crash recovery can only look up this job.
            self._ai_save()
        except Exception:  # Consent persistence failure is shown as AI_STORAGE; never dispatch without its durable record.
            self._ai_revision = None
            self.ai_status.setText(C.AI_STORAGE); return
        evidence = copy.deepcopy(self._ai)
        project = copy.deepcopy(self._ai_project)
        self._ai_run(lambda: qai.suggest_quick_changes(project, evidence['request'], evidence['consent'], quote=evidence['quote']), self._ai_received)

    def _ai_received(self, receipt):
        self._ai['receipt'] = receipt
        try: self._ai_save()
        except (OSError, ValueError):
            self.ai_status.setText(C.AI_RECEIPT_STORAGE); return
        status = receipt['status']
        self.ai_status.setText(C.AI_STATES.get(status, C.AI_STATES['usage_unknown']).format(price=self._ai['quote']['priceVox']))
        self._ai_clear_diffs()
        if status != 'completed': return
        if self._ai_revision != self._revision:
            self.ai_status.setText(self.ai_status.text() + '\n' + C.AI_STATUS_ONLY)
            return
        checked = qai.validate_response(self._session.project, self._ai['request'], receipt['response'])
        for item in checked['suggestions']:
            patch = item['patch']
            label = C.AI_DIFF.format(kind=C.AI_TEXT if item['kind'] == 'text' else C.AI_ORDER,
                target=patch.get('field', ''), before=patch['before'], after=patch['after'])
            widget = WrappingCheckBox(label)
            widget.label.setTextFormat(Qt.PlainText)
            self.ai_diffs.addWidget(widget)
            self._ai_checks.append((item['id'], widget))

    def _ai_status_request(self):
        if not self._ai or not self._ai['consent']: return
        if not saas_client.is_configured() or saas_client.get_client().device.get('fingerprint') != self._ai['request']['user_id']:
            self.ai_status.setText(C.AI_UNAVAILABLE); return
        evidence = copy.deepcopy(self._ai)
        project = copy.deepcopy(self._ai_project)
        def lookup():
            if project is not None:
                return qai.lookup_quick_status(project, evidence['request'], evidence['quote'], evidence['consent'])
            result = qai._quick_call('quick-suggestion-status', dict(jobId=evidence['consent']['jobId']))
            # Validate bindings and money even without a restored draft. Completed
            # proposals require the actual matching project before review/apply.
            if result.get('status') == 'completed':
                response = result['response']
                if result['creditCharged'] != evidence['quote']['priceVox'] or type(result['creditCharged']) is not int:
                    raise ValueError('charge')
                for key in ('base_revision', 'base_project_sha256', 'input_sha256'):
                    if response[key] != evidence['request'][key]: raise ValueError('binding')
                if response['creditCharged'] != result['creditCharged'] or response['usage_status'] != 'completed': raise ValueError('usage')
                probe = copy.deepcopy(result)
                probe.update(status='reserved', usage_status='not_sent', creditCharged=None, response=None)
                qai._receipt(None, evidence['request'], evidence['quote'], evidence['consent'], probe)
                return result
            return qai._receipt(None, evidence['request'], evidence['quote'], evidence['consent'], result)
        self._ai_run(lookup, self._ai_received)

    def _ai_reject(self):
        self._ai_clear_diffs()
        self._ai_revision = None
        self.ai_accept.setChecked(False)

    def _ai_apply_selected(self):
        if self._ai_worker or self.is_running() or self._ai_revision != self._revision or not self._ai: return
        ids = [key for key, widget in self._ai_checks if widget.isChecked()]
        if not ids: self._ai_reject(); return
        evidence = copy.deepcopy(self._ai)
        def apply():
            project = self._session.project
            result = qai.apply_quick_suggestions(project, evidence['request'], evidence['receipt']['response'], ids,
                project['revision'], asset_root=self._session.asset_root)
            if result.changed: self._session.edit(result.project)
            return result.changed, self._session.project, str(self._session.asset_root)
        def applied(value):
            changed, project, root = value
            if changed:
                self.invalidate()
                self._loaded((project, root))
        self._run(apply, applied)

    def _step_changed(self, step):
        # Commit an in-progress seconds entry before leaving the edit page.
        if hasattr(self, 'duration'):
            self.duration.interpretText()
            self.trim.interpretText()
        for i, button in enumerate(self._nav):
            button.setChecked(i == step)

    def _update_summary(self):
        self.selected_label.setText(f"{C.PROFILES[self.profile][0]} · {len(self.items)}/8 tệp")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_cards()

    def _layout_cards(self):
        cols = 3 if self.width() >= 960 else 1
        for i, card in enumerate(self._cards):
            self.gallery.addWidget(card, i // cols, i % cols)

    def _run(self, function, callback):
        if self._closing or self.is_running():
            return False
        self.status.setText(C.BUSY)
        self.stack.setEnabled(False)
        self.save_button.setEnabled(False); self.load_button.setEnabled(False)
        worker = QuickWorker(function, self)
        self._worker = worker
        revision = self._revision
        def done():
            self._worker = None
            if self._closing:
                return
            for entry in self.items + ([self.wav] if self.wav else []):
                entry['path'] = getattr(self, '_relocations', {}).get(entry['path'], entry['path'])
            self._relocations = {}
            self.stack.setEnabled(True)
            self.save_button.setEnabled(True); self.load_button.setEnabled(True)
            if worker.error:
                self.status.setText(C.error(worker.error))
            elif revision == self._revision:
                callback(worker.value)
            else:
                self.status.setText(C.STALE)
            worker.deleteLater()
        worker.finished.connect(done)
        worker.start()
        return True

    def _catalog_ready(self, entries):
        for profile, folder, manifest, error in entries:
            card = QGroupBox(C.PROFILES[profile][0])
            card.setMinimumWidth(T.CARD_MIN_W)
            layout = QVBoxLayout(card)
            if manifest:
                poster = WrappingLabel()
                poster.setAlignment(Qt.AlignCenter)
                poster.setPixmap(QPixmap(str(folder / 'thumbnail.png')).scaled(300, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                layout.addWidget(poster)
                details = WrappingLabel(f"{C.PROFILES[profile][1]}\n{manifest['duration_s']:g} giây · {C.DEMO_AUDIO}\n{C.PENDING}")
                details.setWordWrap(True)
                layout.addWidget(details)
                self._button(C.ACTIONS['demo'], lambda checked=False, p=folder: self.play_demo(p), layout)
            else:
                label = WrappingLabel(error); label.setWordWrap(True); layout.addWidget(label)
            button = self._button(C.ACTIONS['use'], lambda checked=False, p=profile: self.select_profile(p), layout)
            button.setObjectName('quickPrimary')
            self._cards.append(card)
        self._layout_cards()
        self.status.setText(C.EMPTY)

    def select_profile(self, profile):
        self.profile = profile
        self._update_summary()
        self.invalidate()
        self.stack.setCurrentIndex(1)

    def play_demo(self, folder):
        self.invalidate()
        def verified(value):
            if not self.player:
                self.status.setText(C.PLAYER); return
            self.player.setSource(QUrl.fromLocalFile(str(folder / 'candidate.mp4')))
            self.stack.setCurrentIndex(2)
            self.player.play()
            self.status.setText(C.PENDING)
        self._run(lambda: read_catalog(folder.parent), lambda entries: verified(entries) if any(p == folder.name and m for p, f, m, e in entries) else self.status.setText(C.error('Demo hash mismatch')))

    def invalidate(self, *args):
        if self._loading:
            return
        self._revision += 1
        self._ai_invalidate()
        self._receipt = None; self._binding = None; self._reviewed = False
        self._started = None; self._observed = 0; self._last_position = 0; self._play_error = False
        self.review_button.setEnabled(False); self.export_button.setEnabled(False); self.play_button.setEnabled(False)
        if self.player:
            self.player.stop(); self.player.setSource(QUrl())
        self.status.setText(C.STALE)

    def declaration(self):
        return dict(source=self.source.text().strip(), owner=self.owner.text().strip(),
                    license=self.license.text().strip(), consent=self.consent.isChecked(), ai_origin=self.ai_origin.isChecked())

    def _declaration_changed(self, *args):
        if self._loading:
            return
        if any(item is self._editing_item for item in self.items):
            self._editing_item['declaration'] = self.declaration()
        self.invalidate()

    def _update_timing(self):
        def exact(widget):
            frames = widget.value()
            return f'{Fraction(frames, 30)} giây = {frames} khung'
        duration = exact(self.duration) if self.duration.value() else 'Tự động'
        self.timing_label.setText(f'{C.TIMING}\nThời lượng: {duration} · Bắt đầu: {exact(self.trim)}')

    def _update_crop(self):
        self.source_preview.fit = self.fit.currentText()
        self.source_preview.fx, self.source_preview.fy = self.fx.value(), self.fy.value()
        self.fx.setEnabled(self.fit.currentText() == 'cover')
        self.fy.setEnabled(self.fit.currentText() == 'cover')
        self.source_preview.update()

    def _request_image(self, path):
        # At most one decoder and one latest pending selection. Never queue a
        # thread for every keypress; stale completions cannot paint a new row.
        self._image_pending = None
        if self._closing:
            return
        if Path(path).suffix.lower() == '.mp4':
            self.source_preview_note.setText(C.VIDEO_PREVIEW)
            return
        self.source_preview_note.setText(C.IMAGE_LOADING)
        self._image_pending = (self._image_generation, path)
        self._start_image()

    def _start_image(self):
        if self._closing or self._image_worker:
            return
        if not self._image_pending:
            # Fill scene thumbnails serially, with selected requests taking
            # priority. Videos deliberately never receive a fabricated frame.
            path = next((item['path'] for item in self.items
                         if Path(item['path']).suffix.lower() != '.mp4'
                         and item['path'] not in self._image_attempted), None)
            if path is None:
                return
            self._image_pending = (None, path)
        generation, path = self._image_pending
        self._image_pending = None
        self._image_attempted.add(path)
        worker = QuickWorker(lambda: read_source_image(path), self)
        self._image_worker = worker
        def done():
            self._image_worker = None
            if not self._closing:
                row = self.files.currentRow()
                current = 0 <= row < len(self.items) and self.items[row]['path'] == path
                if not worker.error and any(item['path'] == path for item in self.items):
                    image, width, height = worker.value
                    icon = QIcon(QPixmap.fromImage(image).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                    self._thumbnails[path] = icon
                    for index, item in enumerate(self.items):
                        if item['path'] == path:
                            self.files.item(index).setIcon(icon)
                if generation == self._image_generation and current:
                    if worker.error:
                        self.source_preview_note.setText(C.IMAGE_ERROR.format(reason=str(worker.error)))
                    else:
                        image, width, height = worker.value
                        self.source_preview.image = image
                        self.source_preview.update()
                        self.source_preview_note.setText(f'{C.SOURCE_PREVIEW}\n{width} × {height}')
                self._start_image()
            worker.deleteLater()
        worker.finished.connect(done)
        worker.start()

    def _edit_changed(self, *args):
        if self._loading:
            return
        if any(item is self._editing_item for item in self.items):
            edit = copy.deepcopy(self._editing_item['edit'])
            edit.update(fit=self.fit.currentText())
            edit.pop('duration_frames', None); edit.pop('trim_in_frames', None)
            if self.duration.value(): edit['duration_frames'] = self.duration.value()
            if self.trim.value(): edit['trim_in_frames'] = self.trim.value()
            if edit['fit'] == 'cover':
                edit.update(focal_x=self.fx.value(), focal_y=self.fy.value())
            else:
                edit.pop('focal_x', None); edit.pop('focal_y', None)
            self._editing_item['edit'] = edit
        self._update_timing()
        self._update_crop()
        self.invalidate()

    def _select_item(self, row):
        # Selection signals arrive after currentRow changes. Commit pending
        # text to the previous item by identity, never to the newly selected row.
        self.duration.interpretText(); self.trim.interpretText()
        self._editing_item = None
        self._image_generation += 1
        self._image_pending = None
        self.source_preview.image = QImage()
        self.source_preview.update()
        if not 0 <= row < len(self.items):
            self.scene_label.setText(C.IMAGE_EMPTY)
            self.source_preview_note.setText(C.IMAGE_EMPTY)
            return
        self._loading = True
        item = self.items[row]; d = item['declaration']; e = item['edit']
        self._editing_item = item
        for key in ('source', 'owner', 'license'): getattr(self, key).setText(d[key])
        self.consent.setChecked(d['consent']); self.ai_origin.setChecked(d['ai_origin'])
        self.duration.setValue(e.get('duration_frames', 0)); self.trim.setValue(e.get('trim_in_frames', 0))
        self.fit.setCurrentText(e.get('fit', 'contain')); self.fx.setValue(e.get('focal_x', .5)); self.fy.setValue(e.get('focal_y', .5))
        self._loading = False
        self._update_timing()
        self._update_crop()
        self.scene_label.setText(C.SCENE.format(number=row+1, count=len(self.items), name=Path(item['path']).name))
        self._request_image(item['path'])

    def add_paths(self, paths):
        if self.is_running(): return
        if len(self.items) + len(paths) > 8 or any(Path(p).suffix.lower() not in ('.png', '.jpg', '.jpeg', '.mp4') for p in paths):
            self.status.setText(C.LIMIT); return
        d = self.declaration()
        self.items.extend(dict(path=str(p), declaration=copy.deepcopy(d), edit={}) for p in paths)
        self._refresh(max(0, self.files.currentRow())); self.invalidate()

    def _refresh(self, row=0):
        self._update_summary()
        self.files.blockSignals(True); self.files.clear()
        self._thumbnails = {p: icon for p, icon in self._thumbnails.items() if any(i['path'] == p for i in self.items)}
        self._image_attempted.intersection_update(item['path'] for item in self.items)
        for n, item in enumerate(self.items):
            kind = C.VIDEO_KIND if Path(item['path']).suffix.lower() == '.mp4' else C.IMAGE_KIND
            entry = QListWidgetItem(C.SCENE_ITEM.format(number=n+1, kind=kind, name=Path(item['path']).name))
            entry.setToolTip(item['path'])
            if item['path'] in self._thumbnails:
                entry.setIcon(self._thumbnails[item['path']])
            self.files.addItem(entry)
        self.files.setCurrentRow(row); self.files.blockSignals(False)
        self._select_item(row)
        self.wav_label.setText(Path(self.wav['path']).name if self.wav else 'Không có WAV · âm thanh gốc tắt')

    def move(self, delta):
        row = self.files.currentRow(); target = row + delta
        if 0 <= row < len(self.items) and 0 <= target < len(self.items):
            self.items[row], self.items[target] = self.items[target], self.items[row]
            self._refresh(target); self.invalidate()

    def remove_item(self):
        row = self.files.currentRow()
        if 0 <= row < len(self.items):
            del self.items[row]; self._refresh(min(row, len(self.items)-1)); self.invalidate()

    def replace_item(self):
        row = self.files.currentRow()
        if not 0 <= row < len(self.items): return
        path, _ = QFileDialog.getOpenFileName(self, 'Thay ảnh / video', '', 'Ảnh / video (*.png *.jpg *.jpeg *.mp4)')
        if path:
            self.items[row]['path'] = path
            self.items[row]['declaration'] = self.declaration()
            self._refresh(row); self.invalidate()

    def pick_media(self):
        paths, _ = QFileDialog.getOpenFileNames(self, 'Chọn ảnh / video', '', 'Ảnh / video (*.png *.jpg *.jpeg *.mp4)')
        if paths: self.add_paths(paths)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls() and not self.is_running(): event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if all(u.isLocalFile() for u in urls):
            self.add_paths([u.toLocalFile() for u in urls]); event.acceptProposedAction()

    def pick_wav(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Chọn WAV', '', 'WAV (*.wav)')
        if path:
            self.wav = dict(path=path, declaration=self.declaration(), edit={})
            self._refresh(self.files.currentRow()); self.invalidate()

    def clear_wav(self):
        self.wav = None; self._refresh(self.files.currentRow()); self.invalidate()

    def model(self):
        self.duration.interpretText(); self.trim.interpretText()
        return copy.deepcopy(dict(profile=self.profile, items=self.items, wav=self.wav,
                                  text=dict(headline=self.headline.text(), cta=self.cta.text()), revision=self._revision))

    def _prepare(self, model):
        # Loaded drafts already own verified copies. Reuse their lifecycle for
        # text/order/crop/removal edits rather than copying from retired paths.
        if self._session:
            root = self._session.asset_root
            entries = model['items'] + ([model['wav']] if model['wav'] else [])
            current = self._session.project
            by_path = {str(root / a['path']): key for key, a in current['assets'].items()}
            paths = [e['path'] for e in entries]
            if len(set(paths)) == len(paths) and all(path in by_path for path in paths):
                keys = [by_path[path] for path in paths]
                current['media'] = keys[:len(model['items'])]
                current['assets'] = {key: current['assets'][key] for key in keys}
                for key, entry in zip(keys, entries):
                    current['assets'][key]['declaration'] = entry['declaration']
                current['edits'] = {key: e['edit'] for key, e in zip(current['media'], model['items'])}
                current['text'] = model['text']
                current['profile'] = dict(id=model['profile'], version=1, sha256=qt.PROFILE_HASHES[model['profile']])
                current['audio'] = dict(mode='wav', asset=keys[-1]) if model['wav'] else dict(mode='none')
                self._session.edit(current)
                return self._session
        new = create_session(model)
        old = self._session
        self._session = new
        if old:
            old_root = old.asset_root
            new_assets = list(new.project['assets'].values())
            self._relocations = {e['path']: str(new.asset_root / a['path'])
                                 for e, a in zip(model['items'] + ([model['wav']] if model['wav'] else []), new_assets)
                                 if Path(e['path']).parent == old_root}
            old.cleanup()
        return new

    def render_preview(self):
        if not self.copy_consent.isChecked():
            self.status.setText(C.COPY); return
        if not self.items:
            self.status.setText(C.EMPTY); return
        self.invalidate()
        model = self.model()
        def render():
            return self._prepare(model).render()
        self._run(render, self._render_ready)

    def _render_ready(self, receipt):
        self._receipt = receipt
        self._binding = str(Path(receipt['result']['output']).absolute())
        self.stack.setCurrentIndex(2)
        self.play_button.setEnabled(bool(self.player))
        self.status.setText((C.READY + f" · {receipt['result']['duration_s']:g} giây") if self.player else C.PLAYER)
        if self.player: self.player.setSource(QUrl.fromLocalFile(self._binding))

    def play(self):
        if not self.player or not self._binding or self._play_error: return
        self.review_button.setEnabled(False); self.export_button.setEnabled(False); self._reviewed = False
        self._observed = 0; self._last_position = 0; self._frames = 0; self._started = time.monotonic()
        self.player.setPosition(0); self.player.play()

    def _source_matches_binding(self):
        if not self.player or not self._binding:
            return False
        source = self.player.source()
        # Qt spells Windows local paths with '/', while str(Path) uses '\\'.
        # Compare complete local URLs, preserving directory and filename identity.
        expected = QUrl.fromLocalFile(Path(self._binding).absolute().as_posix())
        return source.isLocalFile() and source == expected

    def _exact_playback(self):
        return bool(self.player and self._binding and self._receipt and not self._play_error
                    and self._source_matches_binding())

    def _frame(self, frame):
        if frame.isValid() and self._exact_playback() and self._started is not None:
            self._frames += 1

    def _position(self, position):
        if not self._exact_playback() or self._started is None: return
        # Reject seek-sized jumps; controls expose no seeking or rate changes.
        delta = position - self._last_position
        if 0 < delta <= 1500 and self.player.playbackState() == self.player.PlaybackState.PlayingState:
            self._observed += delta
        self._last_position = position

    def _media_status(self, status):
        if not self.player or status != self.player.MediaStatus.EndOfMedia or not self._exact_playback() or self._started is None: return
        duration = self.player.duration()
        adequate = self._frames >= 2 and duration > 0 and self._observed >= duration * .9 and (time.monotonic() - self._started) * 1000 >= duration * .9
        self.review_button.setEnabled(adequate)

    def _playback_error(self, *args):
        self._play_error = True; self._reviewed = False
        self.review_button.setEnabled(False); self.export_button.setEnabled(False)
        self.status.setText(C.PLAYER)

    def review(self):
        if not self.review_button.isEnabled() or not self._exact_playback(): return
        def ready(value):
            if not self._exact_playback():
                return
            self._reviewed = True; self.export_button.setEnabled(True)
            self.status.setText('Đã ghi nhận xác nhận của bạn. Có thể xuất đúng video vừa xem.')
        self._run(lambda: self._session.mark_reviewed(), ready)

    def export_video(self):
        if not self._reviewed or not self._exact_playback(): return
        path, _ = QFileDialog.getSaveFileName(self, 'Xuất bản sao MP4 mới', '', 'MP4 (*.mp4)')
        if path: self._run(lambda: self._session.export(path), lambda result: self.status.setText(f'Đã xuất: {result}'))

    def save_as(self):
        if not self.copy_consent.isChecked() or not self.items:
            self.status.setText(C.COPY); return
        path, _ = QFileDialog.getSaveFileName(self, 'Tên thư mục dự án mới (không ghi đè)', '', 'Dự án (*)')
        if not path: return
        self.invalidate(); model = self.model()
        self._run(lambda: self._prepare(model).save_as(path), lambda result: self.status.setText(f'Đã lưu: {result}'))

    def load(self):
        if not self.copy_consent.isChecked():
            self.status.setText(C.COPY); return
        path, _ = QFileDialog.getOpenFileName(self, 'Mở manifest dự án nhanh', '', 'Dự án (manifest.json)')
        if not path: return
        self.invalidate()
        def operation():
            new = life.QuickTemplateProject.load(path)
            old = self._session; self._session = new
            if old: old.cleanup()
            return new.project, str(new.asset_root)
        self._run(operation, self._loaded)

    def _loaded(self, value):
        p, root = value
        self._loading = True
        self.profile = p['profile']['id']
        def entry(key):
            a = p['assets'][key]
            return dict(path=str(Path(root) / a['path']), declaration=a['declaration'], edit=p['edits'].get(key, {}))
        self.items = [entry(k) for k in p['media']]
        self.wav = entry(p['audio']['asset']) if p['audio']['mode'] == 'wav' else None
        self.headline.setText(p['text'].get('headline', '')); self.cta.setText(p['text'].get('cta', ''))
        self._loading = False
        self._refresh(); self.stack.setCurrentIndex(1); self.status.setText(C.STALE)

    def is_running(self):
        return self._worker is not None

    def defer_close(self):
        if self.is_running() or self._ai_worker: self.status.setText(C.BUSY); return True
        return False

    def shutdown(self):
        if self._closing: return
        self._closing = True
        if self.player: self.player.stop(); self.player.setSource(QUrl())
        if self._worker: self._worker.wait()
        if self._ai_worker: self._ai_worker.wait()
        self._image_pending = None
        if self._image_worker: self._image_worker.wait()
        # Never clean a directory while lifecycle synchronous work is active.
        if self._session:
            cleanup = QuickWorker(self._session.cleanup)
            cleanup.start(); cleanup.wait()
            if cleanup.error: self.status.setText(C.error(cleanup.error))
        self._worker = None

    def closeEvent(self, event):
        if self.defer_close(): event.ignore()
        else: self.shutdown(); event.accept()
