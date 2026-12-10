# QT0 — kiến trúc giao diện đề xuất

[ĐỀ XUẤT — chờ duyệt]. Không có BA approval hoặc UAT được suy diễn.

## Brief và nguồn

Desktop Windows PySide6 cho người làm marketing mới dùng: chọn mẫu, thêm media,
xem lại/xuất. QT0 là HTML local để duyệt luồng, không phải sản phẩm mobile.
Tiếng Việt, dark, mật độ cân bằng. Không external dependency/network/asset/provider.

Đã đọc UI Resource Navigator (`~/.claude/skills/ui-ux-resource-navigator/SKILL.md`),
skill mockup, `docs/PLAN_QUICK_TEMPLATE_STUDIO.md` (UI/rights/lifecycle/AI) và
`autodub_gui/tokens.py`. Main đã tham vấn ui-ux-pro-max: progressive disclosure
3 bước, native controls, contrast và keyboard alternatives. Theo user, bỏ publish,
server/route/always-on của mockup skill; không gọi agy/agent hoặc lấy nguồn ngoài.

Ba nguồn nội bộ theo brief: gallery Template Studio cho điều hướng; guided-script
diff cho review có chọn lọc; native Qt player cho playback thật. QT0 không sao chép
asset bên ngoài, không có giấy phép tài nguyên ngoài cần giả định.

## Hệ thống

Nền BG_APP/BG_PANEL/BG_INPUT, viền BORDER_DEFAULT, chữ TEXT_PRIMARY/SECONDARY,
accent PRIMARY; dùng PRIMARY_DARK cho nền nút chính với TEXT_ON_ACCENT để đạt
4.5:1. Hover dùng BG_SELECTED; không dùng chữ nhỏ TEXT_MUTED/TEXT_DISABLED vì
contrast thấp. Mọi hex nằm trong CSS token. Hệ font hệ thống Segoe/Arial, tiêu đề
25px, mục 17px, body 14px (nhỉnh hơn body desktop 13px để dễ đọc bản web), badge
12px. Khoảng cách 4–32px, radius 6/9/12px. Không icon/emoji hoặc typography quảng cáo.

Native button/select/input/fieldset, link điều hướng, list file. Không component
library, font tải ngoài, ảnh, canvas hoặc animation runtime. Không chuyển động UI;
reduced-motion rule phòng khi mở rộng. Một vùng cuộn tài liệu, không panel cuộn lồng.

## Màn và luồng

`gallery → media → preview`; `media ↔ advanced`, `preview → advanced/media/gallery`.
Preview luôn truy cập được để review thiết kế rỗng, không đồng nghĩa render.
Advanced được đánh dấu cùng bước nội dung. Hash không hợp lệ trả về gallery.
Skip link/main focus, aria-current, labels, aria-describedby và aria-live cho phản hồi.
Tên tệp/text người dùng đi qua textContent/value; innerHTML chỉ nhận bundle trusted.

Router dùng bundle literal chính xác từ bốn file screen để chạy file:// mà không
fetch. Đây là bản phân phối offline, không thêm nguồn màn thứ năm. Khi sửa screen
phải đồng bộ bundle theo README; manifest/link/bundle được kiểm tĩnh.

## Trạng thái và quyền

Gallery có ba card pending thực. Media có rỗng, tên tệp, trần 8, từ chối đuôi tên
không hỗ trợ, quyền chưa xác nhận. Preview thiếu MP4 và luôn unreviewed. Advanced
rỗng thì scene controls disabled; không có renderer kiểm tra focal/timing/WAV.
File/WAV change đặt lại rights; sửa chữ/mẫu/crop/timing tăng revision, không có
simulated render/review/export. AI origin vẫn unsupported; rights không chứng minh
legal SAFE. Trình chọn state là ví dụ độc lập có nhãn trên mọi màn: empty/loading/
error/partial/no-permission/stale; không tự bịa kết quả hay tiến trình tác vụ.

Không có save/open, dữ liệu bền vững hoặc read bytes/hash. Việc copy local/thư mục tạm,
lifecycle QThread và snapshot theo plan thuộc app thật; QT0 không giả đã thực hiện.

AI không gửi dữ liệu. Cảnh báo đề xuất nêu chữ/metadata, consent thumbnail riêng,
giá Vox/cap chưa biết. Không có diff bịa: sau này phải có text/order/crop before/after,
chấp nhận từng mục, từ chối toàn bộ, ràng buộc revision và vô hiệu hóa kết quả cũ.
Quote/provider chưa có nên không có nút enabled, retry hoặc giá giả bằng 0.

## Tiêu chí kiểm và bàn giao

Syntax/static: Node + Python3 có sẵn; không pytest/install/server. Chromium headless file:// đã kiểm 4 route ở
375/768/1280 không tràn ngang, tương tác và keyboard/reduced-motion smoke; đã xem
ảnh Advanced 375px. Kiểm đầy đủ bàn phím, zoom 100–200%, dấu Việt, screen reader
và native Windows vẫn pending. Nhãn thiết kế responsive không phải hỗ trợ mobile của app desktop.
Mọi review BA về wording/crop/rights/AI phải ghi người/ngày thật trước QT3 UI.
Demo cần MP4/poster/source rights manifest và review thật trước khi bật playback.
