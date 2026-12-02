"""Small JSON storyboard editor shared with the official CLI renderer."""
from __future__ import annotations

import json
import copy
import logging
from pathlib import Path

from PySide6.QtCore import QThread, Signal, Slot
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QApplication, QProgressBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from autodub.utils import save_json_atomic
from storyboard_renderer import render_storyboard, validate_storyboard_timing

logger = logging.getLogger(__name__)
# [ĐỀ XUẤT — chờ duyệt] New lifecycle/status copy, centralized here.
RENDERING = "Đang render preview…"
WAITING = "Đang render preview; chờ hoàn tất trước khi thoát."


class StoryboardRenderWorker(QThread):
    succeeded = Signal(dict)
    failed = Signal(str)

    def __init__(self, path, output, asset_root, parent=None):
        super().__init__(parent)
        self.path, self.output, self.asset_root = path, output, asset_root

    def run(self):
        try:
            result = render_storyboard(self.path, self.output, asset_root=self.asset_root)
        except Exception as exc:
            logger.exception("Storyboard preview failed")
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)


class StoryboardEditorPage(QWidget):
    """Edit shared storyboard.v1 JSON without hand-editing files."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path: str | None = None
        self._payload: dict = {}
        self._worker = None
        self._closing = False
        self._build()
        QApplication.instance().aboutToQuit.connect(self.shutdown)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        title = QLabel("Storyboard Editor")
        title.setObjectName("pageTitle")
        root.addWidget(title)
        self.hint = QLabel("Mở storyboard JSON để chỉnh scene; renderer CLI dùng cùng schema.")
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)
        actions = QHBoxLayout()
        self.open_button = QPushButton("Mở storyboard")
        self.open_button.clicked.connect(self.open_file)
        self.save_button = QPushButton("Lưu storyboard")
        self.save_button.clicked.connect(self.save_file)
        self.render_button = QPushButton("Render preview")
        self.render_button.clicked.connect(self.render)
        for button in (self.open_button, self.save_button, self.render_button):
            actions.addWidget(button)
        actions.addStretch()
        root.addLayout(actions)
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Scene", "Role", "Duration (s)", "Start (s)", "End (s)", "Asset", "Voiceover"])
        self.table.horizontalHeader().setStretchLastSection(True)
        root.addWidget(self.table, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        root.addWidget(self.progress)

    def load_payload(self, payload: dict, path: str | None = None) -> None:
        if self._worker is not None:
            return
        self._payload = copy.deepcopy(payload)
        self._path = path
        scenes = self._payload.get("storyboard", self._payload).get("scenes") or []
        self.table.setRowCount(len(scenes))
        for row, scene in enumerate(scenes):
            values = [scene.get("scene_id", f"scene_{row+1:03d}"),
                      scene.get("role", ""), str(scene.get("duration_s", 0)),
                      str(scene.get("clip_start_s", 0)), str(scene.get("clip_end_s") if scene.get("clip_end_s") is not None else ""),
                      scene.get("asset", scene.get("source_video", "")),
                      scene.get("voiceover", "")]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.hint.setText(f"Đang mở {path or 'storyboard mới'} — {len(scenes)} scene")

    def _read_payload(self) -> dict:
        payload = copy.deepcopy(self._payload)
        board = payload.get("storyboard", payload)
        scenes = board.setdefault("scenes", [])
        for row in range(self.table.rowCount()):
            scene = scenes[row] if row < len(scenes) else {}
            scene["scene_id"] = self.table.item(row, 0).text()
            scene["role"] = self.table.item(row, 1).text()
            scene["duration_s"] = float(self.table.item(row, 2).text())
            scene["clip_start_s"] = float(self.table.item(row, 3).text() or 0)
            clip_end = self.table.item(row, 4).text().strip()
            if clip_end:
                scene["clip_end_s"] = float(clip_end)
            else:
                scene.pop("clip_end_s", None)
            scene["asset"] = self.table.item(row, 5).text().strip()
            scene["voiceover"] = self.table.item(row, 6).text()
        board["duration_s"] = sum(float(s.get("duration_s") or 0) for s in scenes)
        validate_storyboard_timing(board)
        json.dumps(payload, allow_nan=False)
        return payload

    def open_file(self) -> None:
        if self._worker is not None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Mở storyboard", "", "JSON (*.json)")
        if not path:
            return
        try:
            self.load_payload(json.loads(Path(path).read_text(encoding="utf-8")), path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            QMessageBox.critical(self, "Không mở được", str(exc))

    def save_file(self) -> bool:
        if self._worker is not None:
            return False
        path = self._path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Lưu storyboard", "storyboard.json", "JSON (*.json)")
        if not path:
            return False
        try:
            payload = self._read_payload()
            save_json_atomic(payload, path)
            self._payload = payload
            self._path = path
            self.hint.setText(f"Đã lưu {path}")
            return True
        except (OSError, ValueError, RuntimeError) as exc:
            QMessageBox.critical(self, "Không lưu được", str(exc))
            return False

    def render(self) -> None:
        if self._worker is not None or not self.save_file():
            return
        asset_root = QFileDialog.getExistingDirectory(self, "Chọn thư mục asset được duyệt")
        if not asset_root:
            return
        output, _ = QFileDialog.getSaveFileName(self, "Lưu preview", "storyboard-preview.mp4", "Video (*.mp4)")
        if not output:
            return
        self._worker = StoryboardRenderWorker(self._path, output, asset_root, self)
        self._worker.succeeded.connect(self._render_succeeded)
        self._worker.failed.connect(self._render_failed)
        self._worker.finished.connect(self._render_finished)
        self._set_busy(True)
        self._worker.start()

    def _set_busy(self, busy):
        for widget in (self.open_button, self.save_button, self.render_button, self.table):
            widget.setEnabled(not busy)
        self.progress.setVisible(busy)
        if busy:
            self.hint.setText(RENDERING)

    @Slot(dict)
    def _render_succeeded(self, result):
        self.hint.setText(result["output"])
        if not self._closing:
            QMessageBox.information(self, "Render xong", result["output"])

    @Slot(str)
    def _render_failed(self, error):
        self.hint.setText(error)
        if not self._closing:
            QMessageBox.critical(self, "Render lỗi", error)

    @Slot()
    def _render_finished(self):
        worker = self._worker
        self._worker = None
        self._set_busy(False)
        if worker is not None:
            worker.deleteLater()

    def is_running(self):
        return self._worker is not None and self._worker.isRunning()

    @Slot()
    def shutdown(self):
        # No renderer cancellation API: join, never terminate or remove live files.
        self._closing = True
        if self._worker is not None:
            self._worker.wait()

    def defer_close(self):
        if self.is_running():
            self.hint.setText(WAITING)
            return True
        return False

    def closeEvent(self, event):
        if self.defer_close():
            event.ignore()
        else:
            super().closeEvent(event)
