# Các phần còn lại sau multi-format preview

## Stabilization 02/12/2026 — gate hiện hành

Theo [PLAN_STABILIZATION_2026-12-02.md](PLAN_STABILIZATION_2026-12-02.md).
Phải tách kết quả local khỏi Windows artifact và cloud; không đánh dấu release-ready
chỉ vì compile/import hoặc regression local xanh.

- **Windows packaged gate: ĐẠT** tại SHA `a0923fb`, dry-run `46857240040`.
  Main đọc artifact clean/upgrade/negative-control: frozen exe chạy thật,
  media tools local/cùng sibling hợp lệ; ZIP SHA256 và số đo trong TEST_LOG.
  **Còn lại:** thao tác GUI trên Windows thật (sửa/lưu/render/responsiveness),
  không coi diagnostic headless chứng minh trải nghiệm GUI.
- **Cloud:** ngày 02/12, app public health 200 (`3.17.22`, `d08aeb0fb4f3`);
  worker host ghi trong CI có certificate hết hạn `2026-11-15T23:59:59Z`.
  MCP Vibe Host hiện không liệt kê app/worker VoxDub; chưa xác nhận được mapping
  triển khai chuẩn/quyền quản lý. Không thay host phỏng đoán hoặc bỏ xác minh TLS.
  Cần đối chiếu tài nguyên hiện hành trước khi sửa certificate/route hay test job.
  Lượt tiếp: main gọi `get_project` đúng ID worker lưu trong CI, nhận
  `PROJECT_NOT_FOUND`; đây là lỗi tra cứu/phạm vi tài khoản, không chứng minh
  tiến trình worker chết hoặc cho phép tự tạo stack thay thế.
- **Public release:** GitHub latest vẫn `v3.17.22` ngày 28/09. Không tự tag, push,
  publish hoặc deploy production trong đợt ổn định local này.


## A/B measurement

`ab_measurement.py` tạo manifest không có số liệu giả. Sau khi phát hành các variant,
điền observation từ platform (impressions, views, watch time, completion, CTR,
conversions). Preview local không được coi là dữ liệu hiệu quả.

## Windows packaged verification

### Đường kiểm storyboard đã chuẩn bị (02/12/2026)

- Executable có diagnostic `--tu-kiem-storyboard --bang-chung <folder>`;
  từ chối source/non-frozen/non-Windows bằng exit 4 và `ok=false`.
- Tạo hai clip màu local, gọi cùng renderer mà GUI sử dụng, ffprobe kiểm
  160×90 và 1.2s ±2 frame, decode frame kiểm màu/thứ tự và human-review status.
- `kiem_goi_phat_hanh.py` gọi diagnostic bằng candidate exe ở cả clean/upgrade
  trước dub hiện có, kiểm executable/renderer/media tools thuộc vùng cho phép.
- Main chạy nhóm gate+storyboard+editor: **117 passed**, exit 0. Không phải bằng
  chứng Windows; không tuyên bố kiểm GUI responsiveness bằng diagnostic headless.
- Đã push/chạy Windows dry-run; **clean/upgrade/ca âm đạt** trên `a0923fb`,
  run `46857240040`, main đã đọc artifact. Chưa publish release; GUI Windows
  tương tác vẫn chưa nghiệm thu.


Chạy trên Linux:

```bash
bash scripts/verify_windows_release.sh
```

Script chỉ kiểm tra import/compile/spec; vẫn cần build `.exe` và chạy smoke test trên
Windows thật trước khi phát hành.

## Public/deploy

Chưa tự động public vì chưa có target URL/account/deploy approval. Release package
local đã có checksum; bước public cần target cụ thể và runbook riêng.
