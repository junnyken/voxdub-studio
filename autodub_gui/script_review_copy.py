"""Vietnamese copy for the local VG review panel."""
TITLE = 'Duyệt kịch bản có căn cứ'
SNAPSHOT = 'Bản chụp dữ liệu đã nạp; file trên đĩa đổi sẽ không tự cập nhật. Nạp lại để dùng bản mới.'
LIMITS = ('Chỉ so trùng từ, không xác minh sự thật, ngữ nghĩa hay quyền sử dụng. '
          'Claim do người dùng khai; có thể bỏ sót. Chất lượng reviewed là khai báo nguồn, '
          'không phải phê duyệt kịch bản. Chưa kiểm media, thời lượng đọc hoặc render.')
FIELDS = {'script': 'Kịch bản variant JSON', 'brief': 'Brief JSON',
          'evidence': 'Bằng chứng JSON', 'grounding': 'Căn cứ và claim từng dòng JSON'}
GROUNDING = ('Schema chính xác: {"0":{"refs":["brief:field","evidence:record_id"],'
             '"claims":[{"text":"chuỗi nguyên văn trong dòng","brief_field":"field"}]}}. '
             'Chỉ số dòng từ 0; khai claims: [] nếu không khai claim. Không tự suy đoán.')
MAPPING = 'Ánh xạ JSON: {"text_slot_id":[0,1]}. Dùng mọi dòng đúng một lần; không tự cắt ý.'
REVIEWER = 'ID người duyệt (do caller/người dùng cung cấp)'
NOTE = 'Lý do phê duyệt (bắt buộc)'
LOAD = 'Nạp JSON local'
REVIEW = 'Kiểm tra bản hiện tại'
APPROVE = 'Phê duyệt bản đã kiểm tra'
HANDOFF = 'Ánh xạ và chuyển sang Studio'
EMPTY = 'Chưa có báo cáo. Nạp dữ liệu và khai căn cứ cho từng dòng.'
STALE = 'Dữ liệu đã đổi: báo cáo, phê duyệt và kết quả ánh xạ đã bị xóa. Kiểm tra lại.'
BUSY = 'Đang xử lý dữ liệu local…'
ERROR = 'Không thể tiếp tục: '
READY = 'Sẵn sàng để người dùng duyệt; chưa được phê duyệt.'
BLOCKED = 'Bị chặn: kiểm tra lỗi, nguồn thiếu/nhiễu, căn cứ và đoạn trùng bên dưới.'
APPROVED = 'Đã ghi phê duyệt bản hiện tại; cần ánh xạ và kiểm media tiếp.'
DONE = 'Đã chuyển project và manifest đã kiểm tra. Chưa render hoặc xác minh media.'
MISSING_BASE = 'Studio phải cung cấp project hiện tại và thư mục asset thật.'
NEED_REVIEW = 'Cần báo cáo mới, trạng thái ready_for_user_review.'
NEED_APPROVAL = 'Cần phê duyệt bản hiện tại trước khi ánh xạ.'
IDENTITY = 'Điền ID người duyệt và lý do trước khi kiểm tra/phê duyệt.'
TOO_LARGE = 'JSON tối đa 2 MiB.'
HEADERS = ['Dòng', 'Vai trò', 'Giây', 'Nội dung (sửa trực tiếp)']
EVIDENCE_HEADERS = ['Nguồn / record', 'Loại', 'Mốc giây', 'Chất lượng khai báo', 'Nội dung']

SCRIPT_CHANGED = 'Kịch bản JSON đã đổi. Bấm kiểm tra để cập nhật bảng trước khi sửa dòng.'
