"""Trình chỉnh sửa: xem lại video, sửa từng câu và xuất lại.

Bố cục: thanh trên cùng, cột biểu tượng bên trái với sáu mục, khung video và
bảng bên phải, dải thời gian chạy suốt phía dưới. Video và dải thời gian luôn
hiển thị ở mọi mục để người dùng không mất mạch.

Lưu ý quan trọng về hành vi: sửa chữ KHÔNG tự tạo lại giọng đọc. Người dùng
phải bấm Lưu tất cả và đọc lại, rồi Xuất video. Một băng nhắc luôn hiện khi
còn câu đã sửa mà chưa đọc lại.
"""
from __future__ import annotations

import os
import math

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QUndoStack
from PySide6.QtWidgets import (
    QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

from autodub_gui import icons, tokens, waveform
from autodub_gui.qt_song import con_song
from autodub_gui.pages import BasePage
from autodub_gui.pages.editor_export import VoiceAndExportMixin
from autodub_gui.pages.editor_commands import (
    AddSegmentCommand, DeleteSegmentCommand, EditTextCommand,
    MergeSegmentCommand, MoveSegmentCommand, SplitSegmentCommand,
)
from autodub_gui.pages.editor_music_sfx import MusicSfxMixin
from autodub_gui.pages.editor_panels import (
    AudioPanel, BackgroundPanel, DirtyBanner, ExportPanel, MusicSfxPanel,
    OverviewPanel, QCPanel, SubtitleListPanel, VoicePanel, debounce_timer,
)
from autodub_gui.run_state import REGISTRY, ActiveJob
from autodub_gui.system_open import open_file, open_folder
from autodub_gui.ui.buttons import IconButton, PrimaryButton
from autodub_gui.ui.modal import ConfirmDialog, confirm_discard
from autodub_gui.ui.progress import SaveIndicator
from autodub_gui.ui.style import clear_background, panel_background
from autodub_gui.dub_constants import friendly_assist_error
from autodub_gui.ui.toast import TOASTS
from autodub_gui.video.player import VideoPlayer
from autodub_gui.video.timeline import Timeline
from autodub_gui.voice_preview import VoicePreview
from autodub_gui.widgets import LogPanel
from autodub_gui.log_text import Narrator

TOP_BAR_H = 56
# Đủ rộng cho nhãn dài nhất («Xuất video») cộng biểu tượng, lề và đệm của
# mục điều hướng — hẹp hơn là chữ bị cắt.
RAIL_W = 138
_UNDO_LIMIT = 100
_SPLIT_LEFT, _SPLIT_RIGHT = 62, 38
_MIN_LIST_W = 280
DEFAULT_DUCK_DB = -12.0     # mức giảm tiếng gốc mặc định
_RAIL_ICON = 20

# (khóa, nhãn, hàm vẽ biểu tượng)
RAIL_ITEMS = (
    ("overview", "Tổng quan", icons.home),
    ("subtitles", "Phụ đề", icons.edit),
    ("qc", "Kiểm tra", icons.check),
    ("audio", "Âm thanh", icons.waveform),
    ("voice", "Giọng đọc", icons.mic),
    ("background", "Nhạc nền", icons.layers),
    ("export", "Xuất video", icons.download),
)


class EditorPage(VoiceAndExportMixin, MusicSfxMixin, BasePage):
    """Trang chỉnh sửa một dự án đã lồng tiếng."""

    settings_needed = Signal(str)
    close_requested = Signal()

    def __init__(self, settings_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self._settings_provider = settings_provider
        self._work_dir = ""
        self._state = None
        self._project = None
        self._segments: list[dict] = []
        self._pending_edits: dict[int, str] = {}
        self._pending_subs: dict[int, str] = {}
        self._dirty_ids: set[int] = set()
        self._sub_dirty_ids: set[int] = set()
        self._structural_edit = False
        self._undo = QUndoStack(self)
        self._undo.setUndoLimit(_UNDO_LIMIT)
        self._preview = VoicePreview(self)
        self._narrator = Narrator()
        self._save_worker = None
        self._resynth_worker = None
        self._rebuild_worker = None
        self._music_sfx_worker = None
        self._sfx_apply_resume_pos = None
        self._preview_seg_worker = None
        self._wave_worker = None
        self._wave_workers: list = []
        self._edit_worker = None
        self._thumb_worker = None
        self._export_subs_file_worker = None
        self._export_audio_worker = None
        self._selection_end: float | None = None  # mốc dừng khi phát vùng chọn
        self._build()
        self._save_timer = debounce_timer(self, self._flush_edits)
        from autodub_gui.shortcuts import install_editor_shortcuts

        install_editor_shortcuts(self)

    # -- Dựng giao diện ------------------------------------------------
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_top_bar())

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        body.addWidget(self._build_rail())
        body.addWidget(self._build_content(), 1)
        root.addLayout(body, 1)

    def _build_top_bar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(TOP_BAR_H)
        panel_background(bar, tokens.BG_SIDEBAR,
                         border=f"none; border-bottom: 1px solid "
                                f"{tokens.BORDER_SUBTLE}")
        row = QHBoxLayout(bar)
        row.setContentsMargins(tokens.SP_4, 0, tokens.SP_4, 0)
        row.setSpacing(tokens.SP_3)

        # Nút quay lại (C39). Tín hiệu `close_requested` đã được khai và đã
        # được `app.py` nối về trang Dự án từ lâu — nhưng CHƯA CÓ NÚT NÀO
        # phát nó ra. Người dùng mở Trình chỉnh sửa xong là kẹt, nhất là khi
        # thanh bên của app bị ẩn (lỗi thật, chủ dự án báo 26/8/2026: "hình
        # như nó không thể nhấn quay lại về trước được").
        #
        # Dây đã nối sẵn, chỉ thiếu đúng cái công tắc — nên chỗ sửa là ở đây,
        # không phải dựng thêm đường điều hướng mới.
        self.btn_back = IconButton(icons.chevron_left(), "Quay lại danh sách dự án")
        self.btn_back.clicked.connect(self.close_requested.emit)

        logo = QLabel()
        logo.setPixmap(icons.app_logo(24))
        clear_background(logo)
        caption = QLabel("Chỉnh sửa dự án")
        caption.setStyleSheet(
            f"color: {tokens.TEXT_SECONDARY}; font-size: {tokens.FS_LABEL}px; "
            f"background: transparent;")
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Tên dự án")
        self.name_edit.setReadOnly(True)
        self.name_edit.setStyleSheet(
            f"QLineEdit {{ background: transparent; border: none; "
            f"color: {tokens.TEXT_PRIMARY}; font-size: {tokens.FS_CARD_TITLE}px; "
            f"font-weight: 600; padding: 0; }}")
        row.addWidget(self.btn_back)
        row.addWidget(logo)
        row.addWidget(caption)
        row.addWidget(self.name_edit, 1)

        self.save_indicator = SaveIndicator()
        row.addWidget(self.save_indicator)
        self.btn_export_top = PrimaryButton("Xuất video")
        self.btn_export_top.clicked.connect(lambda: self._show_tab("export"))
        row.addWidget(self.btn_export_top)
        return bar

    def _build_rail(self) -> QWidget:
        self.rail = QListWidget()
        self.rail.setObjectName("nav")
        self.rail.setFixedWidth(RAIL_W)
        self.rail.setSpacing(2)
        self.rail.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.rail.setStyleSheet(
            f"QListWidget#nav {{ background: {tokens.BG_SIDEBAR}; "
            f"border: none; border-right: 1px solid {tokens.BORDER_SUBTLE}; }}")
        for _key, label, icon_fn in RAIL_ITEMS:
            item = QListWidgetItem(label)
            item.setIcon(icons.nav_icon(icon_fn))
            item.setToolTip(label)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.rail.addItem(item)
        self.rail.currentRowChanged.connect(self._on_rail_changed)
        return self.rail

    def _build_content(self) -> QWidget:
        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(tokens.SP_3, tokens.SP_3,
                                  tokens.SP_3, tokens.SP_3)
        layout.setSpacing(tokens.SP_3)

        self.banner = DirtyBanner()
        layout.addWidget(self.banner)

        from autodub_gui.quality_copy import COPY
        from autodub_gui.ui.buttons import GhostButton
        self._review_segment_id = None
        self.review_replay = GhostButton(COPY['replay'])
        self.review_replay.setEnabled(False)
        self.review_replay.setToolTip(COPY['missing'])
        self.review_replay.clicked.connect(self._replay_review_selection)
        layout.addWidget(self.review_replay)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.player = VideoPlayer()
        self.player.slider.sliderPressed.connect(self._invalidate_review_replay)
        self.player.position_changed.connect(self._on_position)
        self.player.duration_changed.connect(self._refresh_review_replay)
        if self.player.player is not None:
            self.player.player.mediaStatusChanged.connect(self._refresh_review_replay)
            self.player.player.errorOccurred.connect(self._refresh_review_replay)
        self.player.open_requested.connect(self._open_other_folder)
        self.splitter.addWidget(self.player)
        self.splitter.addWidget(self._build_panels())
        self.splitter.setStretchFactor(0, _SPLIT_LEFT)
        self.splitter.setStretchFactor(1, _SPLIT_RIGHT)
        layout.addWidget(self.splitter, 1)

        self.timeline = Timeline()
        self.timeline.seek_requested.connect(self._review_seek)
        self.timeline.segment_clicked.connect(self._on_timeline_click)
        self.timeline.segment_moved.connect(self._on_segment_moved)
        self.timeline.split_requested.connect(self._on_split_at)
        self.timeline.selection_play_requested.connect(self._play_selection)
        layout.addWidget(self.timeline)

        self.log = LogPanel()
        self.log.setMaximumHeight(90)
        self.log.setVisible(False)
        layout.addWidget(self.log)
        return holder

    def _build_panels(self) -> QWidget:
        holder = QWidget()
        holder.setMinimumWidth(_MIN_LIST_W)
        layout = QVBoxLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        self.panels = QStackedWidget()

        self.overview = OverviewPanel()
        self.overview.open_folder.connect(self._open_work_folder)
        self.overview.open_subtitle.connect(self._open_subtitle)
        self.overview.open_youtube.connect(self._open_youtube)
        self.overview.open_other.connect(self._open_other_folder)
        self.overview.issue_clicked.connect(self._jump_to_issue)
        self.overview.context_saved.connect(self._save_context)
        self.overview.context_suggest_requested.connect(self._suggest_context)

        self.subtitles = SubtitleListPanel()
        self.subtitles.text_edited.connect(self._on_text_edited)
        self.subtitles.subtitle_edited.connect(self._on_subtitle_edited)
        self.subtitles.segment_selected.connect(self._on_segment_selected)
        self.subtitles.play_requested.connect(self._play_segment)
        self.subtitles.resynth_requested.connect(self._resynth_one)
        self.subtitles.tighten_requested.connect(self._tighten_one)
        self.subtitles.split_requested.connect(self._split_at_playhead)
        self.subtitles.merge_requested.connect(self._merge_with_next)
        self.subtitles.delete_requested.connect(self._delete_segment)
        self.subtitles.voice_changed.connect(self._on_segment_voice_changed)
        self.subtitles.add_requested.connect(self._add_segment)

        self.qc_panel = QCPanel()
        self.qc_panel.issue_clicked.connect(self._jump_to_issue)

        self.audio_panel = AudioPanel()
        self.audio_panel.changed.connect(self._save_render_opts)
        self.voice_panel = VoicePanel()
        self.voice_panel.preview_requested.connect(self._preview_voice)
        self.voice_panel.resynth_all_requested.connect(self._save_all_and_resynth)
        self.voice_panel.resynth_cancel_requested.connect(self._cancel_resynth)
        self.voice_panel.speakers_requested.connect(self._open_speaker_dialog)
        self.voice_panel.changed.connect(self._save_render_opts)
        self.background_panel = BackgroundPanel()
        self.background_panel.changed.connect(self._save_render_opts)
        self.background_panel.chon_nhac_requested.connect(self._chon_nhac_rieng)
        self.background_panel.xoa_nhac_requested.connect(self._xoa_nhac_rieng)
        self.music_sfx_panel = MusicSfxPanel()
        self.music_sfx_panel.music_requested.connect(self._on_music_requested)
        self.music_sfx_panel.music_suggest_requested.connect(
            self._on_music_suggest_requested)
        self.music_sfx_panel.apply_music_requested.connect(self._on_apply_music)
        self.music_sfx_panel.sfx_points_requested.connect(
            self._on_sfx_points_requested)
        self.music_sfx_panel.sfx_requested.connect(self._on_sfx_requested)
        self.music_sfx_panel.sfx_apply_requested.connect(
            self._on_sfx_apply_requested)
        self.export_panel = ExportPanel()
        self.export_panel.export_requested.connect(self._export)
        self.export_panel.subtitles_requested.connect(self._export_subtitles)
        self.export_panel.style_requested.connect(self._open_style_dialog)
        self.export_panel.preview_requested.connect(self._preview_segment)
        self.export_panel.export_srt_requested.connect(self._export_srt_file)
        self.export_panel.export_ass_requested.connect(self._export_ass_file)
        self.export_panel.export_audio_mp3_requested.connect(self._export_audio_mp3)
        self.export_panel.cancel_requested.connect(self._cancel_export)
        self.export_panel.changed.connect(self._on_export_options_changed)
        self._preview.status_changed.connect(self.voice_panel.status.setText)
        # Khoá nút khi đang tổng hợp / phát, mở lại khi xong — giống hành vi
        # trên tab Giọng đọc AI.  Tín hiệu finished luôn được phát sau play()
        # dù là phát ngay hay phải chờ tổng hợp câu mẫu lần đầu.
        self._preview.finished.connect(
            lambda _ok: self.voice_panel.picker.set_preview_enabled(True))

        # Nhạc nền AI/hiệu ứng âm thanh (mini-spec V37) đi chung mục "Nhạc
        # nền" với BackgroundPanel — cùng chủ đề, tránh phải thêm mục mới ở
        # cột điều hướng (RAIL_ITEMS ánh xạ 1-1 theo thứ tự với panels).
        background_tab = QWidget()
        background_layout = QVBoxLayout(background_tab)
        background_layout.setContentsMargins(0, 0, 0, 0)
        background_layout.setSpacing(tokens.SP_3)
        background_layout.addWidget(self.background_panel)
        background_layout.addWidget(self.music_sfx_panel)
        background_layout.addStretch()

        for widget in (self.overview, self.subtitles, self.qc_panel,
                       self.audio_panel, self.voice_panel,
                       background_tab, self.export_panel):
            self.panels.addWidget(self._scrollable(widget))
        layout.addWidget(self.panels)
        # Mở sẵn mục Phụ đề vì đó là chỗ người dùng làm việc nhiều nhất.
        self.panels.setCurrentIndex(1)
        self.rail.setCurrentRow(1)
        return holder

    @staticmethod
    def _scrollable(widget: QWidget) -> QWidget:
        """Bọc bảng trong khung cuộn — cửa sổ thấp thì cuộn, không cắt nút.

        Bảng đã tự cuộn (OverviewPanel) hay tự quản không gian (danh sách
        phụ đề) thì giữ nguyên.
        """
        from PySide6.QtWidgets import QScrollArea

        if isinstance(widget, (QScrollArea, SubtitleListPanel)):
            return widget
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        clear_background(area)
        clear_background(area.viewport())
        holder = QWidget()
        clear_background(holder)
        wrap = QVBoxLayout(holder)
        wrap.setContentsMargins(0, 0, tokens.SP_2, 0)
        wrap.addWidget(widget)
        wrap.addStretch()
        area.setWidget(holder)
        return area

    def _on_rail_changed(self, index: int) -> None:
        if 0 <= index < self.panels.count():
            self.panels.setCurrentIndex(index)

    def _show_tab(self, key: str) -> None:
        """Mở một mục trong cột biểu tượng bên trái."""
        for index, (item_key, _label, _icon) in enumerate(RAIL_ITEMS):
            if item_key == key:
                self.rail.setCurrentRow(index)
                return

    # -- Mở dự án ------------------------------------------------------
    def open_work_dir(self, work_dir: str) -> bool:
        """Return True only after the requested project has loaded successfully."""
        from autodub.editor import EditorError, load_work_dir
        from autodub_gui.projects import load_project

        if hasattr(self, 'review_replay'):
            self._selection_end = None
            self._review_segment_id = None
            self.review_replay.setEnabled(False)
        if self._work_dir and self.has_unsaved_changes():
            if not confirm_discard(self, "Dự án đang mở"):
                return False
        try:
            state = load_work_dir(work_dir)
            project = load_project(work_dir)
        except EditorError as e:
            ConfirmDialog.show_error(
                self, "Không mở được dự án này",
                "Thư mục này chưa có bản dịch nên chưa chỉnh sửa được. Hãy "
                "chạy lồng tiếng cho video trước, hoặc chọn một thư mục khác.",
                detail=str(e))
            return False
        self._flush_edits()
        self._selection_end = None
        if hasattr(self, 'review_replay'):
            self._review_segment_id = None
            self.review_replay.setEnabled(False)
        self.player.release()
        self._state = state
        self._work_dir = work_dir
        self._project = project
        self._segments = self._state.segments
        self._undo.clear()
        self._dirty_ids.clear()
        self._sub_dirty_ids.clear()
        self._pending_edits.clear()
        self._pending_subs.clear()
        self._structural_edit = False
        self._apply_state()
        return True

    def _apply_state(self) -> None:
        """Đổ dữ liệu vừa nạp lên toàn bộ giao diện."""
        self.name_edit.setText(self._project.title)
        self.subtitles.set_segments(self._segments, self._state.target.text_field)
        self.timeline.set_segments(self._segments)
        self.overview.set_project(self._project, len(self._segments),
                                  self._read_quality())
        self.overview.set_context(self._read_context())
        self._load_render_opts()
        self.banner.set_count(0, 0)
        self._refresh_qc()
        self.export_panel.refresh_history(self._work_dir)
        self.save_indicator.set_state("idle")
        self._load_video()
        self._load_waveform()

    def _read_quality(self) -> dict:
        from autodub.workdir import data_path
        import json

        try:
            with open(data_path(self._work_dir, "quality_report.json"),
                      encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def _read_context(self) -> dict:
        from autodub.workdir import data_path
        import json

        try:
            with open(data_path(self._work_dir, "video_context.json"),
                      encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _tighten_one(self, seg_id: int) -> None:
        """Nhờ trợ lý viết ngắn lại một câu quá dài so với chỗ trống (V89)."""
        from autodub_gui.workers import AssistWorker

        seg = next((s for s in self._segments if s.get("id") == seg_id), None)
        if seg is None:
            return
        field = self._state.target.text_field if self._state else "text_vi"
        cau = str(seg.get(field, "")).strip()
        if not cau:
            TOASTS.warn("Câu này chưa có lời dịch để rút gọn.")
            return

        cho_trong = max(0.1, float(seg.get("end", 0)) - float(seg.get("start", 0)))
        # Thời gian đọc THẬT nếu đã có giọng; chưa có thì ước theo tốc độ đọc
        # trong Cài đặt. Con số này đi thẳng vào lời nhờ nên phải là số đo,
        # không phải phỏng đoán tròn trịa.
        can = 0.0
        try:
            from autodub.media.audio import wav_duration_s
            from autodub.utils import seg_wav_path
            from autodub.workdir import data_path

            can = wav_duration_s(
                seg_wav_path(data_path(self._work_dir, "segments"), seg_id)) or 0.0
        except Exception:  # noqa: BLE001 — không đo được thời lượng thật thì ước theo tốc độ đọc
            can = 0.0
        if not can:
            cai_dat = self._settings_provider()
            cps = float(getattr(cai_dat, "translate_cps_budget", 12.5) or 12.5)
            can = len(cau) / max(1.0, cps)
        if can <= cho_trong * 1.05:
            TOASTS.info("Câu này đã đọc kịp chỗ trống rồi.")
            return

        cat_bot = int(max(10, min(60, (can - cho_trong) / can * 100)))
        self._tighten_seg_id = seg_id
        worker = AssistWorker("tighten_line", {
            "line": cau,
            "needSeconds": round(can, 1),
            "roomSeconds": round(cho_trong, 1),
            "trimPercent": cat_bot,
        }, parent=self)
        worker.finished_ok.connect(self._on_tighten_done)
        worker.failed.connect(lambda m: TOASTS.warn(friendly_assist_error(m)))
        self._assist_worker = worker
        TOASTS.info("Đang nhờ trợ lý viết ngắn lại…")
        worker.start()

    def _on_tighten_done(self, ket_qua: list) -> None:
        from autodub_gui.ui.modal import ConfirmDialog

        seg_id = getattr(self, "_tighten_seg_id", None)
        if seg_id is None or not ket_qua:
            return
        dau = ket_qua[0]
        cau_moi = str(dau.get("value", "")).strip()
        ly_do = str(dau.get("reason", "")).strip()
        if not cau_moi:
            return
        them = "\n\n".join(
            f"• {str(r.get('value', '')).strip()}" for r in ket_qua[1:]
            if str(r.get("value", "")).strip())
        dong_y, _ = ConfirmDialog.ask(
            self, "Câu ngắn hơn của trợ lý",
            f"{cau_moi}\n\n({ly_do})" if ly_do else cau_moi,
            kind="info", confirm_label="Dùng câu này", cancel_label="Giữ nguyên",
            detail=(f"Phương án khác:\n{them}" if them else ""))
        if dong_y:
            self._on_text_edited(seg_id, cau_moi)
            TOASTS.success("Đã thay câu. Nhớ bấm Đọc lại câu này để giọng khớp.")

    def _suggest_context(self) -> None:
        """Nhờ trợ lý dựng quy ước dịch cho series từ lời thoại gốc (V89)."""
        from autodub_gui.workers import AssistWorker

        loi_goc = " ".join(str(s.get("text", "")).strip()
                           for s in self._segments)[:8000].strip()
        if len(loi_goc) < 200:
            TOASTS.warn("Chưa đủ lời thoại để dựng quy ước dịch.")
            return
        ten = ""
        if self._state is not None:
            ten = str(getattr(self._state, "title", "") or "")
        worker = AssistWorker("series_glossary",
                              {"transcript": loi_goc, "seriesName": ten},
                              parent=self)
        worker.finished_ok.connect(self._on_context_suggested)
        worker.failed.connect(lambda m: TOASTS.warn(friendly_assist_error(m)))
        self._assist_worker = worker
        TOASTS.info("Đang đọc lời thoại gốc…")
        worker.start()

    def _on_context_suggested(self, ket_qua: list) -> None:
        self.overview.fill_context_suggestion(ket_qua)
        TOASTS.success("Đã điền đề xuất — xem lại rồi bấm Lưu ngữ cảnh.")

    def _save_context(self, context: dict) -> None:
        """Lưu ngữ cảnh dịch người dùng vừa sửa vào video_context.json."""
        if not self._work_dir:
            return
        from autodub.utils import save_json_atomic
        from autodub.workdir import data_path

        try:
            save_json_atomic(context,
                             data_path(self._work_dir, "video_context.json"))
            TOASTS.info("Đã lưu ngữ cảnh dịch của video này.")
        except OSError as e:
            TOASTS.warn(f"Không lưu được ngữ cảnh: {e}")

    def _load_video(self) -> None:
        target = (self._project.output_path or self._state.video_path or "")
        if target and self.player.open(target):
            self.player.set_segments(self._segments,
                                     self._state.target.text_field)
            self._sync_overlay(target)
            dur = self._project.duration_s or self.player.duration()
            self.timeline.set_duration(dur)
            self.player.duration_changed.connect(self.timeline.set_duration)
            self._start_thumb_worker(target, dur)
        else:
            self.timeline.set_duration(self._project.duration_s)

    def _start_thumb_worker(self, video_path: str, duration_s: float) -> None:
        """Khởi động worker grab thumbnail nền; hủy lần trước nếu còn chạy."""
        from autodub_gui.workers import TimelineThumbnailWorker

        if self._thumb_worker is not None:
            try:
                self._thumb_worker.ready.disconnect()
            except RuntimeError:
                pass
            # quit() vô nghĩa với QThread ghi đè run() (không có event loop) —
            # thread cũ vẫn chạy ffmpeg và có thể bắn tín hiệu cũ về sau.
            # cancel() + wait() mới thật sự dừng nó.
            self._thumb_worker.cancel()
            self._thumb_worker.wait(2000)
            self._thumb_worker = None
        if not video_path or duration_s <= 0:
            return
        worker = TimelineThumbnailWorker(
            video_path, duration_s, self._work_dir, parent=self)
        worker.ready.connect(self.timeline.set_thumbnails)
        worker.finished.connect(worker.deleteLater)

        # Buông tham chiếu NGAY khi worker xong. `deleteLater` huỷ đối tượng
        # C++, còn biến Python thì không tự rỗng — giữ lại rồi gọi
        # `isRunning()` lúc đóng app là ném RuntimeError của shiboken và app
        # hiện hộp "gặp lỗi không mong muốn" đúng lúc thoát (26/8/2026).
        #
        # Chỉ xoá nếu vẫn đang trỏ vào CHÍNH worker này: video khác đã thay
        # worker mới thì đừng xoá nhầm của người ta.
        def _quen(w=worker) -> None:
            if self._thumb_worker is w:
                self._thumb_worker = None

        worker.finished.connect(_quen)
        self._thumb_worker = worker
        worker.start()

    def _sync_overlay(self, opened_path: str) -> None:
        """Một video chỉ được có MỘT lớp phụ đề.

        Video kết quả với chế độ «ghi thẳng vào hình» đã có chữ nằm trong
        pixel — bật thêm lớp chữ xem trước là thành hai phụ đề chồng nhau.
        Khi đó tắt lớp xem trước đi: chữ bạn sửa vẫn được lưu, và bấm «Ghi
        lại phụ đề vào video» là thấy ngay bản mới.
        """
        from autodub.editor import load_render_opts

        opened_output = bool(
            self._project and self._project.output_path
            and os.path.normcase(os.path.normpath(opened_path))
            == os.path.normcase(os.path.normpath(self._project.output_path)))
        burned = (opened_output and load_render_opts(self._work_dir)
                  .get("subtitle_mode") == "burn")
        self.player.set_overlay_enabled(not burned)

    def _load_waveform(self) -> None:
        """Nạp dạng sóng cho từng track có mặt; thiếu hết thì về 1 dải cũ."""
        import functools

        from autodub_gui.workers import WaveformWorker

        sources = waveform.track_sources(self._work_dir)
        self._wave_workers = []
        for kind in ("original", "voice", "music"):
            self.timeline.set_track_available(kind, kind in sources)
        if not sources:
            path = waveform.source_for(self._work_dir)
            if not path:
                self.timeline.set_peaks([])
                return
            self.timeline.set_loading(True)
            worker = WaveformWorker(path, parent=self)
            worker.ready.connect(self.timeline.set_peaks)
            self._wave_worker = worker
            worker.start()
            return
        self.timeline.set_loading(True)
        for kind, path in sources.items():
            worker = WaveformWorker(
                path, parent=self,
                cache_name=waveform.cache_name_for(path))
            worker.ready.connect(
                functools.partial(self.timeline.set_track_peaks, kind))
            self._wave_workers.append(worker)
            worker.start()

    def _load_render_opts(self) -> None:
        from autodub.editor import load_render_opts

        opts = load_render_opts(self._work_dir)
        settings = self._settings_provider()
        self.audio_panel.load(opts, settings)
        # Lõi xử lý không giữ hai giá trị này trong cấu hình chung, chúng chỉ
        # thuộc về từng lần chạy. Thiếu thì dùng lựa chọn an toàn nhất.
        self.background_panel.mode.set_key(opts.get("bg_mode", "demucs"))
        self.background_panel.duck.set_value(
            float(opts.get("bg_duck_db", DEFAULT_DUCK_DB)))
        self.background_panel.set_separated(self._has_separated_audio())
        self._cap_nhat_nhan_nhac_rieng()
        # Nhạc nền/SFX AI (mini-spec V37) chỉ dùng được ở chế độ SaaS — ẩn
        # hoàn toàn khi chưa cấu hình, cùng nguyên tắc is_configured() là
        # cổng duy nhất xuyên suốt dự án (không rải điều kiện tương đương).
        from autodub.media import music_match
        self.music_sfx_panel.setVisible(music_match.is_available())
        self.export_panel.subtitle.set_key(
            opts.get("subtitle_mode", settings.subtitle_mode))
        self.voice_panel.picker.reload(settings)
        try:
            from autodub.editor import list_speakers
            has_speakers = bool(list_speakers(self._work_dir, self.target_key()))
        except Exception:  # noqa: BLE001 — thiếu bản dịch thì coi như chưa có
            has_speakers = False
        self.voice_panel.set_speakers_available(has_speakers)
        # Giọng của dự án đã được pipeline ghim lại lúc chạy (tên thật, kể cả
        # khi người dùng để mặc định). Chưa có tên ghim trong render_opts thì
        # lấy tên trong report.json (pipeline luôn ghi); cả hai đều thiếu mới
        # phân giải theo cài đặt chung — không bao giờ đoán mò.
        from autodub.speech.tts import voices as voice_catalog
        project_voice = voice_catalog.resolve(
            settings, opts.get("voice") or self._project.voice,
            target=self._state.target if self._state else None)
        self.voice_panel.set_project_voice(project_voice)
        self._apply_ai_voice_suggestion(settings, project_voice)
        self.overview.set_voice(project_voice)
        self.voice_panel.speed.set_value(
            float(opts.get("voice_speed", settings.voice_speed)))
        self.export_panel.set_source_info(0, 0, 0)
        self._blur_regions = list(opts.get("blur_regions") or [])
        self._subtitle_style = opts.get("subtitle_style")
        self.export_panel.preset.set_key(
            (self._subtitle_style or {}).get("preset")
            or opts.get("subtitle_preset") or settings.subtitle_preset)
        self._apply_style_to_player()

    def _apply_ai_voice_suggestion(self, settings, project_voice: str) -> None:
        """Hiện gợi ý giọng AI ở panel Giọng đọc, nếu có (mini-spec V33,
        docs/PLAN.md Phase G) — logic quyết định nằm ở `editor.suggest_voice()`
        (hàm thuần, testable không cần Qt), ở đây chỉ đọc kết quả và cập
        nhật giao diện."""
        from autodub.editor import suggest_voice
        from autodub.speech.tts import voices as voice_catalog

        catalog = voice_catalog.catalog(
            settings, self._state.target if self._state else None)
        suggestion = suggest_voice(self._work_dir, catalog, project_voice)

        if suggestion:
            self.voice_panel.set_ai_suggestion(
                suggestion.voice.name, suggestion.reason_text)
        else:
            self.voice_panel.set_ai_suggestion("", "")

    def _cap_nhat_nhan_nhac_rieng(self) -> None:
        from autodub.media.nhac_nen_rieng import duong_nhac_nen

        self.background_panel.set_nhac_rieng(
            bool(self._work_dir and duong_nhac_nen(self._work_dir)))

    def _chon_nhac_rieng(self) -> None:
        """Chọn một tệp nhạc trên máy làm nhạc nền của dự án (C42)."""
        from PySide6.QtWidgets import QFileDialog

        from autodub.media.nhac_nen_rieng import (DUOI_NHAN, LoiNhacNen,
                                                  dat_nhac_nen)

        if not self._work_dir:
            TOASTS.warn("Chưa mở dự án nào.")
            return
        loc = "Tệp âm thanh (" + " ".join(f"*{d}" for d in DUOI_NHAN) + ")"
        duong, _ = QFileDialog.getOpenFileName(
            self, "Chọn tệp nhạc nền", "", loc)
        if not duong:
            return
        try:
            dat_nhac_nen(self._work_dir, duong)
        except LoiNhacNen as e:
            ConfirmDialog.show_error(self, "Không dùng được tệp nhạc này", str(e))
            return
        # Chọn tệp xong thì chuyển luôn ô Cách xử lý — người dùng vừa nói rõ
        # ý định, bắt họ đi tìm thêm một ô nữa là thừa.
        self.background_panel.mode.set_key("tep_rieng")
        self._cap_nhat_nhan_nhac_rieng()
        self._save_render_opts()
        TOASTS.info("Đã đặt nhạc nền. Bấm Xuất video để ghép vào phim.")

    def _xoa_nhac_rieng(self) -> None:
        from autodub.media.nhac_nen_rieng import xoa_nhac_nen

        if self._work_dir and xoa_nhac_nen(self._work_dir):
            TOASTS.info("Đã bỏ tệp nhạc. Chọn lại Cách xử lý nếu cần.")
        self._cap_nhat_nhan_nhac_rieng()

    def _has_separated_audio(self) -> bool:
        from autodub.workdir import data_path

        return os.path.isfile(data_path(self._work_dir, "no_vocals.wav"))

    def _save_render_opts(self) -> None:
        """Ghi tùy chọn riêng của dự án, không đụng tới cài đặt chung."""
        if not self._work_dir:
            return
        from autodub.editor import load_render_opts, save_render_opts

        opts = load_render_opts(self._work_dir)
        opts.update(self.audio_panel.values())
        opts.update(self.background_panel.values())
        opts.update(self.voice_panel.values())
        opts.update(self.export_panel.values())
        opts["blur_regions"] = list(getattr(self, "_blur_regions", []))
        if getattr(self, "_subtitle_style", None):
            opts["subtitle_style"] = self._subtitle_style
        try:
            save_render_opts(self._work_dir, opts)
        except OSError as e:
            TOASTS.warn(f"Không lưu được tùy chọn của dự án: {e}")

    def _on_export_options_changed(self) -> None:
        """Đổi bộ kiểu chữ ở ô chọn thì áp luôn vào kiểu đang dùng."""
        from autodub.media.subtitle import preset_style

        preset = self.export_panel.preset.current_key()
        current = getattr(self, "_subtitle_style", None) or {}
        if preset and preset != current.get("preset"):
            # Trùng với bộ trong Cài đặt thì lấy đủ tinh chỉnh từ đó — cùng
            # logic với lúc tạo dự án, để hai nơi ra cùng một chữ trên video.
            try:
                settings = self._settings_provider()
                self._subtitle_style = (settings.subtitle_style()
                                        if preset == settings.subtitle_preset
                                        else preset_style(preset))
            except Exception:  # noqa: BLE001 — cấu hình hỏng thì dùng bộ sẵn
                self._subtitle_style = preset_style(preset)
        self._save_render_opts()
        self._apply_style_to_player()

    def _apply_style_to_player(self) -> None:
        """Cho khung xem trước hiện chữ đúng kiểu sẽ ghi vào video.

        Chữ xem trước và chữ ghi vào hình dùng chung một dict kiểu, nên xem
        trước không còn là "một lớp phụ đề khác" mà đúng là bản nháp của phụ
        đề thật.
        """
        from autodub.media.subtitle import normalize_style

        style = normalize_style(getattr(self, "_subtitle_style", None))
        self.player.set_subtitle_style(style)

    # -- Sửa chữ và tự lưu ---------------------------------------------
    def _on_text_edited(self, seg_id: int, text: str) -> None:
        self._pending_edits[seg_id] = text
        self.save_indicator.set_state("saving")
        self._save_timer.start()

    def _on_subtitle_edited(self, seg_id: int, text: str) -> None:
        """Sửa PHỤ ĐỀ riêng: chỉ cần ghi lại chữ lên hình, khỏi đọc lại giọng."""
        self._pending_subs[seg_id] = text
        self.save_indicator.set_state("saving")
        self._save_timer.start()

    def _flush_edits(self) -> None:
        """Ghi những câu vừa sửa xuống đĩa."""
        if not self._work_dir or not (self._pending_edits
                                      or self._pending_subs):
            return
        from autodub.editor import (EditorError, save_segment_texts,
                                    save_subtitle_texts)
        from autodub.text.srt import SUBTITLE_FIELD

        edits = dict(self._pending_edits)
        subs = dict(self._pending_subs)
        self._pending_edits.clear()
        self._pending_subs.clear()
        try:
            changed = (save_segment_texts(self._work_dir, edits,
                                          self._state.target.key)
                       if edits else [])
            sub_changed = (save_subtitle_texts(self._work_dir, subs,
                                               self._state.target.key)
                           if subs else [])
        except (EditorError, OSError) as e:
            self.save_indicator.set_state("error", str(e))
            return

        by_id = {s.get("id"): s for s in self._segments}
        for seg_id, text in edits.items():
            if seg_id in by_id:
                by_id[seg_id][self._state.target.text_field] = text
        for seg_id, text in subs.items():
            segment = by_id.get(seg_id)
            if segment is None:
                continue
            clean = text.strip()
            if clean and clean != str(
                    segment.get(self._state.target.text_field, "")):
                segment[SUBTITLE_FIELD] = clean
            else:
                segment.pop(SUBTITLE_FIELD, None)

        self._dirty_ids.update(changed)
        self._sub_dirty_ids.update(sub_changed)
        self._refresh_banner()
        if sub_changed or changed:
            # Chữ trên khung xem trước phải đổi ngay dù sửa phụ đề riêng
            # (sub_vi) hay sửa chữ giọng đọc (text_vi) — cả hai đều ảnh
            # hưởng tới phụ đề hiện trên màn hình vì subtitle_text() dùng
            # sub_vi làm ghi đè, còn nếu thiếu thì fallback về text_vi.
            self.player.set_segments(self._segments,
                                     self._state.target.text_field)
        import time

        self.save_indicator.set_state(
            "saved", "lúc " + time.strftime("%H:%M"))

    def _refresh_banner(self) -> None:
        voice = len(self._dirty_ids) or (
            1 if getattr(self, "_structural_edit", False) else 0)
        self.banner.set_count(voice, len(self._sub_dirty_ids))
        self._refresh_qc()

    def _refresh_qc(self) -> None:
        """Cập nhật bảng Kiểm tra theo trạng thái hiện tại của dự án."""
        if not self._work_dir or self._state is None:
            return
        self.qc_panel.refresh(self._segments, self._read_quality(),
                              self._dirty_ids,
                              self._state.target.text_field)

    def has_unsaved_changes(self) -> bool:
        return bool(self._pending_edits or self._pending_subs)

    # -- Đồng bộ với video và dải thời gian -----------------------------
    def _on_position(self, seconds: float) -> None:
        self.timeline.set_position(seconds)
        # Đang phát vùng chọn → tự dừng khi chạy hết vùng
        if self._selection_end is not None and seconds >= self._selection_end:
            self._selection_end = None
            self.player.pause()
        segment = self.player.current_segment()
        if segment is not None:
            self.subtitles.highlight(int(segment.get("id", -1)))

    def _on_segment_selected(self, seg_id: int) -> None:
        self.player.pause()
        self._selection_end = None
        self._review_segment_id = None
        self.review_replay.setEnabled(False)
        self.timeline.set_selected(seg_id)
        segment = self._segment(seg_id)
        if segment is not None:
            self.player.seek(float(segment.get("start", 0.0)))

    def _navigation_segment(self, segment_id: int | str) -> dict | None:
        # Preserve identity types; "1" is not segment 1.
        if type(segment_id) not in (int, str):
            return None
        matches = [s for s in self._segments
                   if type(s.get("id")) is type(segment_id)
                   and s.get("id") == segment_id]
        return matches[0] if len(matches) == 1 else None

    def navigate_to_segment(self, segment_id: int | str) -> bool:
        """Select and seek a current visible segment without autoplay."""
        segment = self._navigation_segment(segment_id)
        if segment is None:
            from autodub_gui.quality_copy import COPY
            TOASTS.warn(COPY['target_missing'])
            return False
        # Resolve legacy row keys through actual filtered rows, not an ID cast.
        index = next((i for i, s in enumerate(self.subtitles._filtered)
                      if s is segment), None)
        if index is None:
            return False
        item = self.subtitles.list.item(index)
        if item is None:
            return False
        try:
            start = float(segment["start"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
        if not math.isfinite(start) or start < 0:
            return False
        self._selection_end = None
        self.player.pause()
        self._show_tab("subtitles")
        self.subtitles.highlight(item.data(Qt.ItemDataRole.UserRole))
        self.timeline.set_selected(segment_id)
        self.player.seek(start)
        self._review_segment_id = segment_id
        if hasattr(self, 'review_replay'):
            self.review_replay.setEnabled(self.replay_segment(segment_id, play=False))
        return True

    def _invalidate_review_replay(self) -> None:
        self._selection_end = None
        self._review_segment_id = None
        self.review_replay.setEnabled(False)

    def _refresh_review_replay(self, *_args) -> None:
        ident = self._review_segment_id
        self.review_replay.setEnabled(ident is not None and self.replay_segment(ident, play=False))
        if not self.review_replay.isEnabled():
            self._selection_end = None

    def _review_seek(self, seconds: float) -> None:
        self.player.pause()
        self._selection_end = None
        self._review_segment_id = None
        self.review_replay.setEnabled(False)
        self.player.seek(seconds)

    def _replay_review_selection(self) -> None:
        if self._review_segment_id is not None:
            if not self.replay_segment(self._review_segment_id):
                self.review_replay.setEnabled(False)

    def replay_segment(self, segment_id: int | str, *, play: bool = True) -> bool:
        """Replay exact bounds using only the media already loaded by the editor."""
        segment = self._navigation_segment(segment_id)
        if segment is None or self.player.player is None or not self.player.source_path():
            return False
        from PySide6.QtMultimedia import QMediaPlayer

        media = self.player.player
        if (media.error() != QMediaPlayer.Error.NoError
                or media.mediaStatus() not in (
                    QMediaPlayer.MediaStatus.LoadedMedia,
                    QMediaPlayer.MediaStatus.BufferedMedia,
                    QMediaPlayer.MediaStatus.EndOfMedia)):
            return False
        try:
            start, end = float(segment["start"]), float(segment["end"])
            duration = float(self.player.duration())
        except (KeyError, TypeError, ValueError, OverflowError):
            return False
        if not all(math.isfinite(v) for v in (start, end, duration)):
            return False
        if not 0 <= start < end <= duration:
            return False
        if play:
            self._play_selection(start, end)
        return True

    def _jump_to_issue(self, seg_id: int) -> None:
        """Bấm một dòng trong báo cáo chất lượng — nhảy tới đúng câu đó."""
        self._show_tab("subtitles")
        self.subtitles.highlight(seg_id)
        self._on_segment_selected(seg_id)

    def _on_timeline_click(self, seg_id: int) -> None:
        self.player.pause()
        self._selection_end = None
        self._review_segment_id = None
        self.review_replay.setEnabled(False)
        self.timeline.set_selected(seg_id)
        segment = self._segment(seg_id)
        if segment is not None:
            self.player.seek(float(segment.get("start", 0.0)))

    def _segment(self, seg_id: int) -> dict | None:
        return next((s for s in self._segments if s.get("id") == seg_id), None)

    def _on_segment_moved(self, seg_id: int, start: float, end: float) -> None:
        segment = self._segment(seg_id)
        if segment is None:
            return
        self._undo.push(MoveSegmentCommand(self, seg_id, start, end))

    # -- Thao tác trên câu thoại ---------------------------------------
    def _play_segment(self, seg_id: int) -> None:
        segment = self._segment(seg_id)
        if segment is not None:
            self.player.seek(float(segment.get("start", 0.0)))
            self.player.play()

    def _play_selection(self, start: float, end: float) -> None:
        """Phát vùng thời gian đã chọn trên thước; tự dừng ở cuối vùng."""
        self._selection_end = end
        self.player.seek(start)
        self.player.play()

    def _on_segment_voice_changed(self, seg_id: int, voice: str) -> None:
        """Gán (hoặc bỏ) giọng riêng cho một câu và đánh dấu cần đọc lại."""
        from autodub.editor import set_segment_voice

        if not self._work_dir:
            return
        try:
            changed = set_segment_voice(
                self._work_dir, seg_id, voice,
                self.target_key())
        except Exception as e:  # noqa: BLE001
            from autodub_gui.ui.toast import TOASTS
            TOASTS.warn(f"Không lưu được giọng riêng: {e}")
            return
        if changed:
            # Cập nhật bản sao trong bộ nhớ để các thao tác tiếp theo nhất quán.
            seg = self._segment(seg_id)
            if seg is not None:
                if voice:
                    seg["voice"] = voice
                else:
                    seg.pop("voice", None)
            # Câu này cần đọc lại giọng để ra đúng voice mới.
            self._dirty_ids.add(seg_id)
            self._refresh_banner()
            from autodub_gui.ui.toast import TOASTS
            if voice:
                TOASTS.info(f"Câu {seg_id}: đọc bằng giọng «{voice}». "
                            "Bấm «Đọc lại câu này» để áp dụng.")
            else:
                TOASTS.info(f"Câu {seg_id}: đã bỏ giọng riêng, "
                            "quay về giọng chung của dự án.")

    def _open_speaker_dialog(self) -> None:
        """Mở hộp thoại "Xem trước người nói" (V26 Scope E)."""
        from autodub.editor import list_speakers
        from autodub_gui.ui.speaker_dialog import SpeakerPreviewDialog

        if not self._work_dir:
            return
        try:
            speakers = list_speakers(self._work_dir, self.target_key())
        except Exception as e:  # noqa: BLE001
            TOASTS.warn(f"Không đọc được danh sách người nói: {e}")
            return
        if not speakers:
            TOASTS.info("Dự án này chưa bật diarization nên chưa phát hiện "
                        "người nói riêng.")
            return
        dialog = SpeakerPreviewDialog(speakers, self)
        dialog.voice_changed.connect(self._on_speaker_voice_changed)
        dialog.name_requested.connect(
            lambda nhan, mau: self._goi_y_ten_nhan_vat(dialog, nhan, mau))
        dialog.exec()

    def _goi_y_ten_nhan_vat(self, dialog, speaker_label: str, mau: str) -> None:
        """Nhờ trợ lý đặt tên cho một người nói (V89).

        Lấy thêm lời của CHÍNH người đó từ transcript đang mở — câu mẫu một
        dòng thì không đủ để đặt tên cho ra hồn.
        """
        from autodub_gui.workers import AssistWorker

        loi = " ".join(
            str(s.get("text", "")).strip() for s in self._segments
            if str(s.get("speaker_label", "")) == speaker_label)[:3000].strip()
        if len(loi) < 40:
            loi = mau
        if len(loi) < 20:
            TOASTS.warn("Người này nói quá ít để đặt tên.")
            return
        so_cau = sum(1 for s in self._segments
                     if str(s.get("speaker_label", "")) == speaker_label)
        worker = AssistWorker("character_name",
                              {"lines": loi, "lineCount": so_cau}, parent=self)
        worker.finished_ok.connect(
            lambda ket: self._hien_ten_nhan_vat(dialog, speaker_label, ket))
        worker.failed.connect(lambda m: TOASTS.warn(friendly_assist_error(m)))
        self._assist_worker = worker
        TOASTS.info("Đang đọc lời của người này…")
        worker.start()

    def _hien_ten_nhan_vat(self, dialog, speaker_label: str, ket: list) -> None:
        if not ket:
            return
        dau = ket[0]
        dialog.show_name(speaker_label,
                         str(dau.get("value", "")).strip(),
                         str(dau.get("reason", "")).strip())
        TOASTS.info("Tên chỉ là gợi ý — gõ vào trang Hồ sơ nhân vật để dùng "
                    "cho các tập sau.")

    def _on_speaker_voice_changed(self, speaker_label: str, voice: str) -> None:
        """Áp giọng mới cho MỌI câu của 1 người nói (V26 Scope E)."""
        from autodub.editor import set_speaker_voice

        if not self._work_dir:
            return
        try:
            changed = set_speaker_voice(
                self._work_dir, speaker_label, voice, self.target_key())
        except Exception as e:  # noqa: BLE001
            TOASTS.warn(f"Không lưu được giọng cho người nói: {e}")
            return
        if not changed:
            return
        for seg in self._segments:
            if seg.get("speaker_label") != speaker_label:
                continue
            if voice:
                seg["voice"] = voice
            else:
                seg.pop("voice", None)
            self._dirty_ids.add(seg.get("id"))
        self.subtitles.set_segments(self._segments,
                                    self._state.target.text_field)
        self._refresh_banner()
        TOASTS.info(f"Đã đổi giọng cho {changed} câu. Bấm «Lưu tất cả và "
                    "đọc lại» để áp dụng.")

    def _add_segment(self) -> None:
        """Chèn một câu mới ngay sau câu đang chọn."""
        selected = self.subtitles.selected_id()
        after = selected if selected > 0 else (
            self._segments[-1]["id"] if self._segments else 0)
        segment = self._segment(after)
        start = float(segment.get("end", 0.0)) + 0.05 if segment else 0.0
        self._undo.push(AddSegmentCommand(self, after, start, start + 1.0))

    def _delete_segment(self, seg_id: int) -> None:
        confirmed, _ = ConfirmDialog.ask(
            self, "Xóa câu thoại",
            f"Xóa câu số {seg_id} khỏi dự án? Giọng đọc của câu này cũng bị "
            "xóa theo. Bạn có thể hoàn tác bằng Ctrl+Z.",
            kind="danger", confirm_label="Xóa câu")
        if confirmed:
            self._undo.push(DeleteSegmentCommand(self, seg_id))

    def _split_at_playhead(self, seg_id: int) -> None:
        segment = self._segment(seg_id)
        if segment is None:
            return
        position = self.player.position()
        start, end = float(segment["start"]), float(segment["end"])
        if not (start < position < end):
            position = (start + end) / 2
        self._undo.push(SplitSegmentCommand(self, seg_id, position))

    def _on_split_at(self, seg_id: int, at_time: float) -> None:
        self._undo.push(SplitSegmentCommand(self, seg_id, at_time))

    def _merge_with_next(self, seg_id: int) -> None:
        index = next((i for i, s in enumerate(self._segments)
                      if s.get("id") == seg_id), -1)
        if index < 0 or index + 1 >= len(self._segments):
            TOASTS.warn("Không có câu nào bên dưới để gộp.")
            return
        next_id = int(self._segments[index + 1]["id"])
        self._undo.push(MergeSegmentCommand(self, [seg_id, next_id]))

    def reload_segments(self) -> None:
        """Đọc lại danh sách câu từ đĩa sau khi cấu trúc thay đổi."""
        from autodub.editor import load_work_dir

        self._state = load_work_dir(self._work_dir)
        self._segments = self._state.segments
        self.subtitles.set_segments(self._segments,
                                    self._state.target.text_field)
        self.timeline.set_segments(self._segments)
        self.player.set_segments(self._segments,
                                 self._state.target.text_field)
        # Thêm, xóa, tách hay gộp câu đều làm một vài câu mất giọng đọc, nhưng
        # số thứ tự vừa được đánh lại nên không thể biết chắc là câu nào. Bật
        # băng nhắc để người dùng đọc lại trước khi xuất, thay vì âm thầm ghép
        # ra video thiếu tiếng.
        self._structural_edit = True
        self._refresh_banner()

    def release_video(self) -> float:
        """Nhả tệp video đang mở trước một thao tác xóa/ghi đè tệp đó.

        Trên Windows, trình phát giữ tệp đang mở nên mọi lệnh xóa
        dubbed_video.mp4 (khi sửa cấu trúc câu hay xuất lại) đều vấp
        WinError 32. Trả về vị trí đang xem để mở lại đúng chỗ.
        """
        position = self.player.position()
        self.player.release()
        return position

    def restore_video(self, position: float | None) -> None:
        """Mở lại video sau khi đã nhả, quay về đúng thời điểm đang xem.

        Video kết quả có thể vừa bị xóa để làm mới — khi đó rơi về video
        gốc, người dùng vẫn xem tiếp được và phụ đề xem trước vẫn chạy.
        """
        if position is None:
            return
        candidates = (self._project.output_path if self._project else "",
                      self._state.video_path if self._state else "")
        target = next((p for p in candidates if p and os.path.isfile(p)), "")
        if not target:
            self.player.show_empty()
            return
        if self.player.open(target):
            self.player.set_segments(self._segments,
                                     self._state.target.text_field)
            self._sync_overlay(target)
            self.player.seek(position)

    def report_error(self, message: str) -> None:
        """Hiện lỗi của một thao tác sửa câu bằng lời thường."""
        ConfirmDialog.show_error(
            self, "Không thực hiện được thao tác này", message)

    def work_dir(self) -> str:
        return self._work_dir

    def target_key(self) -> str:
        return self._state.target.key if self._state else "vi"

    # -- Mở tệp và thư mục ---------------------------------------------
    def _open_work_folder(self) -> None:
        ok, message = open_folder(self._work_dir)
        if not ok:
            TOASTS.warn(message)

    def _open_subtitle(self) -> None:
        path = os.path.join(self._work_dir, self._state.target.srt_name)
        ok, message = open_file(path)
        if not ok:
            TOASTS.warn(message)

    def _open_youtube(self) -> None:
        from autodub.workdir import youtube_dir

        ok, message = open_folder(youtube_dir(self._work_dir))
        if not ok:
            TOASTS.warn(message)

    def _open_other_folder(self) -> None:
        """Mở một thư mục dự án bất kỳ, giữ chức năng của bản cũ."""
        path = QFileDialog.getExistingDirectory(
            self, "Chọn thư mục dự án", "output")
        if path:
            self.open_work_dir(path)

    # -- Phím tắt ------------------------------------------------------
    def undo(self) -> None:
        self._undo.undo()

    def redo(self) -> None:
        self._undo.redo()

    def save_now(self) -> None:
        """Lưu ngay, dùng cho phím tắt Ctrl+S."""
        self._save_timer.stop()
        self._flush_edits()

    def delete_selected(self) -> None:
        seg_id = self.subtitles.selected_id()
        if seg_id > 0:
            self._delete_segment(seg_id)

    def focus_search(self) -> None:
        self.subtitles.focus_search()

    def toggle_play(self) -> None:
        self.player.toggle_play()

    def open_export_tab(self) -> None:
        self._show_tab("export")

    # -- Vòng đời ------------------------------------------------------
    def on_breakpoint(self, name: str) -> None:
        """Cửa sổ hẹp thì thu bớt phần bảng bên phải."""
        ratios = {"xl": (62, 38), "lg": (58, 42), "md": (55, 45),
                  "sm": (50, 50)}
        left, right = ratios.get(name, (62, 38))
        self.splitter.setStretchFactor(0, left)
        self.splitter.setStretchFactor(1, right)

    def is_running(self) -> bool:
        return any(w is not None and w.isRunning()
                   for w in (self._resynth_worker, self._rebuild_worker,
                             self._preview_seg_worker,
                             self._export_subs_file_worker,
                             self._export_audio_worker))

    def shutdown(self) -> None:
        for worker in (self._resynth_worker, self._rebuild_worker,
                       self._preview_seg_worker,
                       self._export_subs_file_worker,
                       self._export_audio_worker):
            if con_song(worker) and worker.isRunning():
                worker.cancel()
                worker.wait(5000)
        # Worker thumbnail chỉ chạy ffmpeg ngắn — hủy rồi chờ nhanh.
        if con_song(self._thumb_worker) and self._thumb_worker.isRunning():
            self._thumb_worker.cancel()
            self._thumb_worker.wait(2000)

    def cleanup(self) -> None:
        # app.quit() có thể bỏ qua closeEvent → shutdown() chưa chắc đã chạy.
        # Gọi lại ở đây (idempotent) để không QThread nào bị hủy khi còn chạy
        # (0xC0000409 trên Windows).
        self.shutdown()
        self.save_now()
        self.player.cleanup()
        self._preview.cleanup()
        if con_song(self._wave_worker) and self._wave_worker.isRunning():
            self._wave_worker.wait(2000)
        for worker in self._wave_workers:
            if con_song(worker) and worker.isRunning():
                worker.wait(2000)
