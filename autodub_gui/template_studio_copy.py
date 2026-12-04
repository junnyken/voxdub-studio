"""Vietnamese copy for native Template Studio.

T0 baseline labels retained. New native/file/lifecycle messages below are
[ĐỀ XUẤT — chờ duyệt]; this comment is editorial, not a product status claim.
"""
TITLE = 'Template Studio'
STEPS = ('Chọn mẫu', 'Thay nội dung', 'Nhận diện / giọng', 'Xem trước / xuất')
TEMPLATES = {'product-focus': 'Giới thiệu sản phẩm', 'service-steps': 'Giải thích dịch vụ', 'announcement': 'Thông báo'}
SLOTS = {'title': 'Tiêu đề', 'cta': 'Lời kêu gọi', 'step1': 'Bước 1', 'step2': 'Bước 2', 'step3': 'Bước 3', 'media1': 'Media 1', 'media2': 'Media 2', 'media3': 'Media 3', 'logo': 'Logo PNG có độ trong suốt (tùy chọn)', 'voice': 'Giọng WAV/PCM local (tùy chọn)'}
NEW = 'Chọn thư mục lưu dự án mới'
OPEN = 'Mở dự án'
SAVE = 'Lưu dự án'
SCRIPT_REVIEW = 'Review nguồn và kịch bản'
GUIDED_SCRIPT = 'Hướng dẫn từ video đến kịch bản'
SCRIPT_APPLIED = 'Đã nhận kịch bản qua review/mapping; cần render và duyệt preview mới.'
SCRIPT_BASE_CHANGED = 'Dự án đã đổi trong lúc mapping; kiểm tra và thực hiện lại.'
PICK = 'Chọn file'
REMOVE = 'Bỏ file'
BACK = 'Quay lại'
NEXT = 'Tiếp tục'
DURATION = 'Tổng thời lượng (giây, 1–60)'
COLOR = 'Màu nhấn'
COLORS = ('Chàm', 'Tím')
FONT = 'Font đóng: system-segoe-ui-v1; font thực tế được ghi sau preflight.'
LIMITS = '9:16 · 1080×1920 · 30 fps · contain · cắt thẳng. Tối đa 256 MiB/file; ảnh 24 MP; video tối đa 4096 px / 120 fps. Codec, alpha, chữ và thời lượng chỉ xác nhận sau preflight. Không tự TTS.'
SOURCE = 'Nguồn tài sản (do bạn khai)'
OWNER = 'Chủ sở hữu (do bạn khai)'
LICENSE = 'Giấy phép / cơ sở quyền sử dụng (do bạn khai)'
RIGHTS = 'Tôi khai có quyền dùng tài sản này'
DECLARATION = 'Khai báo không thay thế xác minh quyền sử dụng. Chỉ nhập tài sản không có nguồn gốc AI; nguồn AI chưa được T2 hỗ trợ.'
EMPTY = 'Chưa chọn file'
READY = 'Đã nhập bản sao riêng; nội dung media chưa được preflight.'
MISSING = 'Điền đủ slot, nguồn, chủ sở hữu, giấy phép; khai quyền sử dụng và nguồn không AI trước khi tiếp tục.'
TEXT_LIMIT = '{label} * · {count}/{maximum} ký tự · tối đa {lines} dòng; không tự cắt chữ.'
BUSY = 'Đang xử lý local… Vui lòng chờ; không đóng ứng dụng.'
WAITING = 'Đang xử lý; chờ hoàn tất trước khi đóng.'
STALE = 'Nội dung đã đổi. Cần tạo và xem lại bản preview mới trước khi xuất.'
RENDER = 'Tạo bản xem trước'
REVIEW = 'Tôi đã xem bản preview này và quyết định sử dụng'
EXPORT = 'Xuất MP4 local'
PLAY = 'Phát / tạm dừng'
PREVIEW_READY = 'Preview đã qua preflight/render. Hãy xem toàn bộ video trước khi đánh dấu duyệt.'
SAVED = 'Đã lưu snapshot compile; mở lại cần render và xem duyệt lại.'
EXPORTED = 'Đã xuất bản sao của preview đã xem duyệt: {path}'
ERROR = 'Không thực hiện được'
UNSAVED = 'Draft chưa lưu. Tiếp tục sẽ giữ draft trong phiên khi đổi mẫu; mở dự án khác sẽ thay phiên hiện tại. Tiếp tục?'
NO_PROJECT = 'Chọn thư mục dự án mới hoặc mở snapshot trước.'
UNSUPPORTED = 'Loại file không hỗ trợ cho slot này.'
RESOURCE = 'File rỗng hoặc vượt giới hạn 256 MiB.'
PRIVATE = 'Đích phải là file mới chưa tồn tại, bên ngoài thư mục dự án và khác mọi file nguồn đã chọn.'
REVIEW_REQUIRED = 'Cần preview thành công và xem duyệt đúng nội dung hiện tại.'
PLAYER_ERROR = 'Không phát được preview: {error}. Chưa thể xác nhận đã xem; thử lại hoặc kiểm tra bộ giải mã local.'

# [ĐỀ XUẤT — chờ duyệt] Native gallery descriptions/schematic caption.
SCHEMATIC = 'Minh họa bố cục · không phải preview'
SUMMARIES = {'product-focus': '3 ảnh · tiêu đề + lời kêu gọi · 3 cảnh cố định', 'service-steps': '3 ảnh/video · 3 mô tả · 3 cảnh cố định', 'announcement': '1 ảnh/video · tiêu đề + lời kêu gọi · 1 cảnh cố định'}

NON_AI = 'Tôi khai tài sản không có nguồn gốc AI (T2 chưa hỗ trợ nguồn AI)'
