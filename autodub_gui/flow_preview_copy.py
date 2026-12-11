"""Approved VG7 read-only preview wording, kept separate from generator copy."""
ENTRY = 'Nhập preview flow'
TITLE = 'VG7 · Xem cấu trúc từ flow'
LIMITS = ('Preview deterministic · chỉ đọc. Proof do người dùng khai, chưa xác minh. '
          'Ngân sách là thời gian beat, không phải ước lượng TTS fit. '
          'Không xác nhận bằng chứng, phê duyệt hoặc xuất kịch bản.')
LOAD = 'Nhập preview JSON'
CHECK = 'Kiểm tra với phiên hiện tại'
EMPTY = 'Chưa có dữ liệu. Chọn preview CLI để kiểm tra.'
ERROR = 'Không đọc được preview JSON hợp lệ (tối đa 5 MiB). Kiểm tra tệp và quyền đọc.'
READY = 'Cần rà lại · proof chưa xác minh'
MODES = ['Chỉ xem cấu trúc', 'Điền từ brief · deterministic']
HEADERS = ['Ô', 'Vai trò / generator', 'Bằng chứng', 'Ngân sách (giây)', 'Nội dung', 'Còn thiếu / lý do', 'Trường brief']
REASONS = {
    'attachment_missing': 'Phiên chưa có flow được gắn. Quay lại bước nhập.',
    'stale_evidence_revision': 'Xác nhận hoặc bằng chứng hiện tại khác phiên CLI. Tạo preview cho đúng trạng thái; không tự gắn lại.',
    'current_session_mismatch': 'Phiên hiện tại khác phiên tạo preview. Tạo lại preview.',
    'current_brief_mismatch': 'Brief đã đổi. Tạo preview theo brief hiện tại.',
    'stale_or_invalid_flow_preview': 'Nội dung hoặc chế độ không khớp. Kiểm tra đầu vào và lựa chọn chế độ.',
    'untrusted_approval_flags': 'Có cờ phê duyệt không hợp lệ. Không dùng nội dung này.',
}

CONTENT_REQUIRED = 'Rỗng · cần nội dung'
