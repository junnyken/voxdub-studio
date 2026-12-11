"""Bounded local CLI preview viewer. Historical attestation confers no approval."""
import copy
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QTableWidget, QTableWidgetItem, QAbstractItemView,
    QFileDialog, QHeaderView)

from autodub.guided_script_flow_cli import _object
from autodub.guided_script_flow import flow_readiness
from autodub.guided_script_flow_presentation import present_flow_import
from autodub import guided_script_session as S
from . import flow_preview_copy as C
from . import tokens
from .flow_draft_editor import WorkingDraftEditor


class FlowPreviewDialog(WorkingDraftEditor, QDialog):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.envelope = self.attachment = None
        self._binding = None
        self.setWindowTitle(C.TITLE)
        self.resize(1040, 660)
        layout = QVBoxLayout(self)
        for text in (C.TITLE, C.LIMITS):
            label = QLabel(text)
            label.setTextFormat(Qt.PlainText)
            label.setWordWrap(True)
            layout.addWidget(label)
        controls = QHBoxLayout()
        self.load = QPushButton(C.LOAD)
        self.mode = QComboBox()
        self.mode.addItems(C.MODES)
        self.mode.setAccessibleName('Chế độ preview do người dùng chọn')
        self.check = QPushButton(C.CHECK)
        for widget in (self.load, self.mode, self.check):
            controls.addWidget(widget)
        layout.addLayout(controls)
        self.status = QLabel(C.EMPTY)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setAccessibleName('Trạng thái kiểm tra preview')
        layout.addWidget(self.status)
        self.table = QTableWidget(0, len(C.HEADERS))
        self.table.setHorizontalHeaderLabels(C.HEADERS)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setWordWrap(True)
        self.table.setTextElideMode(Qt.ElideNone)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.setAccessibleName(C.TITLE)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setStyleSheet(f"""
            QTableWidget:focus {{ border: 1px solid {tokens.BORDER_ACTIVE}; }}
            QHeaderView::section {{ color: {tokens.TEXT_SECONDARY}; }}
        """)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setMinimumSectionSize(56)
        header.setStretchLastSection(False)
        for col, width in enumerate((56, 200, 180, 164, 360, 200, 180)):
            self.table.setColumnWidth(col, width)
            self.table.horizontalHeaderItem(col).setToolTip(C.HEADERS[col])
        self.table.verticalHeader().setMinimumSectionSize(44)
        header.sectionResized.connect(self._resize_rows)
        layout.addWidget(self.table, 1)
        self.setup_draft(layout)
        back = QPushButton('Quay lại')
        back.clicked.connect(self.reject)
        layout.addWidget(back)
        self.setTabOrder(self.load, self.mode)
        self.setTabOrder(self.mode, self.check)
        self.setTabOrder(self.check, self.table)
        self.setTabOrder(self.table, back)
        self.load.clicked.connect(self.load_file)
        self.check.clicked.connect(self.revalidate)
        self.mode.currentIndexChanged.connect(self.revalidate)
        # Covers changes from existing wizard actions, including draft restore.
        self.watch = QTimer(self)
        self.watch.setInterval(150)
        self.watch.timeout.connect(self._watch)
        self.watch.start()

    def _dependencies(self):
        return (self.owner.session, self.owner._read_brief(), self.mode.currentIndex(),
                self.attachment, self.envelope)

    def _watch(self):
        self.validate_working()
        try:
            changed = self._binding != self._dependencies()
        except Exception:  # Unreadable dependencies force revalidation so stale preview rows are cleared.
            changed = True
        if changed:
            self.revalidate()

    def load_file(self):
        path, _ = QFileDialog.getOpenFileName(self, C.LOAD, '', 'Preview (*.json)')
        if not path:
            self.revalidate()  # Cancel cannot retain stale rows.
            return
        self.import_path(path)

    def import_path(self, path):
        self.table.setRowCount(0)
        self.envelope = self.attachment = None
        try:
            self.envelope = _object(Path(path))
            # Accept only historical sidecar with a VALID CURRENT session binding.
            # No attest_flow_import call, source execution, confirmation or rebind.
            candidate = self.envelope.get('attachment')
            state = flow_readiness(self.owner.session, candidate)
            if state['readiness'] == 'review_required':
                self.attachment = copy.deepcopy(candidate)
            else:
                self._blocked(state['reasons'])
                return
            self.revalidate()
        except (OSError, ValueError, TypeError, KeyError, RecursionError):
            self.envelope = self.attachment = None
            self.status.setText(C.ERROR)

    def _blocked(self, reasons):
        self.table.setRowCount(0)
        self.status.setText('\n'.join(r + ' · ' + C.REASONS.get(r, C.READY if r in
            ('import_attestation_only', 'artifact_has_no_verified_source_identity') else 'Kiểm tra đầu vào hiện tại.') for r in reasons))

    def revalidate(self, *_):
        self.validate_working()
        self.table.setRowCount(0)
        if self.envelope is None:
            self.status.setText(C.EMPTY)
            return
        try:
            self._binding = copy.deepcopy(self._dependencies())
            # Recheck historical binding even when the previous state was unavailable.
            candidate = self.envelope.get('attachment')
            state = flow_readiness(self.owner.session, candidate)
            if state['readiness'] != 'review_required':
                self.attachment = None
                self._blocked(state['reasons'])
                return
            self.attachment = copy.deepcopy(candidate)
            result = present_flow_import(self.envelope, self.owner.session,
                self.attachment, self.owner._read_brief(), intent='brand_rewrite',
                fill_content=self.mode.currentIndex() == 1)
            self._blocked(result['reasons'])
            if result['readiness'] != 'review_required':
                return
            self.status.setText(C.READY + '\n' + ' · '.join(result['reasons']))
            for row in result['rows']:
                i = self.table.rowCount()
                self.table.insertRow(i)
                values = [row['index'], row['role'] + ' / ' + str(row['generator_role']),
                          row['evidence_status'], row['duration_s'], row['text'],
                          C.CONTENT_REQUIRED if row['content_required'] else '—',
                          ', '.join(row.get('brief_references', []) )]
                for col, value in enumerate(values):
                    item = QTableWidgetItem(str(value))
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignTop)
                    detail = str(value)
                    if col == 5:
                        detail = (f"content_required: {row['content_required']}\n"
                                  f"content_reason: {row.get('content_reason', 'content_required')}")
                    item.setToolTip(detail)
                    item.setData(Qt.AccessibleDescriptionRole, detail)
                    self.table.setItem(i, col, item)
            self._resize_rows()
            QTimer.singleShot(0, self._resize_rows)
        except (ValueError, TypeError, KeyError, RecursionError):
            self._blocked(['invalid_import_or_session'])

    def _resize_rows(self, *_):
        self.table.resizeRowsToContents()
        # The shared theme adds cell padding. Qt's wrapped size hint can omit
        # the final line with that padding, so reserve two font lines as well.
        padding = self.table.fontMetrics().lineSpacing() * 2
        for row in range(self.table.rowCount()):
            self.table.setRowHeight(row, self.table.rowHeight(row) + padding)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._resize_rows()

    def showEvent(self, event):
        self.revalidate()
        super().showEvent(event)
