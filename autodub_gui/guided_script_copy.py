"""Vietnamese VG7 copy. Baseline approved 04 Dec; additions require BA UAT."""
TITLE = 'Tạo kịch bản từ video · xử lý cục bộ'
STEPS = ('1. Nguồn và quyền', '2. Trích nội dung', '3. Sửa bằng chứng',
         '4. Brief và căn cứ', '5. Kịch bản và rà', '6. Ghép vào template')
LIMITS = ('Chỉ rà trùng chữ, không xác minh ngữ nghĩa, sự thật hay bản quyền. '
          'ASR có thể sai; OCR lấy mẫu có thể bỏ sót chữ. Phần chưa đọc/chưa rà vẫn chưa được kiểm chứng. '
          'Không gọi AI trả phí, không tải model. Preview và xuất video tiếp tục tại Studio.')
ERROR = 'Không thực hiện được. Kiểm tra dữ liệu, quyền thư mục và các trường bắt buộc; sửa rồi thử lại.'
NEED_SESSION = 'Hãy trích nội dung hoặc mở phiên bằng chứng trước.'
NEED_RIGHTS = 'Khai người sử dụng, phạm vi quyền và đánh dấu xác nhận trước khi đọc video.'
NEED_REVIEW = 'Hãy rà lại bản hiện tại và xác nhận với tên người rà cùng ghi chú.'
STALE = 'Nội dung đã thay đổi. Kết quả rà và xác nhận cũ hết hiệu lực.'
MISSING = 'Chưa có bộ đọc local cho lựa chọn này. Cấu hình bộ đọc đã cài trong ứng dụng rồi thử lại; không tự tải model.'
FIELDS = (('product_name', 'Tên sản phẩm'), ('category', 'Ngành hàng'),
          ('target_audience', 'Người xem'), ('main_problem', 'Vấn đề cần giải quyết'),
          ('key_benefits', 'Lợi ích · mỗi dòng một ý'), ('proof_points', 'Căn cứ do bạn cung cấp · mỗi dòng một ý'),
          ('campaign_goal', 'Mục tiêu'), ('cta', 'Lời mời hành động'),
          ('forbidden_claims', 'Điều không được nói · mỗi dòng một ý'))
LIST_FIELDS = {'key_benefits', 'proof_points', 'forbidden_claims'}
STATES = {'extracted': 'Đã trích; chưa xác nhận bằng chứng', 'cancelled': 'Đã dừng; giữ phần đã có',
          'timed_out': 'Hết thời gian; giữ phần đã có', 'engine_missing': MISSING,
          'resource_failed': 'Thiếu tài nguyên hoặc công cụ local; giữ phần đã có',
          'failed': 'Trích chưa thành công. Kiểm tra video MP4 H.264 và bộ đọc local.',
          'partial': 'Mới có một phần; chưa thể coi đã đọc hết video'}

# Form persistence helpers kept separate from the native wizard's orchestration.
import copy
from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import QPlainTextEdit, QComboBox, QFileDialog
from autodub import guided_script_draft as D

class _DraftTask(QThread):
    completed = Signal(object)

    def __init__(self, action, parent):
        super().__init__(parent)
        self.action = action

    def run(self):
        try:
            self.completed.emit((True, self.action()))
        except Exception:
            self.completed.emit((False, None))


class DraftForms:
    def _capture_table(self):
        if self._selected < 0:
            return
        while len(self._tables) <= self._selected:
            self._tables.append([])
        self._tables[self._selected] = [[self.lines.item(r, c).text() if c in (0, 1, 5)
            else self.lines.cellWidget(r, c).value() if c == 2 else self.lines.cellWidget(r, c).currentData()
            for c in range(7)] for r in range(self.lines.rowCount())]

    def _restore_table(self, rows):
        for r, cells in enumerate(rows):
            for c, value in enumerate(cells):
                if c in (0, 1, 5):
                    self.lines.item(r, c).setText(value)
                elif c == 2:
                    self.lines.cellWidget(r, c).setValue(value)
                else:
                    combo = self.lines.cellWidget(r, c)
                    if value is not None and combo.findData(value) < 0:
                        combo.addItem(value, value)
                    combo.setCurrentIndex(max(0, combo.findData(value)))

    def draft_snapshot(self):
        self._capture_table()
        variants = copy.deepcopy(getattr(self, '_variants', []))
        tables = copy.deepcopy(self._tables)
        while len(tables) < len(variants):
            tables.append([[l['role'], l['text'], l['duration_s'], None, None, '', None] for l in variants[len(tables)]['lines']])
        form = dict(brief={k: w.toPlainText() if isinstance(w, QPlainTextEdit) else w.text() for k, w in self.brief_fields.items()},
            brief_model=copy.deepcopy(getattr(self, '_generated_brief', self.brief)), variants=variants, tables=tables, selected=max(0, self._selected), page=self.navigation.currentIndex(),
            notes={k: getattr(self, k).text() for k in D.NOTES}, source=self.source_path.text(),
            asr=self.asr.isChecked(), ocr=self.ocr.isChecked(), chunk_seconds=self.chunk_seconds.value(),
            mapping=[self.mapping_table.cellWidget(r, 1).currentData() for r in range(self.mapping_table.rowCount())])
        return dict(session=copy.deepcopy(self.session), form=form, project_root=str(self.project_root.resolve()) if self.project_root else None,
            workroot=str(self._workroot) if self._workroot else None, acquisition=copy.deepcopy(self.acquisition))

    def restore_draft(self, value):
        value = D.validate(value)
        self._reset_playback()
        if value['session']:
            from autodub import guided_script_session as S
            value['session']['active_confirmations'] = []
            value['session'] = S._finish(value['session'])
        self._generation += 1
        f = value['form']
        self.rights.setChecked(False)
        self.source_path.setText(f['source'])
        self.session, self.job_result = value['session'], None
        self._workroot, self.acquisition = D.restored_acquisition(value, self.project_root)
        for k, text in f['brief'].items():
            w = self.brief_fields[k]
            w.setPlainText(text) if isinstance(w, QPlainTextEdit) else w.setText(text)
        for k, text in f['notes'].items():
            getattr(self, k).setText(text)
        self.asr.setChecked(f['asr'])
        self.ocr.setChecked(f['ocr'])
        self.chunk_seconds.setValue(f['chunk_seconds'])
        self._selected, self._tables, self._variants = -1, f['tables'], f['variants']
        self.brief = self._generated_brief = f['brief_model']
        self.variants.blockSignals(True)
        self.variants.clear()
        self.variants.addItems(['Thận trọng', 'Cân bằng', 'Mở đầu mạnh'][:len(self._variants)])
        self.variants.setCurrentIndex(f['selected'] if self._variants else -1)
        self.variants.blockSignals(False)
        self.script = None
        self.lines.setRowCount(0)
        if self._variants:
            self.choose_variant(f['selected'])
        self._mapping_base = None
        self.mapping_table.setRowCount(len(f['mapping']))
        for row, slot in enumerate(f['mapping']):
            combo = QComboBox()
            combo.addItem('Cần đọc lại Studio', None)
            if slot is not None:
                combo.addItem(slot, slot)
                combo.setCurrentIndex(1)
            self.mapping_table.setCellWidget(row, 1, combo)
        self.navigation.setCurrentIndex(f['page'])
        self.inventory_confirmed.setChecked(False)
        self._invalidate()
        self._paint_records()
        self.status.setText('Đã mở nháp. Khai lại quyền, rà lại bằng chứng/kịch bản và đọc lại mapping Studio.')

    def draft_io(self, loading):
        if self._worker is not None or self._draft_task is not None:
            return
        dialog = QFileDialog.getOpenFileName if loading else QFileDialog.getSaveFileName
        path, _ = dialog(self, 'Toàn bộ nháp local', '', 'JSON (*.json)')
        if not path:
            return
        snapshot = None if loading else self.draft_snapshot()
        generation = self._generation
        task = _DraftTask(lambda: D.load(path) if loading else D.save(D.seal(snapshot), path), self)
        self._draft_task = task
        if loading:
            self.setEnabled(False)
        def complete(result):
            if generation != self._generation:
                self.status.setText(STALE)
            elif result[0]:
                if loading:
                    self._guard(lambda: self.restore_draft(result[1]))
                else:
                    self.status.setText('Đã lưu toàn bộ nháp và lịch sử; xác nhận phải rà lại khi mở.')
            else:
                self.status.setText(ERROR)
        task.completed.connect(complete)
        task.finished.connect(self._draft_finished)
        task.start()

    def _draft_finished(self):
        task = self.sender()
        if task is self._draft_task:
            self._draft_task = None
            self.setEnabled(True)
            task.deleteLater()
        if self._pending_close:
            self._reset_playback()
            self.close()
        else:
            self.verify_playback()

    def verify_playback(self):
        from threading import Event
        from autodub import guided_script_resume as Resume
        if self._draft_task is not None or self._pending_playback is None:
            return
        request = self._pending_playback
        self._pending_playback = None
        path, identity, seconds, play = request
        if identity != self._playback_identity(path, identity[4]):
            return
        task = _DraftTask(lambda: Resume._digest(path, Event()) == identity[1:3], self)
        self._draft_task = task
        def complete(result):
            if identity != self._playback_identity(path, identity[4]):
                return
            if result == (True, True):
                self._apply_playback(request)
            else:
                self._media_error()
        task.completed.connect(complete)
        task.finished.connect(self._draft_finished)
        task.start()
