"""One owned local timing job. All Qt access stays on the GUI thread."""
import copy
import hashlib
import json
import logging
import math
import os
import threading
from pathlib import Path

from PySide6.QtCore import QThread, QTimer, QObject, QEvent, Qt
from PySide6.QtWidgets import QLabel, QComboBox, QPushButton, QHBoxLayout
from autodub import guided_script_flow_tts_fit as F
from autodub.utils import app_root, bundled_file
from . import flow_fit_copy as C


class FitJob(QThread):
    def __init__(self, args, options, parent):
        super().__init__(parent)
        self.args, self.options = args, options
        self.cancel = threading.Event()
        self.report = None

    def run(self):
        try:
            self.report = F.probe_local_draft(*self.args, **self.options,
                                             cancel_event=self.cancel)
        except Exception:
            logging.getLogger(__name__).exception("Local fit worker failed")
            self.report = {'status': 'not_evaluated', 'error': 'worker_failed'}


class OwnerCloseGuard(QObject):
    def eventFilter(self, obj, event):
        editor = self.parent()
        if event.type() == QEvent.Close and editor.fit_job is not None:
            editor.close()
            if editor._fit_closing:
                editor._fit_owner_closing = True
            event.ignore()
            return True
        return False


class FitControls:
    def setup_fit(self, layout):
        self.fit_job = None
        self._fit_binding = None
        self._fit_generation = 0
        self._fit_closing = self._fit_owner_closing = False
        self.fit_result = None
        self.fit_root = Path(app_root()).resolve()
        layout.addWidget(QLabel(C.TITLE))
        row = QHBoxLayout()
        self.fit_voice, self.fit_style = QComboBox(), QComboBox()
        for title, widget, placeholder in ((C.VOICE, self.fit_voice, C.VOICE_PLACEHOLDER),
                                           (C.STYLE, self.fit_style, C.STYLE_PLACEHOLDER)):
            label = QLabel(title)
            label.setBuddy(widget)
            row.addWidget(label)
            widget.addItem(placeholder, None)
            row.addWidget(widget)
        for label, key in C.STYLES:
            self.fit_style.addItem(label, key)
        self.fit_budget = QLabel(C.UNKNOWN)
        row.addWidget(self.fit_budget)
        layout.addLayout(row)
        actions = QHBoxLayout()
        self.fit_measure, self.fit_cancel = QPushButton(C.MEASURE), QPushButton(C.CANCEL)
        actions.addWidget(self.fit_measure)
        actions.addWidget(self.fit_cancel)
        layout.addLayout(actions)
        self.fit_status = QLabel(C.INITIAL)
        self.fit_status.setTextFormat(Qt.PlainText)
        self.fit_status.setWordWrap(True)
        self.fit_status.setMinimumHeight(self.fit_status.fontMetrics().lineSpacing() * 3)
        self.fit_status.setAccessibleName(C.TITLE)
        layout.addWidget(self.fit_status)
        caveat = QLabel(C.CAVEAT)
        caveat.setWordWrap(True)
        layout.addWidget(caveat)
        self._fit_catalog = None
        self.fit_voice.currentIndexChanged.connect(self.fit_changed)
        self.fit_style.currentIndexChanged.connect(self.fit_changed)
        self.fit_measure.clicked.connect(self.start_fit)
        self.fit_cancel.clicked.connect(lambda: self.stop_fit(C.CANCELLED))
        self.fit_timer = QTimer(self)
        self.fit_timer.setInterval(50)
        self.fit_timer.timeout.connect(self.poll_fit)
        self.fit_timer.start()
        self._fit_guard = OwnerCloseGuard(self)
        self.owner.installEventFilter(self._fit_guard)
        self.poll_fit()

    def runtime_identity(self):
        paths = [self.fit_root / 'models/vieneu' / name
                 for name in ('voices.json', 'installed_ok.json')]
        paths += [self.fit_root / '.venv-vieneu' /
                  ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'),
                  Path(bundled_file('autodub', 'speech', 'tts', 'vieneu_worker.py'))]
        return tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in paths)

    def fit_snapshot(self):
        self.fresh_working()
        if self.is_dirty() or self._fit_closing:
            raise ValueError('unapplied')
        voice, style = self.fit_voice.currentData(), self.fit_style.currentData()
        if not voice or not style:
            raise ValueError('selection')
        req = F.fit_request(self.draft, self.envelope['preview'], self.owner.session,
            self.attachment, self.owner._read_brief(), **self.draft_options(),
            line_id=self._selected_id, voice=voice, style=style)
        return copy.deepcopy((req, self._dependencies(), self.runtime_identity()))

    def fit_changed(self, *_):
        self.stop_fit(C.DIRTY if self.is_dirty() else C.STALE)
        self.update_fit_enabled()

    def stop_fit(self, message=C.STALE):
        self._fit_generation += 1
        self.fit_result = None
        self._fit_binding = None
        if self.fit_job is not None:
            self.fit_job.cancel.set()
        self.fit_status.setText(message)
        self.update_fit_enabled()

    def update_fit_enabled(self):
        try:
            self.fit_snapshot()
            eligible = True
        except Exception:  # Invalid or stale inputs must disable measurement without a polling toast.
            eligible = False
        if not eligible and self._fit_catalog is not None and not self.is_dirty():
            try:
                self.runtime_identity()
            except OSError:
                self.fit_result = None
                self.fit_status.setText(C.MISSING)
        self.fit_measure.setEnabled(eligible and self.fit_job is None)
        self.fit_cancel.setEnabled(self.fit_job is not None and not self.fit_job.cancel.is_set())
        line = self.selected_line()
        budget = line.get('duration_s') if line else None
        self.fit_budget.setText(C.BUDGET.format(budget=budget) if
            type(budget) in (int, float) and math.isfinite(budget) and budget > 0 else C.UNKNOWN)

    def refresh_catalog(self):
        path = self.fit_root / 'models/vieneu/voices.json'
        try:
            raw = path.read_bytes()
            identity = (str(path), hashlib.sha256(raw).hexdigest())
            if identity == self._fit_catalog:
                return
            catalog = json.loads(raw)
            if not isinstance(catalog, list) or not catalog or any(
                not isinstance(v, dict) or not isinstance(v.get('name'), str) or
                not v['name'].strip() or not isinstance(v.get('label', v['name']), str)
                for v in catalog):
                raise ValueError('catalog')
            if len({v['name'] for v in catalog}) != len(catalog):
                raise ValueError('duplicate voice')
            current = self.fit_voice.currentData()
            self.fit_voice.blockSignals(True)
            self.fit_voice.clear()
            self.fit_voice.addItem(C.VOICE_PLACEHOLDER, None)
            for voice in catalog:
                self.fit_voice.addItem(voice.get('label', voice['name']), voice['name'])
            self.fit_voice.setCurrentIndex(max(0, self.fit_voice.findData(current)))
            self.fit_voice.blockSignals(False)
            self._fit_catalog = identity
            self.stop_fit(C.STALE if current else C.INITIAL)
        except (OSError, ValueError, TypeError, KeyError):
            self.fit_voice.blockSignals(True)
            self.fit_voice.clear()
            self.fit_voice.addItem(C.VOICE_PLACEHOLDER, None)
            self.fit_voice.blockSignals(False)
            self._fit_catalog = None
            self.stop_fit(C.CATALOG)

    def start_fit(self):
        if self.fit_job is not None:
            return
        self.refresh_catalog()
        try:
            binding = self.fit_snapshot()
        except Exception:  # Revalidate eligibility instead of launching a job with stale inputs.
            self.update_fit_enabled()
            return
        self._fit_binding = binding
        self.fit_result = None
        self._fit_launch_generation = self._fit_generation
        args = copy.deepcopy((self.draft, self.envelope['preview'], self.owner.session,
                              self.attachment, self.owner._read_brief()))
        opts = dict(self.draft_options(), line_id=self._selected_id,
                    voice=self.fit_voice.currentData(), style=self.fit_style.currentData(),
                    root=self.fit_root, timeout_s=80)
        self.fit_job = FitJob(args, opts, self)
        self.fit_status.setText(C.PENDING)
        self.fit_job.start()
        self.update_fit_enabled()

    def poll_fit(self):
        self.refresh_catalog()
        if self._fit_binding is not None:
            try:
                if self.fit_snapshot() != self._fit_binding:
                    self.stop_fit()
            except Exception:  # A missing current binding cancels work and discards its stale result.
                self.stop_fit()
        job = self.fit_job
        if job is not None and job.isFinished() and job.wait(0):
            # Zero-time join also covers Qt thread-local teardown without blocking UI.
            self.fit_job = None
            if self._fit_binding is not None and self._fit_launch_generation == self._fit_generation:
                try:
                    binding = self.fit_snapshot()
                    if binding != self._fit_binding:
                        raise ValueError('stale')
                    report = F.require_current_fit(job.report, binding[0])
                    duration, over = report.get('duration_s'), report.get('overrun_s')
                    budget = binding[0]['budget_s']
                    if report['status'] in ('measured_fit', 'measured_overrun'):
                        if (type(duration) not in (int, float) or not math.isfinite(duration)
                            or duration <= 0 or type(over) not in (int, float)
                            or not math.isfinite(over) or over != max(0, duration-budget)):
                            raise ValueError('invalid measurement')
                        self.fit_result = report
                        fmt = lambda n: f'{n:.2f}'.rstrip('0').rstrip('.').replace('.', ',')
                        self.fit_status.setText((C.FIT if duration <= budget else C.OVER).format(
                            duration=fmt(duration), budget=fmt(budget), overrun=fmt(over)))
                    else:
                        error = report.get('error') or ''
                        self.fit_status.setText(C.TIMEOUT if 'timeout' in error else
                            C.MISSING if 'not_installed' in error else C.ERROR)
                except Exception:
                    logging.getLogger(__name__).exception("Local fit result validation failed")
                    self.fit_result = None
                    self.fit_status.setText(C.ERROR)
            job.deleteLater()
            if self._fit_closing:
                owner_close = self._fit_owner_closing
                self._fit_closing = False
                self.reject()
                if owner_close:
                    self.owner.close()
        self.update_fit_enabled()

    def defer_fit_close(self):
        if self.fit_job is None:
            return False
        self._fit_closing = True
        self.stop_fit(C.CANCELLED)
        return True
