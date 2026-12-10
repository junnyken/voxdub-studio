# Quick Template Studio — video tham chiếu kỹ thuật

## Bản chỉnh hình ảnh polished-v2 — chưa duyệt thẩm mỹ

Sau phản hồi bản cũ chưa đẹp, thêm ba candidate 10,8 giây có artwork/ánh sáng,
bố cục và âm thanh tự tạo mới; không ghi đè bộ kỹ thuật bên dưới. Gallery native
ưu tiên bộ này khi có catalog. Các hiệu ứng template vẫn là runtime thật, không
phải quảng cáo một engine mới. Chữ chồng trong dissolve và chữ ra khỏi khung khi
slide vẫn là giới hạn quan sát được; chưa gọi chất lượng thị giác đã đạt.

- [Product Clean mới](polished-v2/product-clean/candidate.mp4) · [dải frame](polished-v2/product-clean/contact-sheet.jpg)
- [Service Rhythm mới](polished-v2/service-rhythm/candidate.mp4) · [dải frame](polished-v2/service-rhythm/contact-sheet.jpg)
- [Announcement Story mới](polished-v2/announcement-story/candidate.mp4) · [dải frame](polished-v2/announcement-story/contact-sheet.jpg)
- [Art direction và nguồn](polished-v2/README.md) · [catalog](polished-v2/catalog.json)

Kiểm riêng bộ mới:

```bash
.venv-test/bin/python scripts/render_quick_template_demos.py verify --variant polished-v2 --deep
```

## Bộ candidate kỹ thuật ban đầu

Ba candidate do công cụ nội bộ tự vẽ và tổng hợp âm thanh; **không phải kết quả khách hàng**.
Đã có MP4 thật, thumbnail trích từ frame 36, nguồn media, project, plan và manifest hash.
Mỗi video: **7,2 giây / 216 frame / 1080×1920 / 30fps / H.264 yuv420p + AAC**.

| Profile | Video | Thumbnail | Bằng chứng |
|---|---|---|---|
| product-clean | [candidate.mp4](candidates/product-clean/candidate.mp4) | [thumbnail.png](candidates/product-clean/thumbnail.png) | [manifest.json](candidates/product-clean/manifest.json) |
| service-rhythm | [candidate.mp4](candidates/service-rhythm/candidate.mp4) | [thumbnail.png](candidates/service-rhythm/thumbnail.png) | [manifest.json](candidates/service-rhythm/manifest.json) |
| announcement-story | [candidate.mp4](candidates/announcement-story/candidate.mp4) | [thumbnail.png](candidates/announcement-story/thumbnail.png) | [manifest.json](candidates/announcement-story/manifest.json) |

## Kiểm lại từ repo root

```bash
.venv-test/bin/python scripts/render_quick_template_demos.py verify
.venv-test/bin/python scripts/render_quick_template_demos.py verify --deep
```

Deep verify kiểm nguồn/hash/canonical compile, full decode, exact frame/canvas/fps,
thumbnail, waveform AAC, motif và mẫu chuyển động. Không thay thế đánh giá bằng mắt/tai.

Tạo lại vào **thư mục mới** (không ghi đè candidate đã có):

```bash
.venv-test/bin/python scripts/render_quick_template_demos.py generate --output /tmp/voidmix-quick-demo-new
```

Dùng đường dẫn mới chưa tồn tại cho mỗi lượt. Lệnh generate không chạy server, không
tải tài nguyên, không gọi provider hoặc publish. Quyền sử dụng nguồn là khai báo
của fixture tự tạo, không phải kết luận xác minh pháp lý.

## Giới hạn nghiệm thu

`status: demo_ready` nghĩa là artifact kỹ thuật đã có; `review_status` vẫn là
`pending-human-review`. Chưa nghiệm thu native Qt/Windows playback, chất lượng nghe,
wording, nhịp dựng hoặc UAT người dùng. Các candidate chưa được nối vào native gallery.
