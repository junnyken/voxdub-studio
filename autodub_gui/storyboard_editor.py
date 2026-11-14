"""Small JSON storyboard editor shared with the official CLI renderer."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
    QDoubleSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)


class StoryboardEditorPage(QWidget):
    """Edit shared storyboard.v1 JSON without hand-editing files."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._path: str | None = None
        self._payload: dict = {}
        self._build()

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

    def load_payload(self, payload: dict, path: str | None = None) -> None:
        self._payload = json.loads(json.dumps(payload))
        self._path = path
        scenes = self._payload.get("storyboard", self._payload).get("scenes") or []
        self.table.setRowCount(len(scenes))
        for row, scene in enumerate(scenes):
            values = [scene.get("scene_id", f"scene_{row+1:03d}"),
                      scene.get("role", ""), str(scene.get("duration_s", 0)),
                      str(scene.get("clip_start_s", 0)), str(scene.get("clip_end_s", "")),
                      scene.get("asset", scene.get("source_video", "")),
                      scene.get("voiceover", "")]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
        self.hint.setText(f"Đang mở {path or 'storyboard mới'} — {len(scenes)} scene")

    def _read_payload(self) -> dict:
        board = self._payload.get("storyboard", self._payload)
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
            scene["asset"] = self.table.item(row, 5).text().strip()
            scene["voiceover"] = self.table.item(row, 6).text()
        board["duration_s"] = sum(float(s.get("duration_s") or 0) for s in scenes)
        return self._payload

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Mở storyboard", "", "JSON (*.json)")
        if not path:
            return
        try:
            self.load_payload(json.loads(Path(path).read_text(encoding="utf-8")), path)
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            QMessageBox.critical(self, "Không mở được", str(exc))

    def save_file(self) -> None:
        path = self._path
        if not path:
            path, _ = QFileDialog.getSaveFileName(self, "Lưu storyboard", "storyboard.json", "JSON (*.json)")
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self._read_payload(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            self._path = path
            self.hint.setText(f"Đã lưu {path}")
        except (OSError, ValueError) as exc:
            QMessageBox.critical(self, "Không lưu được", str(exc))

    def render(self) -> None:
        if not self._path:
            self.save_file()
        if not self._path:
            return
        asset_root = QFileDialog.getExistingDirectory(self, "Chọn thư mục asset được duyệt")
        if not asset_root:
            return
        output, _ = QFileDialog.getSaveFileName(self, "Lưu preview", "storyboard-preview.mp4", "Video (*.mp4)")
        if not output:
            return
        try:
            result = subprocess.run(["voxdub", "storyboard-render", "--storyboard", self._path,
                                     "--asset-root", asset_root, "--output", output],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
            if result.returncode:
                raise RuntimeError(result.stderr or result.stdout)
            QMessageBox.information(self, "Render xong", output)
        except (OSError, RuntimeError) as exc:
            QMessageBox.critical(self, "Render lỗi", str(exc))
