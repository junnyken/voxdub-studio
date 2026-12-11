"""Local evidence, chunk resume, playback and untrusted full draft editor."""
from __future__ import annotations

import copy
import logging
import os
from pathlib import Path
import tempfile
from threading import Event
from datetime import datetime, timezone

from PySide6.QtCore import QThread, Signal, Qt, QUrl
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout,
    QLabel, QPushButton, QLineEdit, QPlainTextEdit, QCheckBox, QComboBox,
    QStackedWidget, QScrollArea, QTableWidget, QTableWidgetItem, QFileDialog,
    QAbstractItemView, QDoubleSpinBox)

from autodub import guided_script_session as S, guided_script_jobs as J
from autodub import guided_script_resume as Resume, guided_script_draft as D
from autodub import script_review as R, template_studio as TS
from autodub.product_brief import normalize_product_brief
from autodub.script_generator import generate_scripts
from autodub.script_template_adapter import adapt_reviewed_script
from . import guided_script_copy as C, tokens as T

logger = logging.getLogger(__name__)


def scan_all_source(script, session):
    """Screen every archived emission/revision, including unreviewed candidates.

    Reuses backend normalization/thresholds; not a second approval engine.
    Returns lexical findings only; absence is never a coverage/semantic proof.
    """
    archive = S.all_source_text(session)
    texts = []
    for record in archive['records']:
        texts.append(record['raw']['original_text'])
        texts.extend(r['corrected_text'] for r in record['revisions']
                     if r['corrected_text'] is not None)
    for attempt in archive['attempts']:
        texts.extend(r['original_text'] for r in attempt['candidates'])
    words = R._words(' '.join(line['text'] for line in script['lines']))
    copies, warnings = set(), set()
    for text in texts:
        source = R._words(text)
        copies.update(R._grams(words, 8) & R._grams(source, 8))
        warnings.update(R._grams(words, 3) & R._grams(source, 3))
    return {'blocked': bool(copies), 'copies': sorted(' '.join(g) for g in copies),
            'topic_overlaps': len(warnings), 'texts_scanned': len(texts)}


class _Extraction(QThread):
    completed = Signal(int, object)

    def __init__(self, generation, args, kwargs, parent):
        super().__init__(parent)
        self.generation, self.args, self.kwargs = generation, args, kwargs
        self.cancel = args[3]
        self.runner = J.run_local_extraction

    def run(self):
        try:
            result = self.runner(*self.args, **self.kwargs)
        except Exception:
            logger.exception('Guided extraction worker failed')
            result = {'state': 'failed', 'session': None, 'acquisition': None}
        self.completed.emit(self.generation, result)


class GuidedScriptWizard(C.DraftForms, QWidget):
    handoff_ready = Signal(object)

    def __init__(self, parent=None, *, project_root=None, asr_adapter=None,
                 ocr_adapter=None, settings_provider=None, base_project_provider=None):
        super().__init__(parent)
        self.project_root = Path(project_root) if project_root is not None else None
        self.settings_provider = settings_provider or (lambda: None)
        self.base_project_provider = base_project_provider
        self.adapters = {'transcript': asr_adapter, 'ocr': ocr_adapter}
        self.session = self.acquisition = self.job_result = None
        self.script = self.brief = self.report = self.approval = None
        self._worker = None
        self._generation = 0
        self._pending_close = False
        self._painting = False
        self._workroot = None
        self._mapping_base = None
        self._tables, self._selected = [], -1
        self._draft_task = None
        self.player = None
        self._play_request = 0
        self._pending_playback = None
        self._play_interval = None
        self._review_binding = None
        self.setWindowTitle(C.TITLE)
        self.resize(1060, 780)
        self.setStyleSheet(f'QWidget {{background:{T.BG_PANEL};color:{T.TEXT_PRIMARY};}} '
            f'QLineEdit,QPlainTextEdit,QTableWidget,QComboBox {{background:{T.BG_INPUT};}} '
            f'QPushButton {{padding:8px;border:1px solid {T.BORDER_DEFAULT};border-radius:6px;}}')
        layout = QVBoxLayout(self)
        title = QLabel(C.TITLE)
        layout.addWidget(title)
        self.navigation = QComboBox()
        self.navigation.addItems(C.STEPS)
        layout.addWidget(self.navigation)
        self.pages = QStackedWidget()
        layout.addWidget(self.pages, 1)
        self.status = QLabel('Chọn nguồn local hoặc mở phiên bằng chứng đã lưu.')
        self.status.setWordWrap(True)
        self.status.setAccessibleName('Trạng thái và hướng dẫn sửa')
        layout.addWidget(self.status)
        limits = QLabel(C.LIMITS)
        limits.setWordWrap(True)
        layout.addWidget(limits)
        self._source_page()
        self._extraction_page()
        self._correction_page()
        self._brief_page()
        self._script_page()
        self._mapping_page()
        self.navigation.currentIndexChanged.connect(self.pages.setCurrentIndex)
        row = QHBoxLayout()
        self.back = self._button(row, 'Quay lại', lambda: self.navigate(-1))
        self.next = self._button(row, 'Tiếp', lambda: self.navigate(1))
        self._button(row, 'Lưu bằng chứng', self.save_evidence)
        self._button(row, 'Mở bằng chứng', self.load_evidence)
        from .flow_preview_copy import ENTRY
        self._button(row, ENTRY, self.open_flow_preview)
        self._button(row, 'Lưu toàn bộ nháp', lambda: self.draft_io(False))
        self._button(row, 'Mở toàn bộ nháp', lambda: self.draft_io(True))
        layout.addLayout(row)

    def open_flow_preview(self):
        from .flow_preview_panel import FlowPreviewDialog
        dialog = FlowPreviewDialog(self)
        dialog.exec()

    def _page(self):
        body = QWidget()
        layout = QVBoxLayout(body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        self.pages.addWidget(scroll)
        return layout

    def _button(self, layout, text, callback):
        button = QPushButton(text)
        button.clicked.connect(lambda checked=False: self._guard(callback))
        layout.addWidget(button)
        return button

    def _guard(self, callback):
        try:
            callback()
        except Exception:
            logger.exception('Guided wizard action failed')
            self.status.setText(C.ERROR)

    def _entry(self, form, label, multiline=False):
        widget = QPlainTextEdit() if multiline else QLineEdit()
        if multiline:
            widget.setMaximumHeight(85)
        widget.setAccessibleName(label)
        form.addRow(label, widget)
        return widget

    def _source_page(self):
        layout = self._page()
        form = QFormLayout()
        self.source_path = self._entry(form, 'Video MP4 local')
        self.source_path.textChanged.connect(self._source_changed)
        self.declarer = self._entry(form, 'Người khai quyền sử dụng')
        self.rights_scope = self._entry(form, 'Phạm vi được phép sử dụng')
        self.rights = QCheckBox('Tôi khai có quyền sử dụng video trong phạm vi trên')
        form.addRow(self.rights)
        for widget in (self.declarer, self.rights_scope):
            widget.textChanged.connect(self._rights_changed)
        self.rights.toggled.connect(self._rights_changed)
        layout.addLayout(form)
        self._button(layout, 'Chọn video · chưa đọc nội dung', self.pick_source)
        layout.addWidget(QLabel('Chỉ đọc/copy/hash sau khi bạn khai quyền và bấm Trích. Tối đa 256 MiB; MP4 H.264.'))
        layout.addStretch()

    def _extraction_page(self):
        layout = self._page()
        self.asr = QCheckBox('Lời nói · ASR local')
        self.ocr = QCheckBox('Chữ trên hình · OCR local lấy mẫu')
        layout.addWidget(self.asr)
        layout.addWidget(self.ocr)
        layout.addWidget(QLabel('Chọn rõ bộ đọc cần dùng. Thiếu bộ đọc sẽ báo lỗi; không tự cài hoặc tải model.'))
        self.extract_button = self._button(layout, 'Trích nội dung / chạy lại', self.start_extraction)
        self.cancel_button = self._button(layout, 'Dừng trích · giữ phần đã có', self.cancel_extraction)
        self.chunk_seconds = QDoubleSpinBox()
        self.chunk_seconds.setRange(1, 3600)
        self.chunk_seconds.setValue(30)
        layout.addWidget(QLabel('Số giây mỗi chunk ASR · có thể mất ngữ cảnh ở ranh giới'))
        layout.addWidget(self.chunk_seconds)
        self._button(layout, 'Tiếp tục ASR chunks', self.resume_asr)
        self._button(layout, 'Tiếp tục OCR khung nguồn', self.resume_ocr)
        layout.addWidget(QLabel('Resume chỉ dùng phần đã hoàn tất và kiểm hash; sửa tay được giữ, xung đột cần rà lại.'))
        self.extraction_info = QLabel('Chưa chạy. Không có tiến độ suy đoán hoặc kết quả mẫu.')
        self.extraction_info.setWordWrap(True)
        layout.addWidget(self.extraction_info)
        layout.addStretch()

    def _correction_page(self):
        layout = self._page()
        layout.addWidget(QLabel('Chọn dòng cần xác nhận. Sửa ô “Hiện tại” sẽ tạo revision mới; bản gốc được giữ nguyên.'))
        self.records = QTableWidget(0, 7)
        self.records.setHorizontalHeaderLabels(['ID', 'Nguồn', 'Thời gian (s)', 'Chất lượng', 'Gốc', 'Hiện tại', 'Lịch sử / xác nhận'])
        self.records.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.records.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.records.cellClicked.connect(self.seek_record)
        self.records.itemChanged.connect(self._record_changed)
        layout.addWidget(self.records)
        self.seek_seconds = QDoubleSpinBox()
        self.seek_seconds.setRange(0, 86400)
        layout.addWidget(self.seek_seconds)
        self.play_button = self._button(layout, 'Phát / nghe đoạn đang chọn', self.play_record)
        self._button(layout, 'Đến giây trong đoạn', lambda: self.seek_record(self.records.currentRow(), 0, self.seek_seconds.value()))
        self._button(layout, 'Dừng phát', self._reset_playback)
        try:
            from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.video = QVideoWidget(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video)
            self.player.errorOccurred.connect(self._media_error)
            self.player.positionChanged.connect(self._media_position)
            layout.addWidget(self.video)
        except (ImportError, RuntimeError):
            self.play_button.setEnabled(False)
        form = QFormLayout()
        self.reviewer = self._entry(form, 'Người rà bằng chứng')
        self.review_note = self._entry(form, 'Ghi chú đối chiếu bằng chứng')
        layout.addLayout(form)
        self._button(layout, 'Xác nhận đúng các dòng / revision đang chọn', self.confirm_selected)

    def _brief_page(self):
        layout = self._page()
        form = QFormLayout()
        self.brief_fields = {}
        for key, label in C.FIELDS:
            edit = self._entry(form, label, key in C.LIST_FIELDS)
            edit.textChanged.connect(self._brief_changed)
            self.brief_fields[key] = edit
        layout.addLayout(form)
        layout.addWidget(QLabel('Căn cứ là nội dung do bạn khai, chưa xác minh. Bản này chưa nhập tài liệu chứng nhận hay kiểm chứng fact.'))
        self._button(layout, 'Tạo 3 bản nháp local từ brief', self.generate)

    def _script_page(self):
        layout = self._page()
        self.variants = QComboBox()
        self.variants.currentIndexChanged.connect(self.choose_variant)
        layout.addWidget(self.variants)
        self.lines = QTableWidget(0, 7)
        self.lines.setHorizontalHeaderLabels(['Vai trò', 'Nội dung', 'Giây', 'Bằng chứng đã rà', 'Trường brief', 'Claim · mỗi dòng một ý', 'Claim thuộc brief'])
        self.lines.itemChanged.connect(self._script_changed)
        layout.addWidget(self.lines)
        self.inventory_confirmed = QCheckBox('Tôi đã kê đầy đủ claim từng dòng, kể cả danh sách rỗng; máy không tự phát hiện đủ claim')
        self.inventory_confirmed.toggled.connect(self._invalidate)
        layout.addWidget(self.inventory_confirmed)
        form = QFormLayout()
        self.script_reviewer = self._entry(form, 'Người rà kịch bản')
        self.script_note = self._entry(form, 'Ghi chú rà kịch bản')
        layout.addLayout(form)
        self._button(layout, 'Kiểm tra bản hiện tại', self.review_script)
        self._button(layout, 'Xác nhận đã rà đúng bản này', self.approve_script)
        self.review_info = QLabel('Chưa kiểm tra. Mỗi dòng cần chọn rõ tham chiếu và khai claim.')
        self.review_info.setWordWrap(True)
        layout.addWidget(self.review_info)

    def _mapping_page(self):
        layout = self._page()
        layout.addWidget(QLabel('Studio cung cấp template, assets và thời lượng thật. Gán mỗi dòng đúng một lần; không tự cắt chữ hoặc nén thời gian.'))
        self._button(layout, 'Đọc các ô chữ từ Studio hiện tại', self.refresh_mapping)
        self.mapping_table = QTableWidget(0, 2)
        self.mapping_table.setHorizontalHeaderLabels(['Dòng kịch bản', 'Ô chữ của template'])
        layout.addWidget(self.mapping_table)
        self._button(layout, 'Chuyển bản đã rà sang Studio', self.handoff)

    def navigate(self, delta):
        self.navigation.setCurrentIndex(max(0, min(5, self.navigation.currentIndex() + delta)))

    def _invalidate(self, *args):
        self.report = self.approval = self._review_binding = None
        if hasattr(self, 'review_info'):
            self.review_info.setText(C.STALE)

    def _rights_changed(self, *args):
        self._generation += 1
        self.cancel_extraction()
        self._reset_playback()
        self._invalidate()
        # Existing evidence retains its original rights declaration; never rewrite it.

    def _source_changed(self, *args):
        self._rights_changed()
        self.session = self.acquisition = self.job_result = None
        self._invalidate()
        if hasattr(self, 'records'):
            self._paint_records()

    def pick_source(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Chọn video local', '', 'Video MP4 (*.mp4)')
        if path:
            self.source_path.setText(path)

    def _private_root(self):
        if self._workroot is None:
            if self.project_root is None:
                raise ValueError('host_project_required')
            root = J._safe(self.project_root)
            if not root.is_dir():
                raise ValueError('existing_project_required')
            self._workroot = Path(tempfile.mkdtemp(prefix='guided-wizard-', dir=root))
            os.chmod(self._workroot, 0o700)
        return self._workroot

    def start_extraction(self):
        if self._worker is not None or self._draft_task is not None:
            return
        if not self.rights.isChecked() or not self.declarer.text().strip() or not self.rights_scope.text().strip():
            self.status.setText(C.NEED_RIGHTS)
            return
        kinds = tuple(k for k, checked in (('transcript', self.asr.isChecked()), ('ocr', self.ocr.isChecked())) if checked)
        if not kinds or any(self.adapters[k] is None for k in kinds):
            self.status.setText(C.MISSING)
            return
        if not self.source_path.text().strip():
            self.status.setText('Chọn video local trước khi trích.')
            return
        rights = dict(status='declared', declarer=self.declarer.text().strip(),
            declared_at=datetime.now(timezone.utc).isoformat(), scope=self.rights_scope.text().strip())
        # Reruns bind acquired bytes and preserve the session's original declaration.
        if self.session:
            rights = copy.deepcopy(self.session['source']['rights'])
        kwargs = dict(rights=rights, kinds=kinds, adapters=self.adapters)
        if self.session:
            kwargs.update(expected_sha256=self.session['source']['media_sha256'],
                          expected_size=self.session['source']['size_bytes'])
        args = (self.source_path.text(), self._private_root(), self.settings_provider(), Event())
        self._generation += 1
        self._worker = _Extraction(self._generation, args, kwargs, self)
        self._worker.completed.connect(self._extracted)
        self._worker.finished.connect(self._finished)
        self.extract_button.setEnabled(False)
        self._invalidate()
        self.extraction_info.setText('Đang đọc local. Chỉ kết thúc sau khi tiến trình bộ đọc đã được thu hồi.')
        self._worker.start()

    def _extracted(self, generation, result):
        if generation != self._generation:
            self.status.setText('Bỏ kết quả cũ vì nguồn đã đổi; dữ liệu chẩn đoán vẫn giữ trong project.')
            return
        candidate = result.get('session')
        if result.get('_resume'):
            if not self.session or result['_expected'] != self.session['snapshot_hash']:
                self.status.setText(C.STALE)
                return
            if candidate:
                self._reset_playback()
                self.session = S.validate_session(candidate)
                self._paint_records()
            self.job_result = result
            self._invalidate()
            label = result.get('_resume_kind', 'ASR')
            hits = result.get('reused_frames', result.get('reused_chunks', 0))
            self.status.setText(f"{label}: {result.get('state')} · {result.get('reason') or ''} · cache {hits}; chưa rà.")
            return
        if candidate:
            candidate = S.validate_session(candidate)
            self._reset_playback()
            if self.session:
                if candidate['source']['media_sha256'] != self.session['source']['media_sha256']:
                    self.status.setText(C.STALE)
                    return
                self.session, merge = S.merge_attempt(self.session,
                    [r['raw'] for r in candidate['records']], state=result['state'],
                    expected_session_hash=self.session['snapshot_hash'])
                self.status.setText(f'Giữ sửa tay. Dòng mới: {len(merge["new"])}; xung đột lưu ở lịch sử lần chạy: {len(merge["conflicts"])}.')
            else:
                self.session = candidate
                self.acquisition = result.get('acquisition')
            self._paint_records()
        self.job_result = copy.deepcopy(result)
        self._invalidate()
        state = result.get('state', 'failed')
        info = C.STATES.get(state, C.ERROR)
        if self.acquisition:
            info += f' · {self.acquisition["size_bytes"]} byte · {self.acquisition["duration"]:.2f} giây'
        self.extraction_info.setText(info)
        self.status.setText(info)

    def _finished(self):
        worker = self.sender()
        if worker is self._worker and not worker.isRunning():
            self._worker = None
            worker.deleteLater()
        self.extract_button.setEnabled(True)
        if self._pending_close:
            self.close()

    def cancel_extraction(self):
        if self._worker is not None:
            self._worker.cancel.set()

    def is_running(self):
        return self._worker is not None and self._worker.isRunning()

    def defer_close(self):
        if self.is_running() or self._draft_task is not None:
            self._pending_close = True
            self._reset_playback()
            self.cancel_extraction()
            self.status.setText('Đang dừng bộ đọc local; cửa sổ sẽ đóng sau khi thu hồi tiến trình.')
            return True
        return False

    def shutdown(self):
        """Final host shutdown: cancel and join actual bounded adapter work."""
        self._reset_playback()
        self.cancel_extraction()
        if self._worker is not None:
            self._worker.wait()
        if self._draft_task is not None:
            self._draft_task.wait()
        if self.player:
            self.player.stop()

    def closeEvent(self, event):
        if self.defer_close():
            event.ignore()
        else:
            event.accept()

    def _paint_records(self):
        self._painting = True
        try:
            records = self.session['records'] if self.session else []
            self.records.setRowCount(len(records))
            for i, record in enumerate(records):
                raw, rev = record['raw'], record['revisions'][-1]
                active = any(s['revision_hash'] == rev['hash'] and s['hash'] in self.session['active_confirmations'] for s in record['confirmations'])
                current = rev['corrected_text'] if rev['corrected_text'] is not None else raw['original_text']
                values = [raw['record_id'], 'Lời nói' if raw['type'] == 'transcript' else 'Chữ trên hình',
                    f'{raw["start"]:g}–{raw["end"]:g}', {'unreviewed': 'Chưa rà', 'noisy': 'Cần sửa', 'missing': 'Thiếu nội dung'}[raw['quality']], raw['original_text'], current,
                    f'r{rev["revision"]} · {len(record["confirmations"])} lần xác nhận · ' + ('đang hiệu lực' if active else 'chưa rà bản này')]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(value)
                    if col != 5:
                        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    item.setToolTip(str(record['revisions']) + '\n' + str(record['confirmations']))
                    self.records.setItem(i, col, item)
        finally:
            self._painting = False

    def _record_changed(self, item):
        if self._painting or item.column() != 5 or not self.session:
            return
        record = self.session['records'][item.row()]
        rev = record['revisions'][-1]
        try:
            self.session = S.revise_record(self.session, record['raw']['record_id'], item.text(),
                expected_revision=rev['revision'], expected_hash=rev['hash'])
            self._invalidate()
        except Exception:
            logger.exception('Guided wizard action failed')
            self.status.setText(C.ERROR)
        self._paint_records()

    def confirm_selected(self):
        if not self.session:
            self.status.setText(C.NEED_SESSION)
            return
        rows = sorted({index.row() for index in self.records.selectedIndexes()})
        selections = []
        for i in rows:
            record = self.session['records'][i]
            rev = record['revisions'][-1]
            selections.append(dict(record_id=record['raw']['record_id'], revision=rev['revision'], hash=rev['hash']))
        self.session = S.confirm_records(self.session, selections, reviewer=self.reviewer.text(),
            note=self.review_note.text(), expected_session_hash=self.session['snapshot_hash'])
        self._invalidate()
        self._paint_records()
        self.status.setText('Đã xác nhận các revision được chọn; các dòng khác vẫn giữ trạng thái cũ.')

    def save_evidence(self):
        if not self.session:
            self.status.setText(C.NEED_SESSION)
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Lưu bằng chứng · không gồm brief/kịch bản', '', 'Phiên (*.json)')
        if path:
            S.save_session(self.session, Path(path).parent, Path(path).name)
            self.status.setText('Đã lưu bằng chứng và lịch sử. Brief/kịch bản chỉ còn trong cửa sổ hiện tại.')

    def load_evidence(self):
        if self.is_running():
            return
        path, _ = QFileDialog.getOpenFileName(self, 'Mở phiên bằng chứng', '', 'Phiên (*.json)')
        if path:
            value = S.load_session(Path(path).parent, Path(path).name)
            self._reset_playback()
            self._generation += 1
            self.session, self.acquisition, self.job_result = value, None, None
            self._invalidate()
            self._paint_records()
            self.status.setText('Đã mở. Lịch sử còn nguyên nhưng mọi xác nhận nhập vào đều không hoạt động; hãy rà và xác nhận lại. Nguồn chưa được gắn lại để trích.')

    def _brief_changed(self):
        self.brief = None
        self._invalidate()

    def _read_brief(self):
        result = {}
        for key, edit in self.brief_fields.items():
            text = edit.toPlainText() if isinstance(edit, QPlainTextEdit) else edit.text()
            result[key] = [s.strip() for s in text.splitlines() if s.strip()] if key in C.LIST_FIELDS else text.strip()
        return normalize_product_brief(result)

    def generate(self):
        if not self.session or not S.evidence_projection(self.session).records:
            self.status.setText('Cần ít nhất một bằng chứng được xác nhận trước khi tạo nháp.')
            return
        self.brief = self._read_brief()
        self._generated_brief = copy.deepcopy(self.brief)
        self._selected, self._tables = -1, []
        self._variants = generate_scripts(self.brief, {'formula': 'hook-problem-solution-proof-cta'})['variants']
        self.variants.blockSignals(True)
        self.variants.clear()
        self.variants.addItems(['Thận trọng', 'Cân bằng', 'Mở đầu mạnh'])
        self.variants.blockSignals(False)
        self.choose_variant(0)
        self.navigation.setCurrentIndex(4)

    def choose_variant(self, index):
        if index < 0 or not hasattr(self, '_variants'):
            return
        self._capture_table()
        self._selected = index
        self.script = copy.deepcopy(self._variants[index])
        self._invalidate()
        self.inventory_confirmed.setChecked(False)
        evidence = S.evidence_projection(self.session).to_dict()
        self._painting = True
        self.lines.setRowCount(len(self.script['lines']))
        for row, line in enumerate(self.script['lines']):
            for col, key in ((0, 'role'), (1, 'text')):
                self.lines.setItem(row, col, QTableWidgetItem(line[key]))
            seconds = QDoubleSpinBox()
            seconds.setRange(.01, 86400)
            seconds.setValue(line['duration_s'])
            seconds.valueChanged.connect(self._script_changed)
            self.lines.setCellWidget(row, 2, seconds)
            for col in (3, 4, 6):
                combo = QComboBox()
                combo.addItem('Chọn rõ…', None)
                for key in ([r['record_id'] for r in evidence['records']] if col == 3 else [k for k, v in (self.brief or getattr(self, '_generated_brief', {})).items() if v and isinstance(v, (str, list)) and k != 'schema']):
                    combo.addItem(key, key)
                combo.currentIndexChanged.connect(self._script_changed)
                self.lines.setCellWidget(row, col, combo)
            self.lines.setItem(row, 5, QTableWidgetItem(''))
        if index < len(self._tables) and self._tables[index]:
            self._restore_table(self._tables[index])
        self._painting = False

    def _script_changed(self, *args):
        if not self._painting:
            self._invalidate()
            self.inventory_confirmed.setChecked(False)

    def _inputs(self):
        if not self.script or not self.session:
            raise ValueError('draft_required')
        if self._read_brief() != self.brief:
            raise ValueError('brief_changed_regenerate')
        script = copy.deepcopy(self.script)
        grounding = {}
        for row, line in enumerate(script['lines']):
            line.update(role=self.lines.item(row, 0).text(), text=self.lines.item(row, 1).text(),
                        duration_s=self.lines.cellWidget(row, 2).value())
            rid = self.lines.cellWidget(row, 3).currentData()
            field = self.lines.cellWidget(row, 4).currentData()
            claim_field = self.lines.cellWidget(row, 6).currentData()
            claims = [s.strip() for s in self.lines.item(row, 5).text().splitlines() if s.strip()]
            if not rid or not field or (claims and not claim_field):
                raise ValueError('explicit_refs_required')
            refs = ['evidence:' + rid, 'brief:' + field]
            if claims and 'brief:' + claim_field not in refs:
                refs.append('brief:' + claim_field)
            grounding[row] = dict(refs=refs, claims=[dict(text=s, brief_field=claim_field) for s in claims])
        return script, grounding, S.evidence_projection(self.session)

    def review_script(self):
        if not self.inventory_confirmed.isChecked():
            self.status.setText('Kê claim từng dòng, chọn tham chiếu và xác nhận danh sách trước khi rà.')
            return
        script, grounding, evidence = self._inputs()
        reviewed_ids = {r.record_id for r in evidence.reviewed_records}
        if any(len(r['revisions']) > 1 and r['raw']['record_id'] not in reviewed_ids
               for r in self.session['records']):
            self._invalidate()
            self.status.setText('Còn dòng đã sửa chưa xác nhận đúng revision. Quay lại bước 3 để đối chiếu và xác nhận.')
            return
        lexical = scan_all_source(script, self.session)
        self._invalidate()
        if lexical['blocked']:
            self.review_info.setText('Trùng ít nhất 8 từ liên tiếp với raw/correction/lịch sử. Hãy sửa kịch bản rồi rà lại.')
            return
        self.report = R.build_review(script, self.brief, evidence, grounding)
        self._review_binding = self.session['snapshot_hash']
        self.review_info.setText((f'Còn {len(self.report["errors"])} lỗi. Kiểm tra tham chiếu từng dòng, claim phải nằm trong nội dung dòng và đúng trường brief đã chọn; mọi nguồn cần bằng chứng đã rà.' if self.report['errors'] else 'Có thể rà và xác nhận bản hiện tại.') +
            f' Đã rà chữ trên {lexical["texts_scanned"]} đoạn lưu; {lexical["topic_overlaps"]} cụm 3 từ trùng. ' + C.LIMITS)

    def approve_script(self):
        if not self.report or not self.inventory_confirmed.isChecked() or self._review_binding != self.session['snapshot_hash']:
            self.status.setText(C.NEED_REVIEW)
            return
        script, _, evidence = self._inputs()
        if scan_all_source(script, self.session)['blocked']:
            self._invalidate()
            return
        self.approval = R.approve_review(self.report, script, self.brief, evidence,
            reviewer=self.script_reviewer.text(), note=self.script_note.text())
        self.status.setText('Đã ghi nhận người rà cho đúng bản hiện tại; chưa phê duyệt xuất video.')

    def refresh_mapping(self):
        if not self.base_project_provider or not self.script:
            self.status.setText('Mở project/template thật tại Studio và tạo kịch bản trước.')
            return
        project, asset_root = self.base_project_provider()
        self._mapping_base = (copy.deepcopy(project), asset_root)
        template = TS.load_template(project['template']['id'])
        slots = [s['id'] for s in template['slots'] if s['kind'] == 'text']
        script, _, _ = self._inputs()
        self.mapping_table.setRowCount(len(script['lines']))
        for row, line in enumerate(script['lines']):
            item = QTableWidgetItem(f'{row + 1}. {line["text"]}')
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.mapping_table.setItem(row, 0, item)
            combo = QComboBox()
            combo.addItem('Chọn ô chữ…', None)
            for slot in slots:
                combo.addItem(slot, slot)
            self.mapping_table.setCellWidget(row, 1, combo)

    def handoff(self):
        if not self.approval or not self._mapping_base or self._review_binding != self.session['snapshot_hash']:
            self.status.setText(C.NEED_REVIEW)
            return
        script, _, evidence = self._inputs()
        project, root = self._mapping_base
        current_project, current_root = self.base_project_provider()
        if R.content_hash(current_project) != R.content_hash(project) or Path(current_root) != Path(root):
            self.status.setText('Studio đã đổi. Đọc lại các ô chữ và gán lại.')
            return
        mapping = {}
        for row in range(self.mapping_table.rowCount()):
            slot = self.mapping_table.cellWidget(row, 1).currentData()
            if not slot:
                raise ValueError('mapping_required')
            mapping.setdefault(slot, []).append(row)
        try:
            result = adapt_reviewed_script(script, self.brief, evidence, self.approval, project, mapping, asset_root=root)
        except ValueError:
            self.status.setText('Không vừa template hoặc thiếu ô/dòng/thời lượng. Sửa mapping, đổi template hoặc sửa và rà lại kịch bản; không tự cắt chữ.')
            return
        result.update(session_hash=self.session['snapshot_hash'], base_project_hash=R.content_hash(project))
        self.handoff_ready.emit(result)
        self.status.setText('Đã chuyển yêu cầu sang Studio. Studio còn kiểm tra dữ liệu hiện tại, media, preview và quyền xuất.')

    def resume_ocr(self):
        if self._worker is not None or self._draft_task is not None:
            return
        if not self.rights.isChecked() or not self.declarer.text().strip() or not self.rights_scope.text().strip():
            self.status.setText(C.NEED_RIGHTS)
            return
        if not self._acquisition_bound():
            self.status.setText('Thiếu bản MP4 đã thu nhận gốc; không thể tiếp tục từ nguồn mới.')
            return
        adapter = self.adapters['ocr']
        if adapter is None:
            self.status.setText(C.MISSING)
            return
        from autodub.guided_ocr_resume import run_ocr_resume
        self._reset_playback()
        current = copy.deepcopy(self.session)
        expected = current['snapshot_hash']
        root, acquisition = self._workroot, copy.deepcopy(self.acquisition)
        settings = self.settings_provider()
        def run(_source, _root, _settings, cancel):
            cache = J._safe(root / 'ocr-cache')
            cache.mkdir(mode=0o700, exist_ok=True)
            result = run_ocr_resume(root / acquisition['local_ref'], root, cache,
                settings, cancel, acquisition=acquisition, rights=current['source']['rights'],
                adapter=adapter, source_id=current['source']['source_id'],
                existing_session=current, expected_session_hash=expected)
            return dict(result, _resume=True, _expected=expected, _resume_kind='OCR')
        self._generation += 1
        self._worker = _Extraction(self._generation, (None, root, settings, Event()), {}, self)
        self._worker.runner = run
        self._worker.completed.connect(self._extracted)
        self._worker.finished.connect(self._finished)
        self._invalidate()
        self._worker.start()

    def resume_asr(self):
        if self._worker is not None or self._draft_task is not None:
            return
        if not self.rights.isChecked() or not self.declarer.text().strip() or not self.rights_scope.text().strip():
            self.status.setText(C.NEED_RIGHTS)
            return
        if self.ocr.isChecked():
            self.status.setText('OCR resume chưa được hỗ trợ; bỏ chọn OCR để tiếp tục ASR. OCR cũ được giữ.')
            return
        if not self._acquisition_bound():
            self.status.setText('Thiếu bản MP4 đã thu nhận gốc; không thể tiếp tục từ nguồn mới.')
            return
        if self.adapters['transcript'] is None:
            self.status.setText(C.MISSING)
            return
        self._reset_playback()
        current = copy.deepcopy(self.session)
        expected = current['snapshot_hash']
        root, acquisition = self._workroot, copy.deepcopy(self.acquisition)
        settings, seconds = self.settings_provider(), self.chunk_seconds.value()
        def run(_source, _root, _settings, cancel):
            cache = J._safe(root / 'asr-cache')
            cache.mkdir(mode=0o700, exist_ok=True)
            result = Resume.run_chunked_extraction(root / acquisition['local_ref'], root, cache,
                settings, cancel, acquisition=acquisition, rights=current['source']['rights'],
                adapters=self.adapters.copy(), source_id=current['source']['source_id'],
                chunk_seconds=seconds, existing_session=current, expected_session_hash=expected)
            return dict(result, _resume=True, _expected=expected)
        self._generation += 1
        self._worker = _Extraction(self._generation, (None, root, settings, Event()), {}, self)
        self._worker.runner = run
        self._worker.completed.connect(self._extracted)
        self._worker.finished.connect(self._finished)
        self._invalidate()
        self._worker.start()

    def _media_error(self, *args):
        self._reset_playback()
        self.play_button.setEnabled(False)
        self.status.setText('Không phát được media/codec. Vẫn có thể sửa và xác nhận thủ công.')

    def _media_position(self, position):
        if getattr(self, '_play_interval', None) and position >= self._play_interval[1]:
            self.player.pause()

    def _reset_playback(self):
        self._play_request += 1
        self._pending_playback = None
        self._play_interval = None
        if self.player:
            self.player.stop()
            self.player.setSource(QUrl())

    def _acquisition_bound(self):
        return bool(self.session and self.acquisition and self._workroot and all(
            self.acquisition.get(k) == self.session['source'][k]
            for k in ('local_ref', 'media_sha256', 'size_bytes', 'duration')))

    def _playback_identity(self, path, record_id):
        if not self._acquisition_bound() or not self.rights.isChecked() or not self.declarer.text().strip() or not self.rights_scope.text().strip():
            return None
        source = self.session['source']
        actual = J._safe(self._workroot / self.acquisition['local_ref'])
        actual.relative_to(J._safe(self._workroot))
        if actual != path:
            return None
        return (str(path), source['media_sha256'], source['size_bytes'],
                self.session['snapshot_hash'], record_id, self._play_request)

    def seek_record(self, row, column=0, seconds=None, *, play=False):
        self._play_request += 1
        self._pending_playback = None
        if self.player:
            self.player.pause()
        self._play_interval = None
        if not self.player or not self.session or not 0 <= row < len(self.session['records']):
            return
        if not self.rights.isChecked() or not self.declarer.text().strip() or not self.rights_scope.text().strip():
            self.status.setText(C.NEED_RIGHTS)
            return
        if not self._acquisition_bound():
            self._media_error()
            return
        path = J._safe(self._workroot / self.acquisition['local_ref'])
        path.relative_to(J._safe(self._workroot))
        record_id = self.session['records'][row]['raw']['record_id']
        identity = self._playback_identity(path, record_id)
        self._pending_playback = (path, identity, seconds, play)
        self.verify_playback()

    def _apply_playback(self, request):
        path, identity, seconds, play = request
        if identity != self._playback_identity(path, identity[4]):
            return
        record = next((r for r in self.session['records'] if r['raw']['record_id'] == identity[4]), None)
        if record is None:
            return
        raw = record['raw']
        end = min(raw['end'], self.session['source']['duration'])
        start = min(raw['start'], end)
        self._play_interval = (int(start * 1000), int(end * 1000))
        self.seek_seconds.setRange(start, end)
        self.seek_seconds.setValue(max(start, min(end, start if seconds is None else seconds)))
        # Reload even the same URL: its bytes may have changed since the last play.
        self.player.setSource(QUrl())
        self.player.setSource(QUrl.fromLocalFile(str(path)))
        self.player.setPosition(int(self.seek_seconds.value() * 1000))
        self.play_button.setEnabled(True)
        if play:
            self.player.play()

    def play_record(self):
        self.seek_record(self.records.currentRow(), seconds=self.seek_seconds.value(), play=True)
