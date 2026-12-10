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

AI_TITLE = 'AI tùy chọn · đề xuất metadata'
AI_SCOPE = ('Chỉ gửi tiêu đề, lời kêu gọi, thứ tự, mã và hash của tệp. Không gửi đường dẫn, '
            'ảnh, video hoặc khai báo quyền. AI không xem hình và không đề xuất cắt hình. '
            'Chữ chỉ có thể dùng lại nguyên trường hoặc xóa; không viết lại chữ. '
            'Mỗi ví có tối đa 128 lượt tiếp nhận và 128 đặt chỗ trong suốt vòng đời, kể cả lượt đã hoàn tất/giải phóng; '
            'lượt lỗi sau tiếp nhận vẫn có thể chiếm chỗ. Hạn mức ngày do máy chủ quyết định.')
AI_TEXT = 'Cho phép đề xuất dùng lại / xóa chữ'
AI_ORDER = 'Cho phép đề xuất thứ tự cảnh'
AI_QUOTE = 'Lấy báo giá (chưa gọi nhà cung cấp)'
AI_ACCEPT = 'Tôi đồng ý gửi metadata trên và trả đúng giá, tối đa bằng trần báo giá'
AI_SEND = 'Gửi yêu cầu AI một lần'
AI_LOOKUP = 'Chỉ kiểm tra trạng thái đã gửi'
AI_APPLY = 'Áp dụng các mục đã chọn'
AI_REJECT = 'Bỏ tất cả đề xuất'
AI_IDLE = 'Chưa lấy báo giá. Chỉnh tay luôn khả dụng.'
AI_UNAVAILABLE = 'AI chưa khả dụng. Chưa xác định chi phí; bản nháp được giữ nguyên.'
AI_BUSY = 'Đang xử lý AI… Bạn vẫn có thể chỉnh tay; thay đổi sẽ hủy quyền áp dụng đề xuất cũ.'
AI_STALE = 'Bản nháp đã đổi. Lấy báo giá mới trước khi đồng ý; đề xuất cũ không thể áp dụng.'
AI_PRICE = 'Giá {price} Vox · trần chính xác {cap} Vox · hết hạn {expiry} (Unix giây).'
AI_STATES = {
    'usage_unknown': 'Chưa xác định mức sử dụng / số Vox đã tính. Không tự gửi lại hoặc hoàn tiền; chỉ kiểm tra trạng thái.',
    'reserved': 'Đã giữ {price} Vox; chưa gửi nhà cung cấp. Không tự gửi lại.',
    'completed': 'Đã hoàn tất · tính {price} Vox. Chọn từng mục sau khi xem trước / sau; chỉ dựa trên metadata.',
    'released': 'Đã giải phóng đặt chỗ · tính 0 Vox.',
    'quota': 'Đã hết hạn mức tiếp nhận. Bản nháp được giữ nguyên.',
    'unavailable': AI_UNAVAILABLE,
}
AI_DIFF = '{kind} · {target}\nTrước: {before}\nSau: {after}\nLý do: đề xuất chỉ dựa trên metadata; cần người kiểm tra.'
AI_STORAGE = 'Không lưu được biên nhận riêng trên máy. Không gửi yêu cầu; kiểm tra quyền thư mục.'
AI_RECEIPT_STORAGE = 'Không lưu được biên nhận mới. Yêu cầu có thể đã được tính Vox; không gửi lại, chỉ kiểm tra trạng thái.'
AI_STATUS_ONLY = 'Biên nhận khôi phục chỉ dùng để kiểm tra trạng thái; không khôi phục quyền gửi hoặc áp dụng đề xuất.'
