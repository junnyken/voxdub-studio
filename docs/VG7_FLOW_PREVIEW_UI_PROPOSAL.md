# VG7 flow-preview — đề xuất ranh giới GUI, chờ duyệt

Phạm vi được giao: chuẩn bị import/presentation chỉ đọc, chưa nối wizard production.
Approval Quality UI trước đây không bao gồm đề xuất này. Không sửa generator,
review/approval/export, PLAN, TEST_LOG hoặc release. Không coi VG7 đã hoàn thành.

## Brief và nguồn tham chiếu

Desktop Windows PySide6, người dựng kịch bản cần nhập preview CLI, biết vì sao
không dùng được với phiên hiện tại và xem thứ tự/vai trò/ngân sách/chữ còn thiếu.
Tiếng Việt, dark theme, mật độ cân bằng. Không asset ngoài, thư viện mới hoặc server.
Theo skill `~/.claude/skills/ui-ux-resource-navigator/SKILL.md`.

Ba tham chiếu nội bộ: `autodub_gui/tokens.py` (token),
`autodub_gui/guided_script_wizard.py` (load_evidence, invalidation, review),
`docs/mockups/guided-script/screens/script.html` (thứ bậc bảng/rà).
Dùng lại mô hình QLabel/QPushButton/QTableWidget read-only khi được duyệt;
mockup HTML độc lập chỉ minh họa. Segoe UI 14px, tiêu đề 25/17px,
khoảng cách 4/8/12/16/24px, radius 6/9px. CSS snapshot màu từ tokens.py;
không đổi token production. Không tải font/icon/ảnh ngoài; không phát sinh giấy phép ngoài.

## Contract đã chuẩn bị

`autodub.guided_script_flow_presentation.present_flow_import` thuần, không IO/Qt.
Caller phải cung cấp envelope đã parse, session và attachment hiện tại,
brief và intent hiện tại; chọn `fill_content` độc lập từ thao tác người dùng,
không suy từ mode trong tệp. Parser GUI tương lai phải giới hạn byte và từ chối
JSON key trùng/nonfinite như CLI; bước đọc tệp này chưa được nối.

Adapter tái dùng flow_readiness/validate_flow_preview để kiểm lại attachment,
dependency và toàn bộ slot/nội dung. Không có schema preview thứ hai.
Không sửa session hay khôi phục active confirmations; CLI load xóa xác nhận,
GUI đang có xác nhận có thể nhận `stale_evidence_revision`. Khác session snapshot,
brief, intent hoặc sidecar trả machine reason riêng; không gắn lại âm thầm.
Hash chứng minh tính nhất quán, không xác thực người tạo tệp hoặc proof.

Chỉ trả rows khi hợp lệ và `review_required`; lỗi trả rows rỗng. Giữ index int,
role/generator_role/evidence_status ID, text rỗng và content_required, content_reason,
brief_references, thời lượng hữu hạn được validator kiểm lại. Thiếu trường text bị
chặn, không biến thành chuỗi rỗng. Proof luôn `USER_DECLARED_NOT_VERIFIED`.
Cờ approval/export/verified/confirmed giả bị chặn, kể cả hash tính lại.
Không chuyển preview thành ScriptVariant hoặc đầu vào approval/export.
Caller tương lai phải kiểm lại mỗi khi session/brief/attachment/intent đổi và trước hiển thị;
không cache validity như một approval.

## Luồng đề xuất cần duyệt

Mở `mockups/vg7-flow-preview/index.html` trực tiếp, không server.
Chọn fixture tổng hợp → nhập mô phỏng → kiểm tra mô phỏng → bảng chỉ đọc và
flags → quay lại. Không đọc tệp thật và không giả thực thi validator Python.
Mọi wording trên mockup là **[ĐỀ XUẤT — chờ duyệt]**, tập trung trong file mới này;
production tương lai phải đưa copy đã duyệt vào module copy riêng.

Có mẫu structural, filled, partial, session stale, brief mismatch, tamper,
legacy thiếu attachment, empty và không đọc được tệp. Trạng thái chờ kiểm tra
hiển thị rõ và cần thao tác tiếp; không giả tiến trình/timer. Khi lỗi không có
bảng slot cũ. Không có nút phê duyệt, export, tự sửa hoặc gọi model.
Nguồn ngân sách là thời gian beat, không phải ước lượng TTS fit.

Cần BA duyệt đúng entry nhập preview, cách trình bày typed IDs/flags, các trạng thái
lỗi/partial, và câu chữ trước khi triển khai layout/control production. Việc rà
bằng chứng/kịch bản hiện có vẫn là luồng độc lập; không phê duyệt thay tại đây.

## Kiểm chứng và giới hạn

Core tests dùng fixture tổng hợp và envelope CLI thực, không provider/network.
Mockup: kiểm cú pháp JS và HTML tĩnh; chưa kiểm browser, bàn phím thực,
screen reader, contrast bằng công cụ, 375/768/1280px hoặc Windows DPI.
Thiết kế có focus, label, live status, bảng có caption và cuộn ngang riêng ở màn nhỏ;
chưa coi các thuộc tính đó là nghiệm thu trợ năng. Chỉ dark theo app hiện tại.
Không asset/motion nên không có tải mạng hoặc animation. Trước tích hợp phải
kiểm browser ở ba kích thước, contrast AA, điều hướng bàn phím và đọc trạng thái.

Prompt cho vòng UI sau duyệt: dùng token/component PySide6 hiện có, thêm import
read-only và reason mapping đã duyệt, gọi adapter với dependencies hiện hành;
giữ text trống khác missing, đơn vị giây, proof chưa xác minh, mọi mismatch chặn rows.
Không nối approval/export hay claim học AI từ nguồn.
