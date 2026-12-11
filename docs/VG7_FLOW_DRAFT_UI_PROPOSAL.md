# VG7 — Đề xuất UI bản nháp từ flow (chờ duyệt)

Phạm vi được làm hiện tại: boundary Python thuần, test và mockup cục bộ. UI preview ứng dụng vẫn chỉ đọc. Quyền sửa bố cục/copy và tích hợp lưu tệp chưa được duyệt. Không có approve/export/confirmed proof hoặc tự sinh lại.

## Brief và nguồn thiết kế

Desktop VoxDub, người dùng biên tập tiếng Việt; ba việc: tạo bản nháp từ preview hiện tại, chọn stable line ID để sửa chữ, lưu thành tệp mới sau kiểm tra lại. Dữ liệu bảng/form, giao diện tối, mật độ cân bằng. Mockup HTML là tài liệu đề xuất cho Qt, không phải frontend mới.

Áp dụng `ui-ux-resource-navigator`: tham chiếu nội bộ `autodub_gui/flow_preview_panel.py` (bảng chỉ đọc), `docs/mockups/vg7-flow-preview/index.html` (nhập và cảnh báo), `autodub_gui/tokens.py` (hệ thống thiết kế). Không dùng nguồn mạng, thư viện, icon, ảnh hay font ngoài; không có vấn đề giấy phép tài nguyên mới.

Token snapshot từ `tokens.py`: BG_APP/PANEL/INPUT, BORDER_DEFAULT, TEXT_PRIMARY/SECONDARY, WARNING/DANGER, PRIMARY_HOVER, BG_SELECTED; chữ Segoe UI/Arial, 13/17/25px; khoảng cách 4/8/12/16/24px; bo 6/9px. Thành phần dự kiến tái dùng: QTableWidget, QPushButton, QLabel; QTextEdit và QFileDialog chỉ được thêm sau duyệt. Không thêm hiệu ứng hay dependency.

## Luồng và copy đề xuất

Mở [mockup](mockups/vg7-flow-draft/index.html) bằng file local. Tất cả dữ liệu và tương tác đều tổng hợp, không nối adapter/validator thật, không ghi tệp hay download.

1. Preview cha chỉ đọc, ghi rõ thiếu nội dung, ngân sách thời lượng chưa đo và proof chưa xác minh. “Tạo bản nháp làm việc” là thao tác rõ ràng.
2. Chọn `line-0000` hoặc `line-0001`, sửa chữ, xem trước/sau rồi “Áp dụng vào bản nháp”. ID, role, duration và trace giữ nguyên. Không coi chữ mới là evidence.
3. “Lưu thành tệp mới” kiểm tra lại current parents + draft, không ghi đè nguồn. Mockup chỉ mô phỏng thông báo; persistence chưa được tích hợp hoặc cấp quyền riêng.
4. Hủy chữ chưa áp dụng có lựa chọn bỏ chữ/tiếp tục sửa. Bản nháp đã áp dụng và audit được giữ. Không âm thầm chuyển dòng khi dirty.

Tình huống chọn được: structural thiếu chữ, filled từ brief, stale session/brief/attachment, tamper, lỗi/không có quyền và rỗng. Đổi đầu vào sau tạo sẽ khóa bản nháp, không rebind hoặc regenerate. Không có tác vụ bất đồng bộ trong bước thuần local nên không giả loading; khi tích hợp IO thực tế cần trạng thái đang đọc/đang lưu, khóa double-click và báo lỗi để retry cùng bản nháp.

## Phần dùng được hiện tại

`autodub_gui/flow_draft_adapter.py` bổ sung boundary không Qt/IO: tạo từ envelope đã được xác thực với current parents, edit text theo ID chính xác và expected draft hash, presentation/save payload phải revalidate. Tái dùng create/edit/validate hiện có; không schema, generator hoặc backend mới. Mỗi hàm nhận current session/attachment/brief và mode độc lập; không lấy attachment từ envelope để tự cấp binding.

Kết quả presentation giữ nguyên audit/provenance, missing content, claim validation errors và các cờ false. Lỗi ném ValueError; caller tương lai phải xóa presentation cũ, không dùng snapshot cũ khi parent đổi. `prepare_working_draft_save` chỉ trả payload detached, không lưu. Caller tương lai phải lấy dependencies tại thời điểm lưu và bảo vệ đường dẫn parent/no-overwrite; chưa có save dialog hoặc file writer được nối.

## Kiểm tra và giới hạn

Test tập trung dùng structural/filled preview thật được build bởi helper hiện có: tạo/sửa/save payload, parents không đổi, ID sai, optimistic hash cũ, stale session/brief/attachment/mode, tamper, legacy thiếu attachment, audit/missing/claim flags và projection chỉ đọc giữ nguyên. Kết quả chạy được báo trong bàn giao; không suy từ kế hoạch.

Mockup được kiểm nguồn tĩnh: label gắn form, focus rõ, table caption, live status, DOM textContent, responsive table scroll, không tài nguyên ngoài. Chưa kiểm bằng browser, bàn phím thực tế, screen reader, tương phản đo bằng công cụ, kích thước 375/768/1280 hay native Windows. Không chụp hoặc review screenshot. Fixture cần giữ nhãn tổng hợp trong tài liệu; không đưa vào ứng dụng.

## Phạm vi main cần xin duyệt tiếp

Duyệt riêng bố cục editor dưới bảng, thao tác chọn dòng/sửa chữ/dirty cancel, toàn bộ wording đề xuất và luồng lưu thành tệp mới. Sau duyệt mới nối adapter vào panel và bổ sung persistence có no-overwrite, kiểm tra lại trước lưu, đọc lại kết quả và lỗi IO. Mockup không phải bằng chứng đã duyệt UI hay kiểm chứng chất lượng nội dung.

Prompt triển khai sau duyệt: “Giữ preview cha chỉ đọc và token Qt hiện có. Thêm đúng editor/copy đã duyệt; nối stable ID và expected hash qua flow_draft_adapter; lấy current parents cho mỗi thao tác, clear/disable khi stale, giữ audit/missing/claim flags, lưu tệp mới có no-overwrite và kiểm đọc lại. Không approve/export/rebind/regenerate.”
