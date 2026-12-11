"""Working-draft UI, isolated from the read-only preview projection."""
import copy
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QLabel, QPushButton, QTextEdit, QTableWidget,
    QTableWidgetItem, QAbstractItemView, QMessageBox, QFileDialog, QHBoxLayout, QWidget, QVBoxLayout)
from . import flow_draft_adapter as A, flow_draft_copy as D
from .flow_draft_file import save_new_draft


from .flow_fit_controls import FitControls


class WorkingDraftEditor(FitControls):
    def setup_draft(self, layout):
        self.draft = None
        self._draft_binding = None
        self._selected_id = self._expected_hash = None
        self._saving = False
        self._draft_invalid = False
        self.create_draft = QPushButton(D.CREATE)
        layout.addWidget(self.create_draft)
        self.draft_group = QWidget()
        layout.addWidget(self.draft_group)
        layout = QVBoxLayout(self.draft_group)
        layout.setContentsMargins(0, 0, 0, 0)
        self.draft_group.hide()
        self.draft_title = QLabel(D.TITLE)
        layout.addWidget(self.draft_title)
        self.draft_status = QLabel(D.WARNING)
        self.draft_status.setTextFormat(Qt.PlainText)
        self.draft_status.setWordWrap(True)
        layout.addWidget(self.draft_status)
        self.draft_table = QTableWidget(0, 4)
        self.draft_table.setHorizontalHeaderLabels(D.HEADERS)
        self.draft_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.draft_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.draft_table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.draft_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.draft_table)
        self.text_label = QLabel(D.TEXT)
        layout.addWidget(self.text_label)
        self.draft_text = QTextEdit()
        self.draft_text.setAcceptRichText(False)
        self.draft_text.setMaximumHeight(112)
        self.text_label.setBuddy(self.draft_text)
        layout.addWidget(self.draft_text)
        self.diff = QLabel('')
        self.diff.setTextFormat(Qt.PlainText)
        self.diff.setWordWrap(True)
        layout.addWidget(self.diff)
        self.setup_fit(layout)
        self.apply_draft = QPushButton(D.APPLY)
        self.cancel_draft = QPushButton(D.CANCEL)
        self.save_draft = QPushButton(D.SAVE)
        actions = QHBoxLayout()
        for w in (self.apply_draft, self.cancel_draft, self.save_draft): actions.addWidget(w)
        layout.addLayout(actions)
        note = QLabel(D.NOTE)
        note.setWordWrap(True)
        layout.addWidget(note)
        self.create_draft.clicked.connect(self.create_working)
        self.apply_draft.clicked.connect(self.apply_working)
        self.cancel_draft.clicked.connect(self.cancel_working)
        self.save_draft.clicked.connect(self.save_working)
        self.draft_table.currentCellChanged.connect(self.select_working)
        self.draft_text.textChanged.connect(self.update_diff)
        self.draft_text.textChanged.connect(self.fit_changed)
        self.disable_working()

    def draft_args(self):
        return (self.envelope, self.owner.session, self.attachment, self.owner._read_brief())

    def draft_options(self):
        return dict(intent='brand_rewrite', fill_content=self.mode.currentIndex() == 1)

    def fresh_working(self):
        if self._draft_invalid or self._draft_binding != self._dependencies():
            raise ValueError('stale parents')
        return A.present_working_draft(self.draft, *self.draft_args(), **self.draft_options())

    def disable_working(self):
        self.stop_fit()
        self.draft_table.blockSignals(True)
        self.draft_table.setRowCount(0)
        self.draft_table.blockSignals(False)
        self.draft_text.blockSignals(True)
        self.draft_text.clear()
        self.draft_text.blockSignals(False)
        self.diff.clear()
        for w in (self.draft_table, self.draft_text, self.apply_draft, self.cancel_draft, self.save_draft):
            w.setEnabled(False)

    def validate_working(self):
        if self.draft is None: return
        try:
            self.fresh_working()
        except (ValueError, TypeError, KeyError, RecursionError):
            self._draft_invalid = True
            self.disable_working()
            self.draft_status.setText(D.BLOCKED)

    def create_working(self):
        if self.draft is not None: return
        try:
            self.draft = A.create_working_draft(*self.draft_args(), **self.draft_options())
            self._draft_binding = copy.deepcopy(self._dependencies())
            self.render_working()
            self.draft_group.show()
            self.diff.setText(D.CREATED)
            self.create_draft.setEnabled(False)
        except (ValueError, TypeError, KeyError, RecursionError):
            self._draft_invalid = True
            self.disable_working()
            self.draft_status.setText(D.BLOCKED)

    def render_working(self):
        fresh = self.fresh_working()
        self.draft_table.blockSignals(True)
        self.draft_table.setRowCount(len(fresh['lines']))
        for i, line in enumerate(fresh['lines']):
            values = (line['line_id'], f"{line['role']} / {line['duration_s']}s",
                      line['text'], D.CONTENT_REQUIRED if line['content_required'] else D.WARNING)
            for j, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.UserRole, line['line_id'])
                self.draft_table.setItem(i, j, item)
        self.draft_table.blockSignals(False)
        self.draft_table.resizeColumnsToContents()
        self.draft_table.setEnabled(True)
        self.save_draft.setEnabled(True)
        self.draft_status.setText(D.WARNING + '\n' + str(fresh['validation_errors']) +
                                  '\n' + D.AUDIT.format(count=len(fresh['edits'])))

    def selected_line(self):
        return next((x for x in self.draft['lines'] if x['line_id'] == self._selected_id), None) if self.draft else None

    def is_dirty(self):
        line = self.selected_line()
        return line is not None and self.draft_text.isEnabled() and self.draft_text.toPlainText() != line['text']

    def discard_question(self):
        box = QMessageBox(self)
        box.setText(D.DIRTY)
        discard = box.addButton(D.DISCARD, QMessageBox.DestructiveRole)
        keep = box.addButton(D.KEEP, QMessageBox.RejectRole)
        box.setDefaultButton(keep)
        box.exec()
        return box.clickedButton() == discard

    def cancel_working(self):
        if self.is_dirty() and not self.discard_question(): return False
        line = self.selected_line()
        if line:
            self.draft_text.setPlainText(line['text'])
            self.diff.setText(D.DISCARDED)
        return True

    def select_working(self, row, col, previous_row, previous_col):
        if row < 0: return
        if self.is_dirty() and not self.cancel_working():
            self.draft_table.blockSignals(True)
            self.draft_table.setCurrentCell(previous_row, max(previous_col, 0))
            self.draft_table.blockSignals(False)
            return
        try:
            fresh = self.fresh_working()
            self.stop_fit()
            self._selected_id = self.draft_table.item(row, 0).data(Qt.UserRole)
            line = next(x for x in fresh['lines'] if x['line_id'] == self._selected_id)
            self._expected_hash = fresh['draft_hash']
            self.draft_text.setEnabled(True)
            self.draft_text.setPlainText(line['text'])
            self.text_label.setText(D.LINE_TEXT.format(line_id=self._selected_id))
            self.apply_draft.setEnabled(True)
            self.cancel_draft.setEnabled(True)
        except (ValueError, TypeError, KeyError, StopIteration): self.validate_working()

    def update_diff(self):
        line = self.selected_line()
        if line:
            self.diff.setText(D.DIFF.format(before=line['text'] or D.EMPTY_TEXT,
                after=self.draft_text.toPlainText() or D.EMPTY_TEXT))

    def apply_working(self):
        try:
            self.fresh_working()
            self.draft = A.edit_working_line(self.draft, *self.draft_args(), **self.draft_options(),
                line_id=self._selected_id, text=self.draft_text.toPlainText(), expected_draft_hash=self._expected_hash)
            self._expected_hash = self.draft['draft_hash']
            self.render_working()
            self.fit_changed()
            self.diff.setText(D.APPLIED)
        except (ValueError, TypeError, KeyError, RecursionError):
            self._draft_invalid = True
            self.disable_working()
            self.draft_status.setText(D.BLOCKED)

    def save_payload(self):
        self.fresh_working()
        return A.prepare_working_draft_save(self.draft, *self.draft_args(), **self.draft_options())

    def save_working(self):
        if self._saving: return
        if self.is_dirty():
            self.diff.setText(D.PENDING)
            return
        self._saving = True
        self.save_draft.setEnabled(False)
        try:
            self.save_payload()
            path, _ = QFileDialog.getSaveFileName(self, D.SAVE, '', 'JSON (*.json)',
                options=QFileDialog.DontConfirmOverwrite)
            if not path: return
            payload = self.save_payload()
            save_new_draft(payload, path, self.save_payload)
            self.diff.setText(D.SAVE + ' · ' + path)
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self.diff.setText(D.SAVE_ERROR)
        finally:
            self._saving = False
            self.save_draft.setEnabled(self.draft is not None)
            self.validate_working()

    def reject(self):
        if self.is_dirty() and not self.cancel_working(): return
        if self.defer_fit_close(): return
        super().reject()

    def closeEvent(self, event):
        if self.is_dirty() and not self.cancel_working():
            event.ignore()
            return
        if self.defer_fit_close():
            event.ignore()
            return
        super().closeEvent(event)
