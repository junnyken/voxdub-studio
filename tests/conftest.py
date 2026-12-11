"""Rào an toàn cho toàn bộ test suite.

**Bug thật, tìm ra 2026-08-17 khi cài đủ dependency để chạy suite tại chỗ.**

`.env` của người phát triển (chính README hướng dẫn tạo) chứa
``VOXDUB_API_URL`` trỏ về máy chủ THẬT. `Settings.load()` gọi `load_dotenv()`,
mà `load_dotenv` bơm thẳng vào ``os.environ`` của cả tiến trình. Nên chỉ cần
MỘT test bất kỳ gọi `Settings.load()` là từ đó trở đi mọi test khác đều thấy
biến môi trường đó — kể cả những test cố tình dựng `SaasClient(base_url="")`
để kiểm nhánh offline: chúng rơi về `resolve_api_url()` và **gọi mạng thật**.

Bằng chứng nó đã xảy ra thật chứ không phải lo xa: test
`test_generate_music_offline_raises_when_no_base_url` fail với
``resp = <Response [402]>`` — tức suite đã đăng ký một thiết bị trên máy chủ
production và thử một thao tác TÍNH PHÍ. CI không bao giờ lộ ra vì CI không
có `.env`.

Vì vậy: xoá sạch mọi biến trỏ ra mạng TRƯỚC mỗi test. Test nào cần địa chỉ
máy chủ thì tự đặt bằng `monkeypatch.setenv` — tường minh, và tự dọn sau khi
xong.
"""
import os

import pytest

# ---------------------------------------------------------------------------
# Qt phải chạy không màn hình khi máy KHÔNG có màn hình (21-08).
#
# Bug thật: gõ `pytest` trong workspace là tiến trình **đổ core dump** — Qt
# không nạp nổi plugin `xcb` vì không có `DISPLAY`. Người gõ đọc thành "bộ
# test vỡ rồi", trong khi mã hoàn toàn lành: CI xanh vì workflow tự đặt
# ``QT_QPA_PLATFORM=offscreen`` (.github/workflows/test.yml). Biến đó chỉ nằm
# ở CI nên máy nào chạy tay cũng dính, và không có gì nói cho họ biết vì sao.
#
# Đặt ở tầng module chứ không trong `pytest_configure`: conftest được import
# trước mọi test module, nên chốt sớm nhất có thể.
#
# Có `DISPLAY` (máy để bàn thật) thì KHÔNG đụng vào — ở đó test dựng cửa sổ
# thật là đúng, và người dùng vẫn ghi đè được bằng chính biến này.
if not os.environ.get("QT_QPA_PLATFORM") and not (
    os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

# Biến khiến mã nguồn tự tìm đường ra một máy chủ thật.
NETWORK_ENV_VARS = ("VOXDUB_API_URL", "VOXDUB_API_KEY")


@pytest.fixture(scope="session")
def qapp():
    """Keep one QApplication alive until all Qt fixtures have been torn down."""
    import gc

    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication
    from shiboken6 import isValid

    app = QApplication.instance() or QApplication([])
    yield app
    # Owners must stop/join workers and release media in their fixture teardown.
    # Deliver their pending deletions before taking a snapshot of survivors.
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    # Signal callbacks can retain pages/host doubles in Python cycles. Destroy
    # the C++ widgets deterministically before Python collects those cycles.
    # Never close arbitrary widgets here: closeEvent is a user workflow (dirty
    # pages can open modal confirmations after their test patches are gone).
    for widget in app.topLevelWidgets():
        if isValid(widget):
            widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    gc.collect()


@pytest.fixture(autouse=True)
def _no_accidental_network(monkeypatch):
    for name in NETWORK_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    yield


def pytest_configure(config):
    """Dọn ngay lúc khởi động, trước cả khi import test module.

    Fixture ở trên chỉ chạy quanh từng test; nhưng có module đọc biến môi
    trường ngay lúc import (hằng số ở tầng module). Xoá sớm là chặn được cả
    đường đó.
    """
    for name in NETWORK_ENV_VARS:
        os.environ.pop(name, None)

    # Thiếu thư viện hệ thống thì DỪNG NGAY với một câu đọc được, thay vì để
    # pytest nôn ra 24 lỗi import rời rạc rồi người đọc đi tìm lỗi trong mã.
    # Chốt này đặt SAU chốt Qt ở đầu tệp: phải đặt QT_QPA_PLATFORM xong mới
    # thử nạp Qt được.
    from tests.kiem_moi_truong import kiem_hoac_dung

    loi = kiem_hoac_dung()
    if loi:
        raise pytest.UsageError(loi)
