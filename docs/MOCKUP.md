# Template Studio và Guided Script — mockups

## VG7 sáu bước — 04/12/2026

- [Mở guided-script/index.html](mockups/guided-script/index.html), local file only;
  không web service, không preview route/always-on stack.
- Sáu màn source/extraction/correction/brief/script/template, mỗi màn file riêng.
- Main browser Chromium kiểm: chọn video dự án, chặn đọc trước quyền, đọc local,
  mô phỏng extraction, sửa/xác nhận đúng record revision và hủy sau sửa,
  chuyển6màn; zero pageerrors. Screenshot `/tmp/voidmix-vg7-mockup.png`.
- ASR/OCR/draft/render/export trong mockup là mô phỏng ghi rõ; không tạo MP4,
  không gửi media/model/brief ra ngoài.25MiB chỉ mockupRAM limit.
- Chưa BA duyệt6màn, chưa accessibility/DPI/nativeUAT; không tuyên bố VG7UIproduction.

## Template Studio T0 (lịch sử, native đã triển khai riêng)

- Trạng thái: **đã dựng và kiểm một luồng browser; chờ BA duyệt**, không phải UI native đã hoàn tất.
- Mở [index.html](mockups/template-studio/index.html) bằng trình duyệt. Trong VS Code chọn Reveal/Open in Browser hoặc tải cả thư mục mockup rồi mở index; không mở riêng từng screen để đánh giá giữ draft.
- Nguồn: `docs/mockups/template-studio/`, mỗi màn file riêng trong `screens/`.
- Hợp đồng/điểm cần duyệt: [TEMPLATE_STUDIO_T0.md](TEMPLATE_STUDIO_T0.md).
- Không có live URL trong lượt này; không dựng beta, route hoặc dịch vụ always-on.
  Mockup local không phải bản deploy của app. Không có tiến trình preview để quên tắt.

## Luồng đã kiểm (03/12/2026)

Chromium headless trên file://: chọn announcement, chặn SVG, chọn PNG local,
điền title/CTA/quyền sử dụng, sang brand/preview, finish mô phỏng, review rồi
export mô phỏng; sửa title làm stale và chặn export. Các trạng thái minh họa
empty/missing/unsupported/error hiển thị; zero pageerrors.

Đã bắt/sửa lỗi blob URL giữa file-origin iframe; hiện dùng data URL chỉ trong RAM,
25 MB/file giới hạn riêng mockup. Không upload, không lưu media vào browser storage.

Render và export **chỉ mô phỏng**, không tạo MP4; chọn ready trong state selector
không thay việc điền đủ nội dung. Wording/layout/slot limits là đề xuất chờ BA.

## Chưa kiểm / bước tiếp theo

- Hai luồng mẫu còn lại cần BA click-through; video/voice/logo và file lỗi chưa phủ hết.
- Chưa đo tương phản, DPI Windows hoặc native Qt keyboard/accessibility.
- Chưa triển khai template compiler, snapshot/save/reopen hay renderer text/logo.
- Cần BA duyệt T0 trước UI production/handoff; không tự chuyển T0 thành approved.
