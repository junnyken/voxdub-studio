"""Cửa sổ chính và điểm khởi động của ứng dụng.

Bố cục: thanh bên trái, thanh tiêu đề và vùng nội dung xếp chồng. Mỗi trang
chỉ được dựng khi người dùng mở lần đầu, nhờ vậy ứng dụng khởi động nhanh.
"""
from __future__ import annotations

import os
import sys

# Windowed frozen builds have no Python console. The runner owns this path.
_SMOKE_TRACE = None
if os.environ.get("AUTODUB_SMOKE") == "1" and os.environ.get("AUTODUB_SMOKE_TRACE"):
    import faulthandler
    _SMOKE_TRACE = open(os.environ["AUTODUB_SMOKE_TRACE"], "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _SMOKE_TRACE
    faulthandler.enable(file=_SMOKE_TRACE)
    faulthandler.dump_traceback_later(45, repeat=True, file=_SMOKE_TRACE)


def _smoke_stage(stage: str) -> None:
    if _SMOKE_TRACE is not None:
        import time
        print(f"{time.monotonic():.3f} {stage}", file=_SMOKE_TRACE, flush=True)


_smoke_stage("app-import; smoke=" + repr(os.environ.get("AUTODUB_SMOKE")))

# Explicit integrated diagnostic dispatches before normal GUI/config imports.
if "--tu-kiem-integrated" in sys.argv[1:]:
    from autodub_gui.tu_kiem_integrated import chay as _integrated_smoke
    raise SystemExit(_integrated_smoke(sys.argv[1:]))

# Offline packaged QUICK smoke must exit before GUI/config/model imports.
if "--tu-kiem-quick-template" in sys.argv[1:]:
    from autodub_gui.tu_kiem_quick_template import chay as _quick_smoke
    raise SystemExit(_quick_smoke(sys.argv[1:]))

from autodub_gui import _frozen

_smoke_stage("frozen-init")
_frozen.init()  # phải chạy trước mọi thứ khác: PATH, PLAYWRIGHT_BROWSERS_PATH, chdir

_smoke_stage("qt-import")
from PySide6.QtCore import QEvent, QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QIcon, QKeyEvent
from PySide6.QtWidgets import (
    QApplication, QHBoxLayout, QMainWindow, QMessageBox, QStackedWidget,
    QVBoxLayout, QWidget,
)

from autodub.config import Settings
from autodub.utils import setup_logging
from autodub_gui import icons, theme, tokens
from autodub_gui.startup_check import check_startup
from autodub_gui.run_state import REGISTRY
from autodub_gui.shell import AppHeader, NotificationPopup, Sidebar
from autodub_gui.ui.modal import ConfirmDialog
from autodub_gui.ui.style import panel_background
from autodub_gui.ui.toast import TOASTS

APP_NAME = "VoxDub Studio"
APP_TAGLINE = "Lồng tiếng video bằng AI"
logger = setup_logging("autodub_gui.app")

APP_VERSION = "3.17.23"

# -- Danh mục trang ----------------------------------------------------
ROW_HOME, ROW_NEW, ROW_PROJECTS, ROW_BATCH, ROW_DOWNLOAD = 0, 1, 2, 3, 4
ROW_SETTINGS, ROW_HELP = 5, 6
ROW_EDITOR = 7          # trang ngữ cảnh (ẩn header khi mở)

# Trang công cụ (mới — trang riêng, không phải shortcut vào Settings)
ROW_VOICE    = 8    # Giọng đọc AI
ROW_TRANSLATE = 9   # Dịch thuật
ROW_SUBTITLE  = 10  # Phụ đề
ROW_QUALITY   = 11  # Báo cáo chất lượng
ROW_SUBTITLE_TRANSLATE = 12  # Dịch phụ đề rời (mini-spec V14, docs/PLAN.md)

# Trang launcher editor (trung gian — không hiện trong sidebar)
ROW_EDITOR_LAUNCHER = 13

ROW_ACCOUNT = 14    # Tài khoản: ví Vox, kích hoạt mã, lịch sử
ROW_CHARACTERS = 15  # Hồ sơ nhân vật xuyên tập (mini-spec V62)
ROW_TRANSCRIBE = 16  # Chép lời: giọng nói -> văn bản (mini-spec V71)
ROW_PRODUCT_SCENE = 17  # Ảnh sản phẩm: dựng bối cảnh + cổng tuân thủ (C1)
ROW_BRAND_PROFILE = 18  # Hồ sơ Brand: nền tảng multi-tenant Phase H (mini-spec H1)
ROW_FLOW_BLUEPRINT = 19  # Phân tích cấu trúc video tham khảo (mini-spec H2)
ROW_BRAND_SCRIPT = 20  # Viết kịch bản cho thương hiệu (mini-spec H3)
ROW_STORYBOARD = 21    # Dựng video từ kịch bản (mini-spec H4e)
ROW_STORYBOARD_EDITOR = 22  # Chỉnh storyboard JSON + render bằng CLI
ROW_TEMPLATE_STUDIO = 23  # Original local-first templates; entry from home.

PAGE_COUNT = 24

# (số thứ tự, nhãn ở thanh bên, tiêu đề trang, mô tả trang, biểu tượng, nhóm)
PAGES: list[tuple[int, str, str, str, object, str]] = [
    # Nhóm "main" — LUỒNG LÀM VIỆC
    (ROW_HOME,      "Trang chủ",         "Chào {name}!",
     "Biến video của bạn thành nội dung tiếng Việt tự nhiên",
     icons.home, "main"),
    (ROW_NEW,       "Tạo dự án",         "Tạo dự án mới",
     "Lồng tiếng video chuyên nghiệp với AI",
     icons.file_plus, "main"),
    (ROW_PROJECTS,  "Dự án",             "Dự án của tôi",
     "Toàn bộ video đã và đang xử lý",
     icons.folder, "main"),
    (ROW_EDITOR,    "Trình chỉnh sửa",   "Trình chỉnh sửa",
     "Chỉnh sửa phụ đề, giọng đọc và xuất video",
     icons.edit, "main"),
    (ROW_BATCH,     "Xử lý hàng loạt",   "Xử lý hàng loạt",
     "Lồng tiếng nhiều video cùng lúc",
     icons.layers, "main"),
    (ROW_DOWNLOAD,  "Tải xuống",         "Tải xuống",
     "Chỉ tải video về máy, không lồng tiếng",
     icons.download, "main"),
    # Nhóm "tools" — CÔNG CỤ (trang riêng)
    (ROW_VOICE,     "Giọng đọc AI",      "Giọng đọc AI",
     "Quản lý và tùy chỉnh giọng đọc",
     icons.user, "tools"),
    (ROW_TRANSLATE, "Dịch thuật",        "Dịch thuật",
     "Cấu hình engine dịch và kết nối API",
     icons.globe, "tools"),
    (ROW_SUBTITLE,  "Phụ đề",            "Phụ đề",
     "Tùy chỉnh kiểu dáng và bố cục phụ đề",
     icons.captions, "tools"),
    (ROW_QUALITY,   "Báo cáo chất lượng","Báo cáo chất lượng",
     "Thống kê ASR, dịch thuật và cảnh báo timing",
     icons.chart_bar, "tools"),
    (ROW_SUBTITLE_TRANSLATE, "Dịch phụ đề",  "Dịch phụ đề rời",
     "Dịch 1 file .srt/.vtt độc lập, không cần dự án lồng tiếng nào",
     icons.captions, "tools"),
    (ROW_CHARACTERS, "Hồ sơ nhân vật", "Hồ sơ nhân vật",
     "Giữ cùng một giọng cho cùng một nhân vật qua nhiều tập",
     icons.user, "tools"),
    (ROW_TRANSCRIBE, "Chép lời", "Chép lời",
     "Chuyển giọng nói thành văn bản từ liên kết, video hoặc file mp3",
     icons.captions, "tools"),
    (ROW_PRODUCT_SCENE, "Ảnh sản phẩm", "Ảnh sản phẩm",
     "Dựng bối cảnh mới cho ảnh sản phẩm, giữ nguyên bao bì để không "
     "vi phạm chính sách sàn",
     icons.image, "tools"),
    (ROW_BRAND_PROFILE, "Hồ sơ Brand", "Hồ sơ Brand",
     "Lưu sản phẩm, tone giọng và ràng buộc cho từng khách hàng — dùng lại "
     "cho các tính năng viết kịch bản/dựng video tự động",
     icons.user, "tools"),
    (ROW_FLOW_BLUEPRINT, "Phân tích cấu trúc", "Phân tích cấu trúc video tham khảo",
     "Đọc vai trò kể chuyện từng đoạn của một video tham khảo (mở hook, bằng "
     "chứng, cao trào, kêu gọi hành động…) để hiểu nhịp kể chuyện",
     icons.chart_bar, "tools"),
    # Nhóm "hidden": có trong PAGES (để có tiêu đề/điều hướng) nhưng KHÔNG
    # lên thanh bên — thanh bên đã kín ở màn 1080p, thêm mục thứ 21 là bắt
    # người dùng cuộn mới thấy hết (có test canh: test_sidebar_no_overlap).
    # Lối vào đặt ở cuối trang «Phân tích cấu trúc», và đó cũng đúng luồng
    # hơn: chưa phân tích nhịp thì chưa viết kịch bản được.
    (ROW_BRAND_SCRIPT, "Viết kịch bản", "Viết kịch bản cho thương hiệu",
     "Học nhịp kể chuyện từ video đã phân tích rồi viết kịch bản mới cho "
     "thương hiệu của bạn — tự đối chiếu để không trùng câu chữ nguồn",
     icons.edit, "hidden"),
    (ROW_STORYBOARD, "Dựng video", "Dựng video từ kịch bản",
     "Gán ảnh cho từng đoạn rồi dựng thành dự án mở được trong Trình chỉnh "
     "sửa — không tốn Vox",
     icons.image, "hidden"),
    (ROW_STORYBOARD_EDITOR, "Storyboard Editor", "Storyboard Editor",
     "Chỉnh scene, asset, thời lượng và render bằng cùng schema CLI",
     icons.edit, "hidden"),
    (ROW_TEMPLATE_STUDIO, "Template Studio", "Template Studio",
     "Tạo video local từ ba mẫu nguyên bản", icons.image, "hidden"),
    # Nhóm "second" — HỆ THỐNG
    (ROW_ACCOUNT,   "Tài khoản",         "Tài khoản",
     "Số Vox còn lại, kích hoạt mã và lịch sử sử dụng",
     icons.user, "second"),
    (ROW_SETTINGS,  "Cài đặt",           "Cài đặt",
     "Tùy chỉnh hệ thống theo nhu cầu của bạn",
     icons.gear, "second"),
    (ROW_HELP,      "Trợ giúp",          "Trợ giúp",
     "Hướng dẫn, khắc phục sự cố, thông tin phiên bản",
     icons.help_circle, "second"),
]

_PAGE_BY_ROW = {p[0]: p for p in PAGES}

# Mốc chiều rộng cửa sổ và bề rộng thanh bên tương ứng
_BREAKPOINTS = (
    (1440, "xl", tokens.SIDEBAR_W),
    (1200, "lg", tokens.SIDEBAR_W_COMPACT),
    (1024, "md", tokens.SIDEBAR_W_COMPACT),
    (0, "sm", tokens.SIDEBAR_W_ICON),
)

_MIN_W, _MIN_H = 1024, 680
_START_W, _START_H = 1360, 820
_STARTUP_RECHECK_MS = 30 * 60 * 1000
_SMOKE_DELAY_MS = 1500
_VIDEO_PROBE_MS = 4000     # thời gian chờ tối đa khi thử giải mã video

# Dựng sẵn các trang sau khi cửa sổ hiện lên: trang hay dùng trước, trang
# nặng nhất (Cài đặt) dựng sớm để lần bấm đầu tiên không phải chờ.
_PREWARM_ORDER = (ROW_HELP, ROW_SETTINGS, ROW_NEW, ROW_PROJECTS,
                  ROW_BATCH, ROW_DOWNLOAD, ROW_EDITOR,
                  ROW_VOICE, ROW_TRANSLATE, ROW_SUBTITLE, ROW_QUALITY,
                  ROW_SUBTITLE_TRANSLATE,
                  ROW_EDITOR_LAUNCHER, ROW_ACCOUNT, ROW_CHARACTERS,
                  ROW_TRANSCRIBE)
_PREWARM_START_MS = 700     # chờ khung hình đầu vẽ xong rồi mới dựng
_PREWARM_GAP_MS = 250       # nghỉ giữa hai trang để giao diện luôn mượt
_PREFLIGHT_DELAY_MS = 1200  # kiểm tra máy sau khi cửa sổ đã hiện xong
_FIRST_RUN_DELAY_MS = 400   # màn chào lần đầu, ngay sau khung hình đầu tiên
_UPDATE_CHECK_DELAY_MS = 5000  # hỏi bản mới sau cùng, khi mọi thứ đã yên


class MainWindow(QMainWindow):
    """Cửa sổ chính: thanh bên, thanh tiêu đề và vùng nội dung."""

    breakpoint_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(_START_W, _START_H)
        self.setMinimumSize(_MIN_W, _MIN_H)
        self._startup_watcher: QThread | None = None
        self._status_worker: QThread | None = None
        from autodub_gui.credit_widget import CreditWidget
        self.credit_badge = CreditWidget()
        self.credit_badge.clicked.connect(lambda: self.switch_page(ROW_ACCOUNT))
        self._force_close = False
        self._breakpoint = ""
        self._page_widgets: dict[int, QWidget] = {}

        central = QWidget()
        panel_background(central, tokens.BG_APP)
        layout = QHBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.sidebar = self._build_sidebar()
        layout.addWidget(self.sidebar)
        layout.addWidget(self._build_content(), 1)
        self.setCentralWidget(central)

        self._build_status_bar()
        TOASTS.attach(self)

        self.popup = NotificationPopup(self)
        self.popup.activity_opened.connect(self.open_editor)

        REGISTRY.activity_added.connect(self._on_activity)
        self.switch_page(ROW_HOME)
        self.refresh_system_status()
        self._install_shortcuts()
        self._schedule_prewarm()
        # Kiểm tra tiền chuyến bay sau khi cửa sổ đã hiện — không chặn mở app.
        self._preflight_worker: QThread | None = None
        QTimer.singleShot(_PREFLIGHT_DELAY_MS, self._run_preflight)
        # Màn chào lần chạy đầu tiên — hiện trước kiểm tra tiền chuyến bay
        # để người mới thấy bức tranh chung trước khi bị hỏi từng thứ thiếu.
        QTimer.singleShot(_FIRST_RUN_DELAY_MS, self._maybe_first_run)
        # Hỏi GitHub có bản mới không — nền, im lặng khi lỗi mạng.
        self._update_worker: QThread | None = None
        QTimer.singleShot(_UPDATE_CHECK_DELAY_MS, self._check_updates)

    # -- Dựng sẵn các trang lúc máy rảnh -------------------------------
    def _schedule_prewarm(self) -> None:
        """Dựng trước các trang còn lại ngay sau khi cửa sổ hiện lên.

        Trang được dựng lần đầu lúc người dùng bấm vào nó, nên lần bấm đầu
        tiên phải chờ (trang Cài đặt nhiều ô nhất, mất khoảng một giây). Dựng
        sẵn từng trang một trong lúc máy rảnh khiến mọi lần bấm sau đều mở
        tức thì, mà vẫn không làm chậm lúc mở ứng dụng.
        """
        self._prewarm_queue = list(_PREWARM_ORDER)
        QTimer.singleShot(_PREWARM_START_MS, self._prewarm_next)

    def _prewarm_next(self) -> None:
        while self._prewarm_queue:
            row = self._prewarm_queue.pop(0)
            if row in self._page_widgets:
                continue
            try:
                self._ensure_page(row)
            except Exception:  # noqa: BLE001 — dựng sẵn hỏng thì để lúc bấm dựng lại
                self._page_widgets.pop(row, None)
            break
        if self._prewarm_queue:
            QTimer.singleShot(_PREWARM_GAP_MS, self._prewarm_next)

    def _install_shortcuts(self) -> None:
        """Đăng ký phím tắt dùng chung ngay khi cửa sổ được dựng."""
        from autodub_gui.shortcuts import install_global_shortcuts

        install_global_shortcuts(self)

    # -- Dựng giao diện ------------------------------------------------
    def _build_sidebar(self) -> Sidebar:
        from autodub.saas_client import is_configured

        # Chạy thuần trên máy thì không có ví Vox — trang Tài khoản chỉ toàn
        # ô trống, giấu đi thay vì để người dùng bấm vào rồi ngơ ngác.
        rows = [p for p in PAGES
                if p[0] != ROW_ACCOUNT or is_configured()]
        main   = [(p[0], p[1], p[4]) for p in rows if p[5] == "main"]
        tools  = [(p[0], p[1], p[4]) for p in rows if p[5] == "tools"]
        second = [(p[0], p[1], p[4]) for p in rows if p[5] == "second"]
        sidebar = Sidebar(main, tools, second, APP_VERSION)
        sidebar.page_requested.connect(self.switch_page)
        sidebar.settings_requested.connect(lambda: self.switch_page(ROW_SETTINGS))
        sidebar.account_requested.connect(self._open_display_name_setting)
        sidebar.status_card.recheck_requested.connect(self.refresh_system_status)
        return sidebar

    def _open_tool(self, key: str) -> None:
        """Compat: nếu còn code cũ gọi _open_tool, chuyển sang trang tương ứng."""
        mapping = {"voice": ROW_VOICE, "translate": ROW_TRANSLATE,
                   "subtitle": ROW_SUBTITLE}
        row = mapping.get(key, ROW_SETTINGS)
        if row == ROW_SETTINGS:
            self.switch_page(ROW_SETTINGS)
            page = self._page_widgets.get(ROW_SETTINGS)
            if page is not None and hasattr(page, "open_tool"):
                page.open_tool(key)
        else:
            self.switch_page(row)

    def _build_content(self) -> QWidget:
        content = QWidget()
        panel_background(content, tokens.BG_MAIN)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.header = AppHeader()
        self.header.notifications_clicked.connect(self._show_notifications)
        self.header.help_clicked.connect(lambda: self.switch_page(ROW_HELP))
        # Huy hiệu Vox nằm cố định trên thanh tiêu đề (không phải nút của
        # từng trang) — người dùng phải thấy tài nguyên của mình ở mọi trang.
        self.header.set_persistent(self.credit_badge)
        layout.addWidget(self.header)

        self.pages = QStackedWidget()
        panel_background(self.pages, tokens.BG_MAIN)
        layout.addWidget(self.pages, 1)
        return content

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        bar.setStyleSheet(
            f"QStatusBar {{ background: {tokens.BG_SIDEBAR}; "
            f"color: {tokens.TEXT_SECONDARY}; "
            f"border-top: 1px solid {tokens.BORDER_SUBTLE}; "
            f"font-size: {tokens.FS_LABEL}px; padding: 4px 12px; }}")
        bar.showMessage("Sẵn sàng")

    # -- Điều hướng ----------------------------------------------------
    def _ensure_page(self, row: int) -> QWidget:
        """Dựng trang lần đầu được yêu cầu rồi giữ lại để dùng tiếp."""
        page = self._page_widgets.get(row)
        if page is not None:
            return page
        page = self._create_page(row)
        self._page_widgets[row] = page
        self.pages.addWidget(page)
        return page

    def _create_page(self, row: int) -> QWidget:
        """Nạp mô đun của trang đúng lúc cần, giúp ứng dụng mở nhanh hơn."""
        if row == ROW_HOME:
            from autodub_gui.pages.home_page import HomePage
            page = HomePage(self._fresh_settings, self.pages)
            page.create_requested.connect(self._start_new_project)
            page.projects_requested.connect(lambda: self.switch_page(ROW_PROJECTS))
            page.edit_requested.connect(self.open_editor)
            page.template_studio_requested.connect(lambda: self.switch_page(ROW_TEMPLATE_STUDIO))
            page.batch_requested.connect(lambda: self.switch_page(ROW_BATCH))
            page.voices_requested.connect(lambda: self._open_tool("voice"))
            page.settings_requested.connect(
                lambda: self.switch_page(ROW_SETTINGS))
        elif row == ROW_NEW:
            from autodub_gui.pages.new_project_page import NewProjectPage
            page = NewProjectPage(self._fresh_settings, self.pages)
            page.settings_needed.connect(lambda _m: self.switch_page(ROW_SETTINGS))
            page.edit_requested.connect(self.open_editor)
            page.home_requested.connect(lambda: self.switch_page(ROW_HOME))
            page.balance_changed.connect(self.credit_badge.set_balance)
        elif row == ROW_PROJECTS:
            from autodub_gui.pages.projects_page import ProjectsPage
            page = ProjectsPage(self._fresh_settings, self.pages)
            page.edit_requested.connect(self.open_editor)
            page.create_requested.connect(lambda: self.switch_page(ROW_NEW))
            page.settings_requested.connect(lambda: self.switch_page(ROW_SETTINGS))
        elif row == ROW_BATCH:
            from autodub_gui.pages.batch_page import BatchPage
            page = BatchPage(self._fresh_settings, self.pages)
            page.settings_needed.connect(lambda _m: self.switch_page(ROW_SETTINGS))
        elif row == ROW_DOWNLOAD:
            from autodub_gui.pages.download_page import DownloadPage
            page = DownloadPage(self.pages)
        elif row == ROW_SETTINGS:
            from autodub_gui.pages.settings_page import SettingsPage
            page = SettingsPage(self.pages)
            page.saved.connect(self._on_settings_saved)
        elif row == ROW_HELP:
            from autodub_gui.pages.help_page import HelpPage
            page = HelpPage(self._fresh_settings, self.pages)
            page.settings_requested.connect(lambda: self.switch_page(ROW_SETTINGS))
        elif row == ROW_EDITOR:
            from autodub_gui.pages.editor_page import EditorPage
            page = EditorPage(self._fresh_settings, self.pages)
            page.settings_needed.connect(lambda _m: self.switch_page(ROW_SETTINGS))
            page.close_requested.connect(lambda: self.switch_page(ROW_PROJECTS))
        elif row == ROW_VOICE:
            from autodub_gui.pages.voice_tool_page import VoiceToolPage
            page = VoiceToolPage(self._fresh_settings, self.pages)
        elif row == ROW_TRANSLATE:
            from autodub_gui.pages.translate_tool_page import TranslateToolPage
            page = TranslateToolPage(self._fresh_settings, self.pages)
        elif row == ROW_SUBTITLE:
            from autodub_gui.pages.subtitle_tool_page import SubtitleToolPage
            page = SubtitleToolPage(self._fresh_settings, self.pages)
        elif row == ROW_QUALITY:
            from autodub_gui.pages.quality_page import QualityPage
            page = QualityPage(self._fresh_settings, self.pages)
        elif row == ROW_SUBTITLE_TRANSLATE:
            from autodub_gui.pages.subtitle_translate_page import (
                SubtitleTranslatePage,
            )
            page = SubtitleTranslatePage(self._fresh_settings, self.pages)
        elif row == ROW_CHARACTERS:
            from autodub_gui.pages.character_page import CharacterPage
            page = CharacterPage(self._fresh_settings, self.pages)
        elif row == ROW_TRANSCRIBE:
            from autodub_gui.pages.transcribe_page import TranscribePage
            page = TranscribePage(self._fresh_settings, self.pages)
        elif row == ROW_PRODUCT_SCENE:
            from autodub_gui.pages.product_scene_page import ProductScenePage
            page = ProductScenePage(self._fresh_settings, self.pages)
        elif row == ROW_BRAND_PROFILE:
            from autodub_gui.pages.brand_profile_page import BrandProfilePage
            page = BrandProfilePage(self.pages)
        elif row == ROW_FLOW_BLUEPRINT:
            from autodub_gui.pages.flow_blueprint_page import FlowBlueprintPage
            page = FlowBlueprintPage(self._fresh_settings, self.pages)
            page.brand_script_requested.connect(
                lambda: self.switch_page(ROW_BRAND_SCRIPT))
            self._noi_dai_phase_h(page)
        elif row == ROW_BRAND_SCRIPT:
            from autodub_gui.pages.brand_script_page import BrandScriptPage
            page = BrandScriptPage(self._fresh_settings, self.pages)
            page.storyboard_requested.connect(self.open_storyboard)
            self._noi_dai_phase_h(page)
        elif row == ROW_STORYBOARD:
            from autodub_gui.pages.storyboard_page import StoryboardPage
            page = StoryboardPage(self._fresh_settings, self.pages)
            page.open_editor_requested.connect(self.open_editor)
            self._noi_dai_phase_h(page)
        elif row == ROW_STORYBOARD_EDITOR:
            from autodub_gui.storyboard_editor import StoryboardEditorPage
            page = StoryboardEditorPage(self.pages)
        elif row == ROW_TEMPLATE_STUDIO:
            from autodub_gui.template_studio_page import TemplateStudioPage
            page = TemplateStudioPage(self.pages)
        elif row == ROW_ACCOUNT:
            from autodub_gui.pages.account_page import AccountPage
            page = AccountPage(self._fresh_settings, self.pages)
            page.balance_changed.connect(self.credit_badge.set_balance)
        elif row == ROW_EDITOR_LAUNCHER:
            from autodub_gui.pages.editor_launcher_page import EditorLauncherPage
            page = EditorLauncherPage(self._fresh_settings, self.pages)
            page.open_requested.connect(self.open_editor)
        else:
            from autodub_gui.ui.empty import EmptyState
            page = EmptyState("Trang không xác định", f"ROW={row}")
        return page

    def switch_page(self, row: int) -> None:
        """Chuyển sang một trang, có hỏi trước nếu trang cũ còn việc dở."""
        # ROW_EDITOR đặc biệt: nếu chưa có project mở → vào launcher
        if row == ROW_EDITOR:
            editor = self._page_widgets.get(ROW_EDITOR)
            if editor is None or not getattr(editor, "_work_dir", ""):
                row = ROW_EDITOR_LAUNCHER

        current = self.pages.currentWidget()
        if current is not None and self._blocked_by_unsaved(current):
            self.sidebar.select_row(self._row_of(current))
            return
        page = self._ensure_page(row)
        self.pages.setCurrentWidget(page)
        self.sidebar.select_row(row)
        self._apply_header(row)
        if hasattr(page, "on_shown"):
            page.on_shown()
        if self._breakpoint and hasattr(page, "on_breakpoint"):
            page.on_breakpoint(self._breakpoint)

    def _row_of(self, page: QWidget) -> int:
        for row, widget in self._page_widgets.items():
            if widget is page:
                return row
        return ROW_HOME

    def _blocked_by_unsaved(self, page: QWidget) -> bool:
        """True khi người dùng chọn ở lại vì trang còn thay đổi chưa lưu."""
        if not hasattr(page, "has_unsaved_changes"):
            return False
        if not page.has_unsaved_changes():
            return False
        from autodub_gui.ui.modal import confirm_discard
        return not confirm_discard(self, "Trang này")

    def _apply_header(self, row: int) -> None:
        """Đổi tiêu đề, ẩn thanh tiêu đề khi vào Trình chỉnh sửa."""
        if row in (ROW_EDITOR, ROW_EDITOR_LAUNCHER):
            self.header.setVisible(False)
            return
        self.header.setVisible(True)
        _row, _label, title, subtitle, _icon, _group = _PAGE_BY_ROW[row]
        from autodub_gui.shell import display_name
        self.header.set_page(title.format(name=display_name()), subtitle)
        self.header.set_actions(self._header_actions(row))

    def _header_actions(self, row: int) -> list[QWidget]:
        """Các nút riêng của từng trang trên thanh tiêu đề (dựng mới mỗi lần)."""
        if row != ROW_HOME:
            return []
        from autodub_gui.ui.buttons import GhostButton, PrimaryButton

        btn_import = GhostButton("Nhập video")
        btn_import.clicked.connect(self._browse_home_video)
        btn_new = PrimaryButton("+ Tạo dự án mới")
        btn_new.clicked.connect(lambda: self._start_new_project())
        return [btn_import, btn_new]

    def _browse_home_video(self) -> None:
        page = self._page_widgets.get(ROW_HOME)
        if page is not None and hasattr(page, "dropzone"):
            page.dropzone.browse()

    #: H5 — ba bước của dải điều hướng ứng với ba trang có thật.
    HANG_PHASE_H = (ROW_FLOW_BLUEPRINT, ROW_BRAND_SCRIPT, ROW_STORYBOARD)

    def _noi_dai_phase_h(self, page) -> None:
        """Nối dải điều hướng của một trang Phase H vào `switch_page` SẴN CÓ.

        Cố ý đi qua `switch_page` chứ không tự đổi trang: hàm đó còn mang chốt
        `_blocked_by_unsaved` (hỏi trước khi rời trang còn việc dở). Dựng một
        đường chuyển trang thứ hai là bỏ qua chốt ấy mà không ai nhận ra.
        """
        dai = getattr(page, "ribbon", None)
        if dai is None:
            return
        dai.buoc_duoc_chon.connect(
            lambda i: self.switch_page(self.HANG_PHASE_H[i])
            if 0 <= i < len(self.HANG_PHASE_H) else None)

    def open_storyboard(self, kich_ban: dict) -> None:
        """Mở trang dựng video với một kịch bản đã duyệt (mini-spec H4e)."""
        self.switch_page(ROW_STORYBOARD)
        trang = self._ensure_page(ROW_STORYBOARD)
        trang.dat_kich_ban(kich_ban)

    def open_editor(self, work_dir: str, segment_id: int | str | None = None) -> None:
        """Mở một dự án trong Trình chỉnh sửa."""
        if not work_dir:
            return
        self.switch_page(ROW_EDITOR)
        editor = self._ensure_page(ROW_EDITOR)
        loaded = editor.open_work_dir(work_dir)
        if loaded is not True:
            return
        from pathlib import Path
        if Path(editor._work_dir).resolve() != Path(work_dir).resolve():
            return
        if segment_id is not None:
            editor.navigate_to_segment(segment_id)
        # Cập nhật launcher banner để hiện project đang mở
        launcher = self._page_widgets.get(ROW_EDITOR_LAUNCHER)
        if launcher and hasattr(launcher, "set_current_project"):
            from pathlib import Path
            title = Path(work_dir).stem
            launcher.set_current_project(work_dir, title)

    def _start_new_project(self, file_path: str = "") -> None:
        """Sang trang Tạo dự án, điền sẵn tệp nếu người dùng vừa kéo thả."""
        self.switch_page(ROW_NEW)
        page = self._ensure_page(ROW_NEW)
        if file_path and hasattr(page, "preload_file"):
            page.preload_file(file_path)

    def _open_display_name_setting(self) -> None:
        self.switch_page(ROW_SETTINGS)
        page = self._page_widgets.get(ROW_SETTINGS)
        if page is not None and hasattr(page, "focus_display_name"):
            page.focus_display_name()

    def _on_settings_saved(self) -> None:
        TOASTS.success("Đã lưu cài đặt")
        self.statusBar().showMessage("Đã lưu cài đặt", 4000)
        self.sidebar.refresh_name()
        self._apply_header(self._row_of(self.pages.currentWidget()))
        self.refresh_system_status()

    # -- Trạng thái hệ thống -------------------------------------------
    def refresh_system_status(self) -> None:
        """Đọc lại cấu hình ở luồng nền rồi cập nhật thẻ ở thanh bên."""
        if self._status_worker is not None and self._status_worker.isRunning():
            return
        from autodub_gui.workers import SystemStatusWorker

        worker = SystemStatusWorker(self)
        self.sidebar.status_card.set_checking()
        worker.ready.connect(self._apply_system_status)
        worker.finished.connect(self.sidebar.status_card.set_checked)
        self._status_worker = worker
        worker.start()

    def _apply_system_status(self, result: dict) -> None:
        for key, (text, ok) in result.items():
            self.sidebar.status_card.set_row(key, text, ok)

    # -- Kiểm tra tiền chuyến bay --------------------------------------
    def _maybe_first_run(self) -> None:
        """Hiện wizard cài đặt nếu đây là lần chạy đầu tiên trên máy này."""
        try:
            from autodub_gui.setup_wizard import maybe_show_setup_wizard
            showed = maybe_show_setup_wizard(self)
        except Exception as e:  # noqa: BLE001 — wizard hỏng không được chặn app
            # V83: chỗ này nuốt im lặng một `AttributeError` (icons.brand_logo
            # không tồn tại) qua NHIỀU bản phát hành — trình cài đặt tự động
            # chưa từng chạy được lần nào mà không ai biết, người dùng phải tự
            # cài tay tất cả. Không chặn app, nhưng phải để lại dấu vết.
            logger.exception("Trình cài đặt không mở được: %s", e)
            TOASTS.warn("Không mở được trình cài đặt tự động — xem nhật ký.")
            showed = False

        # Fallback: nếu wizard không hiện thì vẫn kiểm tra first_run cũ
        if not showed:
            try:
                from autodub_gui.first_run import maybe_show_first_run
                maybe_show_first_run(self)
            except Exception:  # noqa: BLE001 — nhánh dự phòng, nhánh chính đã có log
                pass

    def _check_updates(self) -> None:
        """Hỏi bản mới ở luồng nền; chỉ báo nhẹ khi thực sự có bản mới."""
        if os.environ.get("AUTODUB_SMOKE") == "1":
            return  # phiên chạy thử tự động không gọi mạng
        from autodub_gui.workers import UpdateCheckWorker

        try:
            repo = Settings.load(override=True).update_repo
        except Exception as e:  # noqa: BLE001 — cấu hình hỏng thì bỏ qua lượt này
            logger.debug(f"Bỏ qua lượt kiểm bản mới ({e})")
            return
        if not repo:
            return
        worker = UpdateCheckWorker(repo, APP_VERSION, self)
        worker.found.connect(self._on_update_found)
        self._update_worker = worker
        worker.start()

    def _on_update_found(self, info) -> None:
        from autodub_gui.system_open import open_url

        TOASTS.info(
            f"Có bản VoxDub mới v{info.version} (bạn đang dùng v{APP_VERSION}).",
            action_label="Tải bản mới",
            on_action=lambda url=info.url: open_url(url))

    def _run_preflight(self) -> None:
        """Kiểm tra máy ở luồng nền; chỉ báo khi có mục chặn hoặc cảnh báo."""
        if os.environ.get("AUTODUB_SMOKE") == "1":
            return  # hộp thoại modal sẽ chặn phiên chạy thử tự động
        if self._preflight_worker is not None and self._preflight_worker.isRunning():
            return
        from autodub_gui.workers import PreflightWorker

        worker = PreflightWorker(self)
        worker.ready.connect(self._apply_preflight)
        self._preflight_worker = worker
        worker.start()

    def _apply_preflight(self, results: list) -> None:
        from autodub.preflight import blocking_failures, warnings_of

        failures = blocking_failures(results)
        warns = warnings_of(results)
        if not failures and not warns:
            return

        def _block(r) -> str:
            text = f"• {r.title}: {r.message}"
            if r.advice:
                text += f"\n  → {r.advice}"
            return text

        if failures:
            body = "\n\n".join(_block(r) for r in failures + warns)
            # V81 — FFmpeg là thứ ứng dụng TỰ TẢI ĐƯỢC. Bắt người dùng đọc
            # hướng dẫn tải tay rồi sửa PATH trong khi trình cài đặt nằm sẵn
            # trong app là bắt họ làm phần việc của mình.
            if any(r.key in ("ffmpeg", "ffprobe") for r in failures):
                dong_y, _ = ConfirmDialog.ask(
                    self, "Máy chưa đủ điều kiện lồng tiếng",
                    "Ứng dụng thiếu FFmpeg — thành phần bắt buộc để xử lý "
                    "video. Ứng dụng có thể tự tải về giúp bạn (~80 MB), "
                    "không cần cài đặt gì thêm.\n\n" + body,
                    kind="error", confirm_label="Tải giúp tôi",
                    cancel_label="Để sau")
                if dong_y:
                    self._chay_trinh_cai_dat()
                return
            ConfirmDialog.show_error(
                self, "Máy chưa đủ điều kiện lồng tiếng",
                "Ứng dụng phát hiện thiếu thành phần bắt buộc. Hãy xử lý các "
                "mục dưới đây rồi mở lại ứng dụng:\n\n" + body)
        else:
            for r in warns:
                TOASTS.warn(f"{r.title}: {r.message}")

    def _chay_trinh_cai_dat(self) -> None:
        """Mở trình cài đặt (trang FFmpeg) rồi kiểm lại điều kiện máy."""
        try:
            from autodub_gui.setup_wizard import SetupWizard
            SetupWizard(self).exec()
        except Exception as e:  # noqa: BLE001 — wizard hỏng không giết app
            TOASTS.warn(f"Không mở được trình cài đặt: {e}")
            return
        # Cài xong thì chạy lại preflight ngay, đừng bắt người dùng mở lại app.
        self._run_preflight()

    # -- Thông báo -----------------------------------------------------
    def _show_notifications(self) -> None:
        self.popup.show_under(self.header.bell.anchor())

    def _on_activity(self, activity) -> None:
        self.statusBar().showMessage(activity.text, 6000)

    # -- Kích thước cửa sổ ---------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802 — theo quy ước của Qt
        super().resizeEvent(event)
        width = self.width()
        for threshold, name, sidebar_w in _BREAKPOINTS:
            if width >= threshold:
                self.sidebar.set_width_mode(sidebar_w)
                if name != self._breakpoint:
                    self._breakpoint = name
                    self._notify_breakpoint(name)
                break
        TOASTS.reposition()

    def _notify_breakpoint(self, name: str) -> None:
        self.breakpoint_changed.emit(name)
        for page in self._page_widgets.values():
            if hasattr(page, "on_breakpoint"):
                page.on_breakpoint(name)

    # -- Vòng đời ------------------------------------------------------
    def _built_pages(self) -> list[QWidget]:
        return list(self._page_widgets.values())

    def _fresh_settings(self) -> Settings:
        """Đọc lại tệp cấu hình mỗi lần chạy để thay đổi có hiệu lực ngay."""
        return Settings.load(override=True)

    def closeEvent(self, event) -> None:  # noqa: N802 — theo quy ước của Qt
        # Storyboard ffmpeg has no cancellation API. Keep the event loop and
        # owner alive until finished, including the force-close path.
        if any(getattr(p, "defer_close", lambda: False)()
               for p in self._built_pages()):
            event.ignore()
            return
        running = [p for p in self._built_pages()
                   if hasattr(p, "is_running") and p.is_running()]
        if running and not self._force_close:
            confirmed, _ = ConfirmDialog.ask(
                self, "Đang có việc chạy dở",
                "Một tác vụ vẫn đang chạy. Nếu thoát bây giờ, phần đang làm "
                "sẽ dừng lại — nhưng tiến độ đã lưu trên đĩa vẫn còn, lần sau "
                "bạn có thể chạy tiếp từ chỗ dừng. Thoát luôn chứ?",
                kind="warning", confirm_label="Dừng và thoát",
                cancel_label="Ở lại")
            if not confirmed:
                event.ignore()
                return
        for page in running:
            page.shutdown()
        for page in self._built_pages():
            if hasattr(page, "cleanup"):
                page.cleanup()
        # Chờ mọi QThread phụ xong — hủy QThread đang chạy lúc teardown
        # sẽ làm Qt crash cứng (exit code 0xC0000409).
        for worker in (self._startup_watcher, self._status_worker,
                       self._preflight_worker, self._update_worker):
            if worker is not None and worker.isRunning():
                worker.wait(5000)
        self.credit_badge.wait_for_idle()
        event.accept()


class _NavKeyFilter(QObject):
    """Chặn ký tự rác do bộ gõ tiếng Việt sinh ra khi bấm phím mũi tên."""

    _NAV_KEYS = {Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up,
                 Qt.Key.Key_Down, Qt.Key.Key_Home, Qt.Key.Key_End,
                 Qt.Key.Key_PageUp, Qt.Key.Key_PageDown}

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 — theo quy ước của Qt
        if (event.type() == QEvent.Type.KeyPress
                and event.key() in self._NAV_KEYS and event.text()):
            clean = QKeyEvent(event.type(), event.key(), event.modifiers())
            QApplication.sendEvent(obj, clean)
            return True
        return False


def _smoke_qt_state(app: QApplication, window: MainWindow) -> list[str]:
    """Include unparented Python-owned QThreads, not only Qt child threads."""
    from autodub_gui.qt_song import con_song
    owners = [window, *window.findChildren(QObject)]
    busy = []
    finished = []
    seen = set()
    for worker in window.findChildren(QThread):
        if con_song(worker):
            seen.add(id(worker))
            if worker.isRunning():
                busy.append(f"QtChild:{type(worker).__name__}:{worker.objectName()}")
            else:
                finished.append(f"QtChild:{type(worker).__name__}:{worker.objectName()}")
    for owner in owners:
        for name, value in vars(owner).items():
            if isinstance(value, QThread) and con_song(value) and id(value) not in seen:
                seen.add(id(value))
                if value.isRunning():
                    busy.append(f"{type(owner).__name__}.{name}")
                else:
                    finished.append(f"{type(owner).__name__}.{name}")
    widgets = [(type(w).__name__, w.objectName(), w.isVisible())
               for w in app.topLevelWidgets()]
    _smoke_stage(f"shutdown-state; loopLevel={QThread.currentThread().loopLevel()}; "
                 f"closingDown={app.closingDown()}; quitLockEnabled={app.isQuitLockEnabled()}; "
                 f"quitOnLastWindowClosed={app.quitOnLastWindowClosed()}; "
                 f"topLevelWidgets={widgets!r}; runningQThreads={busy!r}; "
                 f"nonRunningQThreadRefs={finished!r}")
    return busy


def _schedule_smoke_shutdown(app, window, startup_timer, result, *, budget=30.0):
    """Drain work with the event loop alive, then use explicit Qt exit.

    Never force an unresolved QThread out of existence. A missed local deadline
    fails the smoke; the existing 180s runner remains the hard process bound if
    a worker or an existing synchronous shutdown method cannot finish.
    """
    import time
    deadline = time.monotonic() + budget
    startup_timer.stop()
    _smoke_qt_state(app, window)  # before any close/cancel operation
    # Closing a window must not trigger quit halfway through explicit teardown.
    app.setQuitOnLastWindowClosed(False)
    pages = window._built_pages()
    operations = []
    for page in pages:
        page._smoke_shutdown_stage = _smoke_stage
        for method in ("shutdown", "cleanup"):
            if hasattr(page, method):
                operations.append((f"{type(page).__name__}.{method}", getattr(page, method)))
    operations.append(("credit_badge.wait_for_idle", window.credit_badge.wait_for_idle))
    expired = False
    waiting = False

    def advance():
        nonlocal expired, waiting
        if time.monotonic() >= deadline and not expired:
            expired = True
            result["code"] = 1
            _smoke_stage("shutdown-deadline-exceeded; smoke failed; preserving live owners")
        busy = _smoke_qt_state(app, window)
        deferred = [type(p).__name__ for p in pages
                    if getattr(p, "defer_close", lambda: False)()]
        if busy or deferred:
            if not waiting:
                _smoke_stage(f"shutdown-wait; deferred={deferred!r}")
            waiting = True
            QTimer.singleShot(100, advance)
            return
        waiting = False
        if operations:
            name, operation = operations.pop(0)
            _smoke_stage(f"shutdown-begin:{name}")
            try:
                operation()
            except Exception:
                result["code"] = 1
                logger.exception("Smoke teardown failed: %s", name)
                _smoke_stage(f"shutdown-error:{name}")
            else:
                _smoke_stage(f"shutdown-end:{name}")
            QTimer.singleShot(0, advance)
            return
        window._force_close = True
        _smoke_stage("shutdown-begin:window.close")
        if not window.close():
            result["code"] = 1
            _smoke_stage("shutdown-close-rejected")
            QTimer.singleShot(100, advance)
            return
        _smoke_stage("shutdown-end:window.close")
        if _smoke_qt_state(app, window):
            QTimer.singleShot(100, advance)
            return
        # quit() sends a Qt Quit event which can be vetoed by widget close
        # handling. We have already drained and closed the owned window.
        _smoke_stage(f"shutdown-explicit-exit:{result['code']}")
        app.exit(result["code"])

    QTimer.singleShot(0, advance)


def _co_nhung_dia_chi() -> bool:
    """Bản này có địa chỉ máy chủ nhúng sẵn không (mini-spec C12).

    Đọc THẲNG tệp nhúng, không qua `resolve_api_url()`: hàm đó cố ý trả rỗng
    trong chế độ chạy thử tự động, nên hỏi nó ở đây thì lúc nào cũng nhận
    được câu "chưa nhúng".
    """
    try:
        from autodub_gui._embedded import VOXDUB_API_URL
    except ImportError:
        return False
    return bool(str(VOXDUB_API_URL).strip())


def _smoke_report(window: MainWindow) -> int:
    """Chế độ tự kiểm tra (AUTODUB_SMOKE=1): ghi kết quả chẩn đoán rồi thoát."""
    import json
    import shutil

    from autodub.utils import app_root

    for row in (*(p[0] for p in PAGES), ROW_EDITOR, ROW_EDITOR_LAUNCHER):
        _smoke_stage(f"page:{row}")
        window._ensure_page(row)

    _smoke_stage("settings-and-voices")
    settings = Settings.load(override=True)
    from autodub.speech.tts.voices import catalog

    checks = {
        "gui_constructed": window.pages.count() == PAGE_COUNT,
        "page_count": window.pages.count(),
        "app_root": app_root(),
        "cwd": os.getcwd(),
        "env_path_writable": True,
        "ffmpeg_found": bool(shutil.which("ffmpeg")),
        "ffprobe_found": bool(shutil.which("ffprobe")),
        "vieneu_installed": settings.vieneu_configured(),
        "voice_count": len(catalog(settings)),
        "translate_enabled": settings.translate_enabled,
        "worker_scripts_found": all(os.path.isfile(p) for p in (
            __import__("autodub.speech.tts.vieneu_vi",
                       fromlist=["_WORKER_SCRIPT"])._WORKER_SCRIPT,
            __import__("autodub.media.vocal_separator",
                       fromlist=["_WORKER_SCRIPT"])._WORKER_SCRIPT,
        )),
        "yt_dlp_importable": True,
        "faster_whisper_importable": True,
        "playwright_importable": True,
        "new_modules_importable": True,
        "multimedia_importable": True,
        "video_playable": None,
        "app_fonts_loaded": 0,
        # Địa chỉ máy chủ có được nhúng vào bản này không. Đọc THẲNG tệp
        # nhúng, không qua `resolve_api_url()` — hàm đó cố ý trả rỗng trong
        # chế độ chạy thử, nên hỏi nó ở đây là luôn nhận được câu "chưa".
        # Bản .exe thiếu địa chỉ này chạy hoàn toàn ngoại tuyến mà không có
        # một câu lỗi nào (bug 22/8/2026) — nên nó là mục PHẢI đạt.
        "api_url_nhung": _co_nhung_dia_chi(),
    }
    _smoke_stage("_probe_optional_imports")
    _probe_optional_imports(checks)
    _smoke_stage("_probe_video_playback")
    _probe_video_playback(checks, settings)
    _smoke_stage("_probe_env_file")
    _probe_env_file(checks)

    # faster_whisper/ctranslate2 bị autodub.spec CỐ Ý loại khỏi bản đóng gói
    # (_ML_PRUNE) — ASR chạy qua subprocess trong .venv-whisper riêng, exe
    # chính không cần import được. Coi faster_whisper_importable là bắt
    # buộc sẽ khiến MỌI bản build đúng kiến trúc tự fail smoke test — bug
    # thật tìm thấy lúc chạy release.yml lần đầu (2026-08-14, xem
    # docs/PLAN.md V38). Giữ lại trong `checks` để biết (thông tin), chỉ
    # bỏ khỏi danh sách bắt buộc.
    required = ("gui_constructed", "env_path_writable", "yt_dlp_importable",
                "worker_scripts_found", "new_modules_importable",
                "multimedia_importable")
    checks["ok"] = all(checks.get(k) for k in required)

    out = os.path.join(app_root(), "smoke_test_result.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(checks, f, ensure_ascii=False, indent=2)
    return 0 if checks["ok"] else 1


def _probe_optional_imports(checks: dict) -> None:
    """Thử nạp các thư viện tùy chọn, ghi lại thư viện nào thiếu."""
    probes = {
        "yt_dlp_importable": "yt_dlp",
        "faster_whisper_importable": "faster_whisper",
    }
    for key, module in probes.items():
        try:
            __import__(module)
        except Exception:  # noqa: BLE001 — thiếu thư viện tùy chọn là bình thường
            checks[key] = False
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception:  # noqa: BLE001 — hỏng import chính là kết quả cần ghi vào báo cáo
        checks["playwright_importable"] = False
    try:
        from PySide6.QtMultimedia import QMediaPlayer  # noqa: F401
        from PySide6.QtMultimediaWidgets import QGraphicsVideoItem  # noqa: F401
    except Exception as e:  # noqa: BLE001
        checks["multimedia_importable"] = False
        checks["multimedia_error"] = str(e)
    try:
        from autodub.media.timing import apply_soft_timing  # noqa: F401
        from autodub.speech.align import align_segments  # noqa: F401
        from autodub.speech.tts.voices import catalog  # noqa: F401
        from autodub.text.ass_karaoke import build_karaoke_ass  # noqa: F401
        from autodub.text.subtitles import refresh_subtitles  # noqa: F401
        from autodub.saas_client import SaasClient  # noqa: F401
        from autodub.text.translate_review import review_translations  # noqa: F401
        from autodub.text.translate_saas import translate_segments  # noqa: F401
    except Exception as e:  # noqa: BLE001
        checks["new_modules_importable"] = False
        checks["new_modules_error"] = str(e)
    try:
        from autodub_gui.fonts import load_app_fonts
        checks["app_fonts_loaded"] = len(load_app_fonts())
    except Exception:  # noqa: BLE001 — hỏng import chính là kết quả cần ghi vào báo cáo
        pass


def _probe_video_playback(checks: dict, settings) -> None:
    """Thử mở một video có thật xem bộ giải mã trong bản đóng gói có chạy không.

    Đây là phép thử quan trọng nhất của bản đóng gói: thiếu phần bổ trợ đa
    phương tiện thì Trình chỉnh sửa sẽ không phát được video, mà lỗi đó chỉ
    lộ ra khi người dùng mở dự án.
    """
    import glob

    from PySide6.QtCore import QEventLoop, QTimer, QUrl

    try:
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    except ImportError:
        checks["video_playable"] = False
        return

    pattern = os.path.join(settings.output_dir, "**", "dubbed_video.mp4")
    videos = glob.glob(pattern, recursive=True)
    if not videos:
        checks["video_probe"] = "không có video nào để thử"
        return

    # Giữ tham chiếu QAudioOutput — setAudioOutput KHÔNG giữ hộ; để GC dọn
    # trong khi player còn dùng sẽ crash native (0xC0000409) lúc thoát.
    audio_out = QAudioOutput()
    player = QMediaPlayer()
    player.setAudioOutput(audio_out)
    loop = QEventLoop()
    player.durationChanged.connect(lambda _d: loop.quit())
    player.errorOccurred.connect(lambda *_a: loop.quit())
    QTimer.singleShot(_VIDEO_PROBE_MS, loop.quit)
    player.setSource(QUrl.fromLocalFile(videos[0]))
    loop.exec()

    duration = player.duration()
    checks["video_playable"] = duration > 0
    checks["video_probe"] = f"{os.path.basename(videos[0])}: {duration} ms"

    # Nhả backend đa phương tiện TRƯỚC khi app thoát — không thì tiến trình
    # ffmpeg/WMF của Qt còn sống lúc teardown và exe chết với mã lỗi ảo.
    player.stop()
    player.setSource(QUrl())
    player.setAudioOutput(None)
    del player, audio_out


def _probe_env_file(checks: dict) -> None:
    """Kiểm tra tệp cấu hình có ghi được không."""
    try:
        from autodub_gui.env_store import ENV_PATH, read_env, write_env
        before = read_env()
        write_env({"_SMOKE_TEST": "1"})
        checks["env_path_writable"] = read_env().get("_SMOKE_TEST") == "1"
        write_env({"_SMOKE_TEST": ""})
        checks["env_path"] = ENV_PATH
        checks["env_existed_before"] = bool(before)
    except Exception as e:  # noqa: BLE001
        checks["env_path_writable"] = False
        checks["env_error"] = str(e)


def _install_startup_watch(window: MainWindow) -> QTimer:
    """Hỏi máy chủ lúc khởi động rồi định kỳ nửa tiếng một lần.

    Fail-closed lúc MỞ APP: không liên lạc được máy chủ thì không vào —
    chỉ có Thử lại hoặc Thoát. Nhưng GIỮA PHIÊN thì mất mạng không đá
    người dùng ra (đang xuất video mà rớt wifi không phải lỗi của họ);
    chỉ lệnh rõ ràng từ máy chủ — bảo trì, app quá cũ — mới đóng app.
    """

    class _StartupWatcher(QThread):
        def __init__(self, parent):
            super().__init__(parent)
            self.result = None

        def run(self):
            self.result = check_startup(APP_VERSION)

    def _recheck(initial: bool = False) -> None:
        old = window._startup_watcher
        if old is not None and old.isRunning():
            return
        watcher = _StartupWatcher(window)

        def _done():
            result = watcher.result
            if result is None:
                return
            if not result.allowed:
                if result.offline:
                    if not initial:
                        return  # rớt mạng giữa phiên: lần kiểm tra sau tự xử
                    box = QMessageBox(window)
                    box.setIcon(QMessageBox.Icon.Critical)
                    box.setWindowTitle(APP_NAME)
                    box.setText(result.message)
                    retry = box.addButton("Thử lại", QMessageBox.ButtonRole.AcceptRole)
                    box.addButton("Thoát", QMessageBox.ButtonRole.RejectRole)
                    box.exec()
                    if box.clickedButton() is retry:
                        _recheck(initial=True)
                        return
                else:
                    QMessageBox.critical(window, APP_NAME, result.message)
                window._force_close = True
                window.close()
                return
            config = result.config or {}
            window.credit_badge.set_credit_enabled(
                bool(config.get("creditEnabled", True)))
            device = result.device or {}
            if device:
                window.credit_badge.set_balance(int(device.get("balance", 0)))

        watcher.finished.connect(_done)
        window._startup_watcher = watcher
        watcher.start()

    QTimer.singleShot(0, lambda: _recheck(initial=True))
    timer = QTimer(window)
    timer.setInterval(_STARTUP_RECHECK_MS)
    timer.timeout.connect(_recheck)
    timer.start()
    return timer


def main() -> int:
    """Điểm khởi động ứng dụng."""
    # Windows nhóm cửa sổ trên taskbar theo AppUserModelID — không đặt thì
    # app bị nhận là "python.exe"/host chung và taskbar hiện sai logo.
    # Phải gọi TRƯỚC khi tạo QApplication (trước khi có cửa sổ đầu tiên).
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                "VoxDub.Studio")
        except (AttributeError, OSError):
            pass  # Windows quá cũ — taskbar dùng icon mặc định, không sao
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    _smoke_stage("qapplication")
    app = QApplication(sys.argv)
    if os.environ.get("AUTODUB_SMOKE") == "1":
        # Connect before page handlers, so a blocked handler is distinguishable
        # from an ignored Qt Quit event in a windowed frozen build.
        app.aboutToQuit.connect(lambda: _smoke_stage("shutdown-aboutToQuit"))
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLESHEET)
    nav_filter = _NavKeyFilter()
    app.installEventFilter(nav_filter)

    from autodub.utils import bundled_file
    icon_path = bundled_file("logo.ico")
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    else:
        app.setWindowIcon(QIcon(icons.brand_logo(64)))

    from autodub_gui.fonts import load_app_fonts
    load_app_fonts()

    # Ghi log ra tệp + lưới an toàn crash — trước khi dựng cửa sổ để lỗi
    # sớm nhất cũng được ghi lại.
    from autodub.utils import init_file_logging
    init_file_logging()
    from autodub_gui.crash import install_crash_handler
    install_crash_handler()

    # Tạo .env từ .env.example nếu chưa có — tránh Settings.load() dùng toàn
    # giá trị mặc định mà không ghi lại được gì cho lần sau.
    from autodub.utils import app_root as _app_root
    _env_path = os.path.join(_app_root(), ".env")
    _env_example = os.path.join(_app_root(), ".env.example")
    if not os.path.isfile(_env_path):
        # Ưu tiên cài đặt của bản cũ giải nén cạnh bên hơn là bản mẫu trống:
        # nâng cấp mà mất khoá API với token đăng nhập thì coi như cài lại từ
        # đầu (V96). Chép hẳn sang chứ không đọc nhờ — màn hình Cài đặt và
        # env_store đều ghi vào _env_path, đọc nhờ sẽ khiến lần Lưu đầu tiên
        # xoá trắng những khoá không hiện trên màn hình.
        import shutil as _shutil
        from autodub.venv_discovery import tim_env_cu
        _nguon = tim_env_cu() or (_env_example if os.path.isfile(_env_example) else "")
        if _nguon:
            try:
                _shutil.copy(_nguon, _env_path)
            except OSError:
                pass

    # Nếu người dùng (hoặc wizard) đã tải FFmpeg về bin/ thì thêm ngay vào PATH
    # để shutil.which("ffmpeg") và preflight tìm thấy ngay trong cùng phiên.
    # Dùng chung hàm với CLI (B7): hai bản sao của cùng một phép vá thì chỉ
    # cần sửa một bên là hai đường đi lệch nhau mà không ai thấy.
    from autodub.ffmpeg_deps import vao_duong_ffmpeg
    vao_duong_ffmpeg()

    _smoke_stage("settings-load")
    settings = Settings.load()
    _smoke_stage("main-window; smoke=" + repr(os.environ.get("AUTODUB_SMOKE")))
    window = MainWindow()      # phím tắt được cửa sổ tự đăng ký khi dựng
    window.show()

    # Tải + enroll voice library nếu chưa có (chỉ khi VieNeu đã cài).
    # Chạy SAU window.show() để app loop đã khởi động, dialog mới hiển thị đúng.
    if os.environ.get("AUTODUB_SMOKE") != "1":
        from autodub_gui.voice_setup_dialog import VoiceSetupDialog
        VoiceSetupDialog.ensure_voices(settings, window)

    _smoke_stage("startup-watch")
    startup_timer = _install_startup_watch(window)

    if os.environ.get("AUTODUB_SMOKE") == "1":
        result = {"code": 1}

        def _run_smoke() -> None:
            try:
                result["code"] = _smoke_report(window)
                # The JSON receipt covers probes only; the runner also requires
                # process exit zero. Teardown may still change this exit code.
                _smoke_stage(f"smoke-report-complete:{result['code']}; shutdown-pending")
            finally:
                _schedule_smoke_shutdown(app, window, startup_timer, result)

        QTimer.singleShot(_SMOKE_DELAY_MS, _run_smoke)
        _smoke_stage("smoke-event-loop")
        app.exec()
        _smoke_stage(f"smoke-exit:{result['code']}")
        return result["code"]

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
