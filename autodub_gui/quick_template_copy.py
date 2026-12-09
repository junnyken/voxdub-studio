"""Vietnamese QT3 wording proposals; human/business acceptance pending."""
STATUS = '[ĐỀ XUẤT — chờ duyệt]'
TITLE = 'Tạo video nhanh'
STEPS = ('1 · Chọn mẫu', '2 · Thêm ảnh / video', '3 · Xem và xuất')
PENDING = 'Bản mẫu đang chờ người duyệt · pending-human-review'
EMPTY = 'Chọn hoặc kéo thả 1–8 ảnh PNG/JPEG, video MP4. Âm thanh gốc được tắt.'
COPY = 'Cho phép tạo bản sao riêng trên máy để dựng video. Tệp gốc được giữ nguyên.'
RIGHTS = 'Tôi cho phép sử dụng các tệp đã chọn theo khai báo này'
AI = 'AI chưa khả dụng: chưa cấu hình nhà cung cấp và chưa có báo giá; chi phí chưa xác định. Không có lệnh gọi AI.'
STALE = 'Nội dung đã thay đổi. Dựng lại và xem hết video trước khi duyệt.'
BUSY = 'Đang xử lý trên máy… Vui lòng chờ trước khi đóng.'
READY = 'Video đã dựng. Bấm Phát và xem hết trước khi xác nhận duyệt.'
PLAYER = 'Không phát được video. Kiểm tra QtMultimedia / thiết bị phát rồi dựng lại; chưa thể duyệt.'
DECLARATION = 'Nhập nguồn, chủ sở hữu, quyền sử dụng và xác nhận cho từng tệp; AI-origin hiện chưa được hỗ trợ.'
LIMIT = 'Chọn 1–8 tệp PNG/JPEG/MP4. Xóa bớt hoặc chọn đúng định dạng rồi thử lại.'

def error(exc):
    return f'Chưa hoàn tất. Kiểm tra tệp, quyền sử dụng, dung lượng trống và FFmpeg rồi thử lại. Chi tiết: {exc}'

PROFILES = {
    'product-clean': ('Sản phẩm gọn gàng', 'Chuyển động ảnh nhẹ, hòa cảnh mềm.'),
    'service-rhythm': ('Nhịp dịch vụ', 'Chuyển cảnh trượt, nhịp nội dung rõ ràng.'),
    'announcement-story': ('Câu chuyện thông báo', 'Mở và kết mờ dần, nối cảnh nhẹ.'),
}
DEMO_AUDIO = 'Demo có WAV · video nguồn tắt tiếng'

# Editing proposals; human acceptance remains pending.
ACTIONS = {
    'add': 'Thêm ảnh / video…', 'up': 'Lên · Alt+Up', 'down': 'Xuống · Alt+Down',
    'remove': 'Xóa · Delete', 'replace': 'Thay tệp…', 'demo': 'Phát demo',
    'use': 'Dùng mẫu này', 'render': 'Dựng video xem trước',
    'play': 'Phát / xem lại từ đầu', 'review': 'Tôi đã xem và đồng ý với video này',
    'export': 'Xuất MP4…', 'edit': 'Sửa nội dung', 'save': 'Lưu thành dự án…',
    'load': 'Mở dự án…', 'wav': 'Thêm / thay WAV theo khai báo đang nhập…',
    'clear_wav': 'Bỏ WAV', 'ai': 'AI chưa khả dụng',
}
DURATION = 'Thời lượng cảnh (giây · 0 = tự động)'
TRIM = 'Bắt đầu lấy video từ (giây)'
TIMING = 'Mỗi nấc = 1/30 giây. Số nhập được làm tròn đến khung gần nhất.'
SOURCE_PREVIEW = 'Ảnh nguồn · viền vàng là vùng giữ lại ở khung tĩnh 9:16; chuyển động xem ở video đã dựng.'
IMAGE_LOADING = 'Đang đọc ảnh trên máy…'
IMAGE_EMPTY = 'Chọn một cảnh để xem ảnh nguồn.'
VIDEO_PREVIEW = 'Đây là video. Dựng và phát video xem trước để xem hình thật; không dùng ảnh minh họa thay khung video.'
IMAGE_ERROR = 'Chưa xem được ảnh nguồn: {reason}. Kiểm tra tệp rồi chọn lại. Bản dựng vẫn kiểm tra tệp riêng.'
EMBEDDED_TEXT = 'Chữ có sẵn trong ảnh / video sẽ di chuyển và bị cắt cùng hình; sửa tiêu đề không xóa được chữ đó.'
FIT_CONTAIN = 'Giữ toàn bộ hình'
FIT_COVER = 'Lấp đầy khung, cắt phần thừa'
SCENE = 'Đang chỉnh cảnh {number}/{count} · {name}'
SCENE_ITEM = '{number}. {kind} · {name}'
IMAGE_KIND = 'Ảnh'
VIDEO_KIND = 'Video'
