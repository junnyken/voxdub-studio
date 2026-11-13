# Shot benchmark

`shot_ground_truth.example.json` là template, không chứa nhãn giả. Người duyệt phải
điền ít nhất 3 video thật và boundary giữa các shot bằng giây. Không lấy boundary từ
`rea-video` để làm ground truth.

## Fixture hiện có

`mau_kiem_chay.mp4`, `tap01_clip.mp4` và `tap02_clip.mp4` là fixture nội bộ.
Trong lượt kiểm tra ngày 13/11/2026, `tap01_clip.mp4` và `tap02_clip.mp4` có cùng
nội dung (cùng duration/hình ảnh), nên **không được tính là hai video độc lập** để
vượt `min_videos`. Kết quả rea-video trên chúng chỉ dùng kiểm tra tính ổn định.


```bash
voxdub shot-benchmark \
  --manifest benchmarks/shot_ground_truth.json \
  --output-dir /tmp/voxdub-shot-runs \
  --report benchmarks/shot_gate.json \
  --rea-video-bin .venv-rea/bin/rea-video
```

Mặc định một boundary đúng nếu sai số không quá 0,5 giây. Gate yêu cầu tối thiểu 3
video, precision >= 0,90 và recall >= 0,90. Có thể tăng ngưỡng khi bộ dữ liệu lớn hơn.

- Exit `0`: gate pass, report có `auto_sync_enabled: true`.
- Exit `2`: thiếu nhãn, benchmark lỗi hoặc chưa đạt; auto-sync bị khóa.

## Quy trình gán nhãn

1. Chọn video nội bộ/được phép sử dụng, đại diện cho các loại nội dung thật.
2. Đo `duration_s` bằng `ffprobe`.
3. Xem video và ghi thời điểm bắt đầu mỗi shot sau shot đầu vào `boundaries_s`.
4. Nên có người thứ hai rà lại các boundary; ghi chú bất đồng ngoài manifest.
5. Chạy benchmark; không sửa nhãn để làm đẹp điểm số.
6. Chỉ dùng `autodub.shot_timeline.build_auto_sync_timeline()` khi gate đã pass.

Timeline tạo từ breakdown trước khi gate pass chỉ có `review_only: true` và không được
điều khiển pipeline dubbing.
