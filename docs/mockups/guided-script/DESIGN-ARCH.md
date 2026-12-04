# VG7.0 · Kiến trúc mockup

**PENDING BA / NOT APPROVED.** Tool nội bộ cho người làm nội dung ít kỹ thuật:
chọn nguồn, đối chiếu từng đoạn, rà kịch bản và đưa đủ dòng vào bố cục.
Tiếng Việt, dark desktop, mật độ cân bằng; cửa sổ hẹp xếp khối dọc để hỗ trợ xem.

Tham chiếu: tokens/layout nội bộ `../template-studio/design-system.css`, kiến trúc
Studio và luồng sáu bước Scope D của kế hoạch VG7. Áp navigator UI/UX (trạng thái,
trung thực dữ liệu, nhãn/focus) và nguyên tắc accessibility của ui-ux-pro-max.
Không sao chép editor bên ngoài; không external asset/font/icon/library.

Token Studio: nền #0e0e14, sidebar #16161e, panel #1a1a24, input #1e1e2a,
indigo #6366f1, chữ #e8e8f0, warning #f59e0b. Supporting text nâng lên #b0b0c4
để dễ đọc. Segoe UI hệ thống, 14px/1.6, spacing bội 4, radius 6/9/12.
Không thêm library. HTML chỉ diễn giải đề xuất native Qt, không chọn web runtime.

- `index.html`: shell nhỏ, sidebar sáu bước, scenario selector và iframe local.
- `screens/{source,extraction,correction,brief,script,template}.html`: mỗi file một màn.
- `app.js`: một state owner tại shell; mỗi màn dùng renderer chung, gửi action qua
  postMessage; shell chỉ nhận từ iframe hiện hành, child chỉ nhận từ parent.
  `*` dùng cho opaque file origins, không phải sandbox cho embed không tin cậy.
- `design-system.css`: snapshot token Studio và phần bổ sung layout/trợ năng.
- `mockup.json`: manifest local, primary flow và giới hạn mockup.

Không fetch nên hoạt động theo thiết kế trên file://. Sau khai quyền mới FileReader
đọc MP4 thành data URL trong RAM (giới hạn nguồn 25 MiB; base64 lớn hơn bytes nguồn).
Generation guard loại callback đọc cũ sau đổi nguồn/quyền/reset. Tệp căn cứ chỉ metadata.
Input động dùng escape/textContent; không eval, import, tự mở URL hay chạy tệp.

Revision tăng khi đổi nguồn/evidence/brief/proof/script; approval và sơ đồ bị hủy.
Sửa từng record tăng revision riêng và mất review record đó; nguồn/quyền đổi hủy
các xác nhận bằng chứng. Mapping/template chỉ hủy sơ đồ phụ thuộc, template cũng
hủy approval bảo thủ. History ghi người/note/time/ID/revision trong RAM, không hash thật.
Từng nút xác nhận ghi phạm vi một record, không batch blanket hay trạng thái prechecked.

Lexical, factual và rights được hiển thị độc lập. Partial không giả complete; toàn bộ
text hiện có được đưa vào so chữ dù chưa rà. Mọi lỗi giữ back/retry/recovery, không route ẩn.
Loading không engine thật, kết thúc/hủy do người dùng. Form sửa theo change (blur/Enter),
DOM refresh phục hồi focus field; thông báo hành động chuyển focus tới status.
Nút native, label, heading, focus-visible, aria-current/pressed, live status, reduced motion.
Cần main kiểm tương tác browser, BA duyệt copy/policy, native Windows/DPI kiểm ở giai đoạn sau.
