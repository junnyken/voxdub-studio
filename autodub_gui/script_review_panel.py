"""Local VG QWidget. Host supplies real Studio project/assets, owns handoff.

No file watching: loaded JSON is a detached snapshot. Host must call defer_close
before closing and shutdown before destruction. No providers, playback or export.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QPlainTextEdit, QPushButton, QTabWidget, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget)

from autodub.script_evidence import validate_evidence
from autodub.script_review import build_review, approve_review
from autodub.script_template_adapter import adapt_reviewed_script
from . import script_review_copy as C

MAX_JSON_BYTES = 2 * 1024 * 1024


def _parse(text):
    if len(text.encode('utf-8')) > MAX_JSON_BYTES:
        raise ValueError(C.TOO_LARGE)
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError('duplicate JSON key: ' + key)
            value[key] = item
        return value
    def constant(value):
        raise ValueError('nonfinite JSON: ' + value)
    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def _dump(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


class _Worker(QThread):
    result = Signal(object)

    def __init__(self, job, parent):
        super().__init__(parent)
        self.job = job
        self.payload = None

    def run(self):
        try:
            self.payload = (True, self.job())
        except Exception as exc:
            self.payload = (False, str(exc))
        self.result.emit(self.payload)


class ScriptReviewPanel(QWidget):
    handoff_ready = Signal(object)

    def __init__(self, parent=None, *, base_project_provider=None, reviewer=''):
        super().__init__(parent)
        self.base_project_provider = base_project_provider
        self._worker = None
        self._generation = 0
        self._closing = False
        self._updating = False
        self.report = self.approval = self.adapted = None
        self._script = None
        self._review_inputs = None
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(C.TITLE))
        for text in (C.SNAPSHOT, C.LIMITS):
            label = QLabel(text)
            label.setWordWrap(True)
            layout.addWidget(label)
        self.evidence_limits = QLabel()
        self.evidence_limits.setWordWrap(True)
        layout.addWidget(self.evidence_limits)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)
        self.editors = {}
        for key, title in C.FIELDS.items():
            page = QWidget()
            box = QVBoxLayout(page)
            button = QPushButton(C.LOAD)
            button.clicked.connect(lambda checked=False, k=key: self.pick_json(k))
            box.addWidget(button)
            editor = QPlainTextEdit()
            editor.setAccessibleName(title)
            editor.textChanged.connect(self._changed)
            self.editors[key] = editor
            box.addWidget(editor)
            if key == 'grounding':
                label = QLabel(C.GROUNDING)
                label.setWordWrap(True)
                box.addWidget(label)
            self.tabs.addTab(page, title)
        self.lines = QTableWidget(0, 4)
        self.lines.setHorizontalHeaderLabels(C.HEADERS)
        self.lines.cellChanged.connect(self._line_changed)
        self.tabs.addTab(self.lines, 'Dòng kịch bản')
        self.evidence_table = QTableWidget(0, 5)
        self.evidence_table.setHorizontalHeaderLabels(C.EVIDENCE_HEADERS)
        self.tabs.addTab(self.evidence_table, 'Nguồn đã nạp')
        self.mapping = QPlainTextEdit()
        self.mapping.setPlaceholderText(C.MAPPING)
        self.mapping.setAccessibleName(C.MAPPING)
        self.mapping.textChanged.connect(self._changed)
        self.tabs.addTab(self.mapping, 'Ánh xạ slot')
        self.reviewer = QLineEdit(reviewer)
        self.reviewer.setPlaceholderText(C.REVIEWER)
        self.reviewer.setAccessibleName(C.REVIEWER)
        self.note = QLineEdit()
        self.note.setPlaceholderText(C.NOTE)
        self.note.setAccessibleName(C.NOTE)
        for field in (self.reviewer, self.note):
            field.textChanged.connect(self._changed)
            layout.addWidget(field)
        row = QHBoxLayout()
        for attr, text, action in [('review_button', C.REVIEW, self.review),
                ('approve_button', C.APPROVE, self.approve),
                ('handoff_button', C.HANDOFF, self.handoff)]:
            button = QPushButton(text)
            button.clicked.connect(action)
            setattr(self, attr, button)
            row.addWidget(button)
        layout.addLayout(row)
        self.status = QLabel(C.EMPTY)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        layout.addWidget(self.output)
        QApplication.instance().aboutToQuit.connect(self.shutdown)
        self._buttons()

    def _buttons(self):
        idle = not self.is_running() and not self._closing
        self.review_button.setEnabled(idle)
        self.approve_button.setEnabled(idle and self.report is not None and
            self.report.get('status') == 'ready_for_user_review' and
            bool(self.reviewer.text().strip()) and bool(self.note.text().strip()))
        self.handoff_button.setEnabled(idle and self.approval is not None)

    def _changed(self):
        if self._updating:
            return
        self._generation += 1
        self.report = self.approval = self.adapted = self._review_inputs = None
        self.output.clear()
        self.status.setText(C.STALE)
        self._buttons()

    def pick_json(self, key):
        path, _ = QFileDialog.getOpenFileName(self, C.LOAD, '', 'JSON (*.json)')
        if path:
            self.load_json(key, path)

    def load_json(self, key, path):
        if self.is_running():
            self.status.setText(C.BUSY)
            return
        if key not in self.editors:
            raise ValueError('unknown input')
        self._changed()
        def read():
            with Path(path).open('rb') as stream:
                data = stream.read(MAX_JSON_BYTES + 1)
            if len(data) > MAX_JSON_BYTES:
                raise ValueError(C.TOO_LARGE)
            value = _parse(data.decode('utf-8-sig'))
            if key == 'evidence':
                validate_evidence(value)
            return value
        self._start(read, lambda value: self._loaded(key, value))

    def _loaded(self, key, value):
        self.editors[key].setPlainText(_dump(value))
        self._refresh_views(key, value)

    def set_inputs(self, script, brief, evidence, grounding):
        """Caller convenience; JSON roundtrip detaches supplied mutable objects."""
        for key, value in zip(C.FIELDS, (script, brief, evidence, grounding)):
            text = _dump(value)
            _parse(text)
            self.editors[key].setPlainText(text)
            self._refresh_views(key, _parse(text))

    def _refresh_views(self, key, value):
        if key == 'script':
            self._script = copy.deepcopy(value)
            lines = value.get('lines', []) if isinstance(value, dict) else []
            self._updating = True
            try:
                self.lines.setRowCount(len(lines))
                for i, line in enumerate(lines):
                    for col, text in enumerate((i, line.get('role'), line.get('duration_s'), line.get('text'))):
                        item = QTableWidgetItem(str(text))
                        if col != 3:
                            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                        self.lines.setItem(i, col, item)
            finally:
                self._updating = False
        elif key == 'evidence':
            bundle = validate_evidence(value)
            self.evidence_table.setRowCount(len(bundle.records))
            for i, record in enumerate(bundle.records):
                for col, text in enumerate((record.source_id + ' / ' + record.record_id,
                        record.type, f'{record.start}–{record.end}', record.quality, record.text or '')):
                    item = QTableWidgetItem(text)
                    item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.evidence_table.setItem(i, col, item)
            self.evidence_limits.setText('\n'.join(bundle.limitations))

    def _line_changed(self, row, column):
        if self._updating or column != 3:
            return
        # Parse current JSON so table edits never overwrite unseen editor changes.
        try:
            script = _parse(self.editors['script'].toPlainText())
            if script != self._script:
                raise ValueError(C.SCRIPT_CHANGED)
            script['lines'][row]['text'] = self.lines.item(row, column).text()
            self.editors['script'].setPlainText(_dump(script))
            self._refresh_views('script', script)
        except Exception as exc:
            self._changed()
            self.status.setText(C.ERROR + str(exc))

    def _inputs(self):
        values = tuple(_parse(self.editors[key].toPlainText()) for key in C.FIELDS)
        self._refresh_views('script', values[0])
        self._refresh_views('evidence', values[2])
        return values

    def review(self):
        if self.is_running():
            return
        self._changed()
        try:
            values = self._inputs()
        except Exception as exc:
            self.status.setText(C.ERROR + str(exc))
            return
        def accept(report):
            self.report = report
            self._review_inputs = copy.deepcopy(values)
            self.output.setPlainText(_dump(report))
            self.status.setText(C.READY if report['status'] == 'ready_for_user_review' else C.BLOCKED)
        self._start(lambda: build_review(*values), accept)

    def approve(self):
        if self.is_running():
            return
        if not self.report or self.report.get('status') != 'ready_for_user_review':
            self.status.setText(C.NEED_REVIEW)
            return
        reviewer, note = self.reviewer.text(), self.note.text()
        if not reviewer.strip() or not note.strip():
            self.status.setText(C.IDENTITY)
            return
        values, report = copy.deepcopy(self._review_inputs), copy.deepcopy(self.report)
        def accept(approval):
            self.approval = approval
            self.output.setPlainText(_dump(approval))
            self.status.setText(C.APPROVED)
        self._start(lambda: approve_review(report, *values[:3], reviewer=reviewer, note=note), accept)

    def handoff(self):
        if self.is_running():
            return
        if self.approval is None:
            self.status.setText(C.NEED_APPROVAL)
            return
        self.adapted = None
        try:
            if not self.base_project_provider:
                raise ValueError(C.MISSING_BASE)
            project, root = self.base_project_provider()
            if not project or root is None:
                raise ValueError(C.MISSING_BASE)
            project = copy.deepcopy(project)
            mapping = _parse(self.mapping.toPlainText())
            values, approval = copy.deepcopy(self._review_inputs), copy.deepcopy(self.approval)
        except Exception as exc:
            self.status.setText(C.ERROR + str(exc))
            return
        def accept(result):
            self.adapted = result
            self.status.setText(C.DONE)
            self.output.setPlainText(_dump(result['mapping_manifest']))
            self.handoff_ready.emit(copy.deepcopy(result))
        self._start(lambda: adapt_reviewed_script(*values[:3], approval, project,
                    mapping, asset_root=root), accept)

    def _start(self, job, accept):
        if self.is_running() or self._closing:
            return
        generation = self._generation
        worker = _Worker(job, self)
        self._worker = worker
        self.status.setText(C.BUSY)
        def finished():
            self._worker = None
            if not self._closing and generation == self._generation:
                ok, payload = worker.payload
                if ok:
                    try:
                        accept(payload)
                    except Exception as exc:
                        self.status.setText(C.ERROR + str(exc))
                else:
                    self.status.setText(C.ERROR + payload)
            self._buttons()
            worker.deleteLater()
        worker.finished.connect(finished)
        worker.start()
        self._buttons()

    def is_running(self):
        return self._worker is not None

    def defer_close(self):
        if self.is_running():
            self.status.setText(C.BUSY)
            return True
        return False

    def shutdown(self):
        self._closing = True
        if self._worker:
            self._worker.wait()

    def closeEvent(self, event):
        if self.defer_close():
            event.ignore()
        else:
            super().closeEvent(event)
