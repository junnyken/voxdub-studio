# QT0 — mockup cục bộ

[ĐỀ XUẤT — chờ duyệt]. Chưa BA review, chưa Windows/native UAT.

Mở `index.html` trực tiếp trong trình duyệt (`file://`). Không cần server, build,
provider, thư viện, font hoặc tài nguyên ngoài. Không publish/route. Script thường
và bundle màn hình trong `app.js` tránh `fetch` vốn bị chặn khi mở tệp cục bộ.
CSP chặn connect/media/object; không có lệnh gọi dịch vụ.

Luồng: chọn một trong ba mẫu → thêm nội dung → bố cục xem trước. Nâng cao là
nhánh phụ từ nội dung/xem trước. Chọn lại mẫu giữ tên tệp/chữ; các giá trị thời
lượng từng tệp đã nhập được giữ nguyên, chưa được compiler đánh giá.

Picker/drop chỉ lấy `File.name`, kiểm đuôi tên tệp rồi bỏ tham chiếu File; không
đọc bytes, upload, copy hoặc tạo URL nội dung. Nhóm thêm vượt trần 8 hoặc có đuôi
không hỗ trợ bị từ chối cả nhóm, giữ nguyên danh sách cũ. Có thể bỏ hết để xem
rỗng; dự án thật cần 1–8 tệp. Lên/xuống/bỏ dùng nút native và giữ focus. Quyền được
đặt lại khi thêm/bỏ/sắp xếp tệp, đổi khai báo nguồn hoặc thêm/bỏ WAV. Đây không phải
asset/hash/evidence validation. Không phát hiện được tệp trên đĩa bị sửa ngoài app.

Trạng thái tồn tại trong bộ nhớ trong suốt điều hướng; tải lại/đóng trang sẽ mất.
Không lưu localStorage, snapshot, review hay output. Mỗi sửa đổi tăng revision;
không có trạng thái “đã render/đã xem” để phục hồi. Các nút render/play/review/export
luôn disabled với lý do. Đi đến màn preview chỉ là điều hướng, không phải render.
Ba demo ghi pending MP4 thật; không dùng CSS animation hoặc ảnh thay video.

Nâng cao chỉ là đề xuất UI theo từng tệp: contain/cover, focal 0–100%, giây cảnh,
nguồn gốc, tên WAV. Focal chỉ bật với cover. Giá trị mặc định 4/3/5 giây theo mẫu
khi thêm tệp; không phải thời lượng tính thật. Không kiểm codec/trim/PCM/timeline,
không thực hiện crop, không dùng ảnh AI. Quyền tick không mở khóa chức năng.
AI luôn disabled vì chưa có quote/provider; không hiển thị chi phí bằng 0.

Bộ chọn trạng thái ở cuối shell chỉ hiển thị **ví dụ thiết kế** trên mọi màn,
không thay đổi dữ liệu, tác vụ hay quyền. Ví dụ tải không có timer/progress giả;
đóng ví dụ hoặc đi về nội dung để xem đường phục hồi đề xuất.

## Cấu trúc và cập nhật

- `screens/{gallery,media,preview,advanced}.html`: một file nguồn cho mỗi màn.
- `index.html`: shell nhỏ; `app.js`: bundle màn + hash router và hành vi.
- `copy.js`: tập trung wording Việt, toàn bộ vẫn chờ người phụ trách duyệt.
- `design-system.css`: token nội bộ, native controls, responsive và reduced motion.
- `mockup.json`: manifest màn/luồng; `DESIGN-ARCH.md`: quyết định và phần cần review.

Sau khi sửa một screen, đồng bộ bundle offline (không chạy server):

```bash
python3 - <<'PY'
from pathlib import Path
import json
root = Path('docs/mockups/quick-template')
app = root / 'app.js'
text = app.read_text()
router = text[text.index('(() => {'):]
screens = {p.stem: p.read_text() for p in sorted((root / 'screens').glob('*.html'))}
app.write_text('// File-mode screen bundle; exact copies of screens/*.html. See README for regeneration.\nwindow.QT_SCREENS = ' + json.dumps(screens, ensure_ascii=False, indent=2) + ';\n' + router)
PY
node --check docs/mockups/quick-template/app.js
node --check docs/mockups/quick-template/copy.js
```

## Kiểm chứng và việc còn lại

Đã kiểm JS syntax, JSON, màn/bundle bằng nhau, link/ID/copy key, label và lý do
nút disabled, không URL ngoài; tính tương phản chữ từ CSS. Chi tiết kết quả tại
`/tmp/voidmix-quick-work/mockup-result.md` trong workspace thực hiện.

Đã chạy Chromium headless qua Playwright Python có sẵn, mở file://: chọn tệp/drop,
reorder/bỏ/trần 8, reset quyền, giữ state qua route, focal/timing/WAV, text không
chèn HTML, 6 state ví dụ, các nút preview khóa, route sai và reload mất state.
Bốn route ở 375/768/1280 không tràn ngang; có keyboard/reduced-motion smoke.
Không JS error hoặc request ngoài. Ảnh Advanced 375px đã xem trực quan.
Chưa kiểm toàn bộ keyboard, zoom 200%, screen reader, font/dấu Việt và native
Windows. Không cài thêm, không chạy server. Browser mockup không thay thế UAT.
Không chạy pytest, renderer, export, paid call hoặc native app. Không chạm file
ngoài cây mockup trong repo. Main đang làm renderer ở các file độc lập.

BA cần duyệt câu chữ, 3 mẫu/motion/timing, rights/provenance/AI review, WAV/crop,
thông báo upload/giá/consent/diff AI và nội dung các trạng thái. Main cần kiểm browser
và sau này nối contract renderer thật trước khi bật bất kỳ hành động backend nào.
