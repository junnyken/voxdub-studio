"""Quality-only copy traced to QUALITY_REVIEW_UI_PROPOSAL.md / approved mockup.

Policy provenance is a factual qualification required by the implementation brief.
No translation or naturalness acceptance is inferred from a technical gate.
"""
COPY = {
    'title': 'Rà soát các mục cần kiểm tra',
    'scope': 'Chỉ kiểm tra các điều kiện kỹ thuật của cổng chất lượng',
    'naturalness': 'Độ tự nhiên: chưa đánh giá',
    'translation': 'Chất lượng bản dịch: chưa đánh giá',
    'empty': 'Không có ngoại lệ theo chính sách đã đánh giá',
    'missing': 'Chưa đánh giá: thiếu bằng chứng bắt buộc',
    'partial': 'Có dữ liệu một phần; chưa đánh giá đầy đủ',
    'denied': 'Không đọc được báo cáo. Kiểm tra quyền đọc tệp',
    'project': 'Ngoại lệ cấp dự án; không có đích câu',
    'open': 'Mở đúng câu trong trình chỉnh sửa',
    'replay': 'Nghe lại trong khoảng câu này',
    'stale': 'Báo cáo không còn khớp dự án. Đọc lại báo cáo trước khi mở câu',
    'target_missing': 'Không tìm được câu trong dự án này',
    'queue': 'Danh sách cần xem lại',
    'detail': 'Chi tiết ngoại lệ',
    'select': 'Chọn một ngoại lệ để xem nội dung.',
    'loading': 'Đang đọc',
    'invalid': 'Báo cáo không hợp lệ',
    'policy': 'Settings GUI hiện tại · require_measurement_evidence=True',
    'provenance': 'quality_report.json · chưa xác minh chính sách CLI khi tạo báo cáo; '
                  'chưa xác minh báo cáo còn khớp dữ liệu dự án.',
}
