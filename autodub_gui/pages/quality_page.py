"""Trang Báo cáo chất lượng — hiển thị quality_report.json của một dự án.

Cho phép chọn dự án từ danh sách, hiển thị các chỉ số chất lượng chính:
- Tổng số câu thoại, câu OK, câu bị dịch chuyển/nén/chồng lấn
- Token sử dụng cho dịch thuật (nếu có)
- Danh sách chi tiết các câu có vấn đề (nếu có)
"""
from __future__ import annotations

import json
import os
import hashlib

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QHBoxLayout, QLabel, QScrollArea, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from autodub.workdir import data_path
from autodub_gui import icons, tokens
from autodub_gui.quality_copy import COPY
from autodub_gui.quality_review import review_report
from autodub_gui.pages import BasePage
from autodub_gui.ui.buttons import GhostButton
from autodub_gui.ui.cards import Card, StatCard
from autodub_gui.ui.empty import EmptyState, LoadingState
from autodub_gui.ui.style import clear_background
from autodub_gui.ui.toast import TOASTS

from autodub.utils import setup_logging

logger = setup_logging("autodub_gui.quality_page")

_TABLE_MIN_H = 300   # chiều cao tối thiểu bảng chi tiết segment


class QualityPage(BasePage):
    """Báo cáo chất lượng của một dự án."""

    def __init__(self, settings_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self._settings_provider = settings_provider
        self._projects: list = []
        self._current_report: dict = {}
        self._report_work_dir = ""
        self._report_digest = ""
        self._read_state = ""
        self._build()

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(tokens.SP_6, tokens.SP_4,
                                tokens.SP_6, tokens.SP_6)
        root.setSpacing(tokens.SP_4)

        title = QLabel(COPY["title"])
        title.setObjectName("pageTitle")
        root.addWidget(title)

        hint = QLabel("Xem chi tiết chất lượng xử lý của một dự án: "
                      "câu dịch quá dài, timeline bị nén, token đã dùng.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        root.addWidget(hint)

        # Dropdown chọn dự án
        picker_row = QHBoxLayout()
        picker_row.setSpacing(tokens.SP_2)
        picker_label = QLabel("Dự án:")
        picker_label.setStyleSheet(
            f"color: {tokens.TEXT_SECONDARY}; font-size: {tokens.FS_BODY}px;")
        self.project_combo = QComboBox()
        self.project_combo.setMinimumWidth(400)
        self.project_combo.currentIndexChanged.connect(self._on_project_changed)
        picker_row.addWidget(picker_label)
        picker_row.addWidget(self.project_combo, 1)
        root.addLayout(picker_row)

        # Vùng nội dung chính — scroll area để chứa các thẻ thống kê và bảng
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        clear_background(scroll)
        clear_background(scroll.viewport())

        self._body = QWidget()
        clear_background(self._body)
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(tokens.SP_3)

        self._loading = LoadingState("Đang quét dự án...")
        self._body_layout.addWidget(self._loading)
        self._body_layout.addStretch()

        scroll.setWidget(self._body)
        root.addWidget(scroll, 1)

    def on_shown(self) -> None:
        self._scan_projects()

    def _scan_projects(self) -> None:
        """Quét thư mục output để tìm các dự án có quality_report.json."""
        import os

        from autodub.utils import app_root
        from autodub_gui.projects import scan

        settings = self._settings_provider()
        output_dir = getattr(settings, "output_dir", "") or "output"
        if not os.path.isabs(output_dir):
            output_dir = os.path.join(app_root(), output_dir)

        scan_failed = False
        try:
            all_projects = scan(output_dir, use_cache=True)
        except Exception as e:  # noqa: BLE001 — trang vẫn mở được
            # Trang Báo cáo trống trơn trông y hệt "chưa có dự án nào" —
            # người dùng không thể phân biệt, nên phải có dấu vết (V93).
            logger.warning(f"Không quét được danh sách dự án ({e})")
            all_projects = []
            scan_failed = True

        # Lọc chỉ những dự án có quality_report.json
        self._projects = []
        for p in all_projects:
            qr_path = data_path(p.work_dir, "quality_report.json")
            self._projects.append(p)

        self._loading.setVisible(False)

        if not self._projects:
            self.project_combo.clear()
            self._current_report = {}
            self._report_work_dir = ""
            self._report_digest = ""
            self._read_state = "denied" if scan_failed else "missing"
            self._render_report()
            return

        # Sort mới nhất trước
        self._projects.sort(key=lambda p: p.created_at, reverse=True)

        # Điền vào combo
        self.project_combo.blockSignals(True)
        self.project_combo.clear()
        for p in self._projects:
            self.project_combo.addItem(p.title or p.work_dir, p.work_dir)
        self.project_combo.blockSignals(False)

        # Tự động chọn dự án đầu tiên
        if self._projects:
            self._load_report(self._projects[0].work_dir)

    def _on_project_changed(self, index: int) -> None:
        if index < 0 or index >= len(self._projects):
            return
        work_dir = self.project_combo.itemData(index)
        if work_dir:
            self._load_report(work_dir)

    def _load_report(self, work_dir: str) -> None:
        self._current_report = {}
        self._review_status = "not_evaluated"
        self._report_work_dir = work_dir
        self._report_digest = ""
        self._read_state = "loading"
        self._render_report()
        try:
            with open(data_path(work_dir, "quality_report.json"), "rb") as stream:
                raw = stream.read()
            self._report_digest = hashlib.sha256(raw).hexdigest()
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("report must be an object")
            self._current_report = value
            self._read_state = ""
        except FileNotFoundError:
            self._read_state = "missing"
        except (ValueError, UnicodeError):
            self._read_state = "invalid"
        except OSError:
            self._read_state = "denied"
        self._render_report()

    def _render_report(self) -> None:
        """Hiển thị nội dung báo cáo."""
        # Hide immediately: deleteLater only removes widgets on a later event turn.
        # Keep the scan indicator owned by the body for subsequent scans.
        while self._body_layout.count() > 1:
            item = self._body_layout.takeAt(0)
            w = item.widget()
            if w:
                w.hide()
                if w is not self._loading:
                    w.deleteLater()
        self._loading.hide()

        if self._read_state:
            self._body_layout.insertWidget(0, EmptyState(COPY[self._read_state], "quality_report.json"))
            return

        translate_usage = self._current_report.get("translate_usage", {})
        per_segment = self._current_report.get("per_segment", [])
        per_segment = [r for r in per_segment if isinstance(r, dict)] if isinstance(per_segment, list) else []
        # mini-spec V29 (docs/PLAN.md, Phase G) — trace của
        # translate_review.py, trước đây tự động chạy nhưng kết quả
        # "biến mất" sau khi xong, không ai thấy được nó đã làm gì.
        review_trace = self._current_report.get("translate_review", [])
        review_trace = [r for r in review_trace if isinstance(r, dict)] if isinstance(review_trace, list) else []

        # Thẻ tổng quan
        overview = self._build_exception_review()
        self._body_layout.insertWidget(0, overview)

        # Thẻ token dịch (nếu có)
        if isinstance(translate_usage, dict) and any(translate_usage.values()):
            token_card = self._build_token_card(translate_usage)
            self._body_layout.insertWidget(1, token_card)

        # V64 — "5 câu đáng sửa nhất" đứng TRƯỚC bảng đầy đủ.
        #
        # Video 300 câu có thể ra 40 dòng "cần xem lại", và người dùng không
        # biết bắt đầu từ đâu — bảng liệt kê đủ nhưng không trả lời được câu
        # hỏi thật sự của họ: "sửa cái nào trước?".
        # Bảng chi tiết các câu có vấn đề
        if per_segment:
            table = self._build_segment_table(per_segment)
            self._body_layout.insertWidget(self._body_layout.count() - 1, table)

        # Bảng AI đã tự soát/sửa những câu nào (V29)
        if review_trace:
            review_table = self._build_review_table(review_trace)
            self._body_layout.insertWidget(self._body_layout.count() - 1, review_table)

    def _build_exception_review(self) -> QWidget:
        card = Card(padding=tokens.SP_4, spacing=tokens.SP_3)
        card.add_header(COPY['scope'])
        for text in ('gate_metrics_only', COPY['naturalness'], COPY['translation']):
            label = QLabel(text)
            label.setWordWrap(True)
            card.body.addWidget(label)
        try:
            verdict, queue, policy = review_report(self._current_report, self._settings_provider())
        except (AttributeError, TypeError, ValueError):
            from autodub.quality_gate import StrictQualityVerdict
            from autodub.quality_rank import exception_queue
            verdict = StrictQualityVerdict('not_evaluated', [COPY['missing']])
            queue, policy = exception_queue(None), {}
        self._review_status = verdict.status
        label = QLabel(COPY['policy'] + '\n' + json.dumps(policy, ensure_ascii=False)
                       + '\n' + COPY['provenance'])
        label.setWordWrap(True)
        card.body.addWidget(label)
        state = (COPY['partial'] if self._current_report else COPY['missing']) if verdict.status == 'not_evaluated' else (
            COPY['empty'] if not queue['exceptions'] else COPY['queue'])
        self.review_state = QLabel(state + ' · ' + verdict.status)
        self.review_state.setWordWrap(True)
        card.body.addWidget(self.review_state)
        label = QLabel('\n'.join(verdict.reasons))
        label.setWordWrap(True)
        card.body.addWidget(label)
        self._exceptions = queue['exceptions']
        self.exception_table = QTableWidget(len(self._exceptions), 3)
        self.exception_table.setHorizontalHeaderLabels(['Câu', 'Vấn đề', 'Nội dung'])
        self.exception_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.exception_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.exception_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.exception_table.verticalHeader().setVisible(False)
        for row, record in enumerate(self._exceptions):
            target = record['segment_ids']
            values = (str(target[0]) if target else COPY['project'], record['code'],
                      '\n'.join(record['evidence_refs']))
            for col, value in enumerate(values):
                self.exception_table.setItem(row, col, QTableWidgetItem(value))
        self.exception_table.horizontalHeader().setStretchLastSection(True)
        self.exception_table.setMinimumHeight(_TABLE_MIN_H)
        self.exception_table.itemSelectionChanged.connect(self._select_exception)
        columns = QHBoxLayout()
        columns.setSpacing(tokens.SP_3)
        columns.addWidget(self.exception_table, 1)
        detail = Card(padding=tokens.SP_3, spacing=tokens.SP_2)
        detail.add_header(COPY['detail'])
        columns.addWidget(detail, 1)
        card.body.addLayout(columns)
        self.exception_detail = QLabel(COPY['select'])
        self.exception_detail.setWordWrap(True)
        self.exception_detail.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        detail.body.addWidget(self.exception_detail)
        self.open_sentence = GhostButton(COPY['open'])
        self.open_sentence.setEnabled(False)
        self.open_sentence.clicked.connect(self._open_exception)
        detail.body.addWidget(self.open_sentence)
        return card

    def _select_exception(self) -> None:
        row = self.exception_table.currentRow()
        self.open_sentence.setEnabled(False)
        if not 0 <= row < len(self._exceptions):
            return
        record = self._exceptions[row]
        self.exception_detail.setText(json.dumps(record, ensure_ascii=False, indent=2))
        self.exception_detail.setFocus()
        ids = record['segment_ids']
        self.open_sentence.setEnabled(bool(ids) and type(ids[0]) in (int, str))

    def _open_exception(self) -> None:
        row = self.exception_table.currentRow()
        if not 0 <= row < len(self._exceptions):
            return
        ids = self._exceptions[row]['segment_ids']
        if not ids or type(ids[0]) not in (int, str):
            return
        try:
            with open(data_path(self._report_work_dir, 'quality_report.json'), 'rb') as stream:
                digest = hashlib.sha256(stream.read()).hexdigest()
        except OSError:
            digest = ''
        if (not digest or digest != self._report_digest
                or self._current_work_dir() != self._report_work_dir):
            TOASTS.warn(COPY['stale'])
            return
        self._open_in_editor(ids[0])

    def _build_overview(self, summary: dict) -> QWidget:
        card = Card(padding=tokens.SP_4, spacing=tokens.SP_3)
        card.add_header("Tổng quan")

        from PySide6.QtWidgets import QGridLayout

        grid = QGridLayout()
        grid.setSpacing(tokens.SP_3)

        stats = [
            ("Tổng số câu", icons.layers, tokens.TEXT_SECONDARY,
             str(summary.get("segments_total", "—"))),
            ("Câu không có vấn đề", icons.check, tokens.SUCCESS,
             str(summary.get("segments_ok", "—"))),
            ("Câu bị dời chỗ", icons.merge, tokens.WARNING,
             str(summary.get("segments_shifted", "—"))),
            ("Câu bị đọc nhanh lên", icons.waveform, tokens.ACCENT_BLUE,
             str(summary.get("segments_compressed", "—"))),
            ("Câu chồng tiếng", icons.warning, tokens.DANGER,
             str(summary.get("segments_overlapped", "—"))),
            ("Câu dịch quá dài", icons.edit, tokens.ACCENT_PURPLE,
             str(summary.get("segments_over_budget", "—"))),
        ]

        for i, (label, icon_fn, color, value) in enumerate(stats):
            sc = StatCard(label, icon_fn, color)
            sc.set_value(value)
            grid.addWidget(sc, i // 3, i % 3)

        card.body.addLayout(grid)
        return card

    def _build_token_card(self, usage: dict) -> QWidget:
        card = Card(padding=tokens.SP_4, spacing=tokens.SP_2)
        card.add_header("Token đã tiêu cho lượt dịch")

        items = [
            ("Số lượt gọi", usage.get("requests", 0)),
            ("Token gửi đi", usage.get("prompt_tokens", 0)),
            ("Token nhận về", usage.get("completion_tokens", 0)),
            ("Tổng cộng", usage.get("total_tokens", 0)),
        ]

        for label, count in items:
            row = QHBoxLayout()
            row.setSpacing(tokens.SP_2)
            lbl = QLabel(label + ":")
            lbl.setStyleSheet(f"color: {tokens.TEXT_SECONDARY}; "
                              f"font-size: {tokens.FS_BODY}px; "
                              f"background: transparent;")
            val = QLabel(f"{count:,}" if count else "—")
            val.setStyleSheet(f"color: {tokens.TEXT_PRIMARY}; "
                              f"font-size: {tokens.FS_BODY}px; "
                              f"font-weight: 600; background: transparent;")
            row.addWidget(lbl)
            row.addWidget(val)
            row.addStretch()
            card.body.addLayout(row)

        return card

    def _build_top_issues(self, segments: list[dict]) -> QWidget | None:
        """Thẻ «câu đáng sửa nhất» kèm nút mở thẳng Trình chỉnh sửa."""
        from autodub.quality_rank import worst_segments

        worst = worst_segments(segments, limit=5)
        if not worst:
            return None

        card = Card(padding=tokens.SP_4, spacing=tokens.SP_2)
        card.add_header(f"Đáng sửa trước ({len(worst)} câu)")

        for seg in worst:
            row = QHBoxLayout()
            row.setSpacing(tokens.SP_2)

            label = QLabel(
                f"Câu {seg.get('id', '?')} — {seg['issue']}\n"
                f"{str(seg.get('text') or seg.get('text_vi') or '')[:90]}")
            label.setWordWrap(True)
            row.addWidget(label, 1)

            btn = GhostButton("Mở để sửa")
            btn.setToolTip("Mở dự án này trong Trình chỉnh sửa để sửa câu đó")
            btn.clicked.connect(lambda _checked=False, sid=seg.get("id"): self._open_in_editor(sid))
            row.addWidget(btn)

            holder = QWidget()
            holder.setLayout(row)
            # `Card` chỉ có `add_header`; phần thân thêm thẳng vào `card.body`
            # (đúng cách các thẻ khác trong trang này đang dùng).
            card.body.addWidget(holder)
        return card

    def _current_work_dir(self) -> str:
        """Thư mục dự án đang xem — lấy từ chính ô chọn dự án ở đầu trang."""
        return str(self.project_combo.currentData() or "")

    def _open_in_editor(self, segment_id=None) -> None:
        """Mở dự án đang xem trong Trình chỉnh sửa.

        Đi qua cửa sổ chính (`open_editor`) chứ không tự dựng editor: chỉ có
        nó biết cách chuyển trang và cập nhật banner dự án đang mở.
        """
        work_dir = self._current_work_dir()
        if not work_dir:
            TOASTS.warn("Chưa chọn dự án nào.")
            return
        window = self.window()
        if hasattr(window, "open_editor"):
            if segment_id is None:
                window.open_editor(work_dir)
            else:
                window.open_editor(work_dir, segment_id)
        else:
            TOASTS.warn("Không mở được Trình chỉnh sửa từ đây.")

    def _build_segment_table(self, segments: list[dict]) -> QWidget:
        card = Card(padding=tokens.SP_4, spacing=tokens.SP_2)
        card.add_header(f"Câu cần xem lại ({len(segments)})")

        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels(
            ["Câu", "Thời điểm", "Vấn đề", "Nội dung"])
        table.setRowCount(len(segments))
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(
            QTableWidget.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)

        for i, seg in enumerate(segments):
            issues = []
            overlap = seg.get("overlap_prev_s")
            if isinstance(overlap, (int, float)):
                issues.append(f"chồng tiếng {overlap:.2f}s")
            shift = seg.get("shift_s")
            if isinstance(shift, (int, float)):
                issues.append(f"dời {shift:.2f}s")
            atempo = seg.get("atempo")
            if isinstance(atempo, (int, float)):
                issues.append(f"đọc nhanh ×{atempo:.2f}")
            over = seg.get("over_budget_chars")
            if isinstance(over, (int, float)):
                issues.append(f"dư {int(over)} ký tự")

            start = seg.get("start")
            start_text = (f"{float(start):.1f}s"
                          if isinstance(start, (int, float)) else "—")
            values = (str(seg.get("id", "")), start_text,
                      ", ".join(issues) or "—", seg.get("text", ""))
            for col, text in enumerate(values):
                table.setItem(i, col, QTableWidgetItem(str(text) if text is not None else "—"))

        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        table.setMinimumHeight(_TABLE_MIN_H)
        card.body.addWidget(table)
        return card

    def _build_review_table(self, review_trace: list[dict]) -> QWidget:
        """Mini-spec V29 (docs/PLAN.md, Phase G) — lộ ra những gì bước rà
        soát AI (translate_review.py) đã thật sự làm: câu nào bị nghi vấn,
        AI có sửa được không, trước/sau ra sao. Trước V29 kết quả này chạy
        xong rồi biến mất, không ai thấy được."""
        card = Card(padding=tokens.SP_4, spacing=tokens.SP_2)
        improved = sum(1 for r in review_trace if r.get("improved"))
        card.add_header(f"AI đã tự soát bản dịch ({improved}/{len(review_trace)} "
                        "câu được sửa)")

        reason_labels = {"over_budget": "hơi dài so với chỗ trống",
                         "cjk": "còn sót chữ Trung",
                         "too_short": "nghi dịch sót ý"}

        table = QTableWidget()
        table.setColumnCount(5)
        table.setHorizontalHeaderLabels(
            ["Câu", "Lý do nghi vấn", "Trước", "Sau", "Đã sửa"])
        table.setRowCount(len(review_trace))
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.verticalHeader().setVisible(False)

        for i, entry in enumerate(review_trace):
            reason = reason_labels.get(entry.get("reason"), entry.get("reason", ""))
            improved_text = "Có" if entry.get("improved") else "Không"
            values = (str(entry.get("id", "")), reason,
                     entry.get("before", ""), entry.get("after", ""),
                     improved_text)
            for col, text in enumerate(values):
                table.setItem(i, col, QTableWidgetItem(str(text) if text is not None else "—"))

        table.resizeColumnsToContents()
        table.horizontalHeader().setStretchLastSection(True)
        table.setMinimumHeight(_TABLE_MIN_H)
        card.body.addWidget(table)
        return card
