# Ngoại lệ tích hợp các repo video bên ngoài

## Phạm vi

VoxDub không copy nguyên ba repo vào runtime chính:

- `ffmpeg-skill` (MIT): áp dụng mô hình capability/verification và plan, không
  dùng lớp CLI Node của upstream trong bản Windows.
- `rea-video` (Apache-2.0): chạy tuỳ chọn qua `autodub/rea_video_adapter.py`,
  trong virtualenv riêng; giữ `NOTICE` của upstream nếu phân phối mã nguồn/
  dependency đó.
- `stickman-video-director` (MIT): chỉ áp dụng quy trình duyệt script → preview
  → full render. VoxDub đã có `--preview-seconds`; không thêm renderer mới.

## Cách dùng rea-video

Cài theo tài liệu upstream vào `.venv-rea`, không cài vào môi trường chính của
VoxDub. Cấu hình `REA_VIDEO_BIN` hoặc truyền `--rea-video-bin`. Lệnh VoxDub:

```text
voxdub analyze --file INPUT --output-dir OUTPUT [--language vi|en] [--vlm]
```

Mặc định không bật VLM. `breakdown.json` là kết quả bắt buộc; adapter không biến
kết quả lỗi thành dữ liệu rỗng.

## FFmpeg boundary

`autodub/media/render_quality.py` cung cấp:

- `inspect_ffmpeg()`: executable/version/filter/encoder/missing-filter evidence.
- `verify_render()`: file tồn tại, ffprobe JSON, duration và audio/video streams.

Preflight chạy capability check. Sau khi pipeline mux xong, bằng chứng được ghi
additive vào `quality_report.json` dưới `render_verification`, không thay đổi
quality gate cũ.

## Benchmark đã chạy

Ngày 13/11/2026, trên fixture nội bộ `mau_kiem_chay.mp4` (52,79 giây):

- `rea-video` upstream, `--no-vlm --no-packaging --no-asr --no-speakers --no-stems`: exit 0,
  sinh `breakdown.json` 45.742 bytes, phát hiện 4 shot.
- `voxdub analyze` qua adapter, binary trong `.venv-rea`, `--language vi` (adapter
  map thành `--lang zh` theo contract upstream): exit 0, sinh `breakdown.json`
  45.261 bytes, phát hiện 4 shot.
- Không dùng VLM hoặc nội dung mạng; chỉ dùng video fixture trong repository.

Kết quả này chứng minh đường gọi end-to-end hoạt động. Nó chưa chứng minh độ chính
xác shot detection trên video TikTok/Douyin thực tế; cần bộ mẫu có nhãn trước khi
cho kết quả shot tự động điều khiển timeline dubbing.


- Chưa coi shot detection là nguồn sự thật để tự chia transcript; cần benchmark
  video TikTok/Douyin thực tế trước.
- Không bật final loudness normalization mặc định: từng clip TTS đã có loudnorm
  và xử lý lại toàn file có thể làm thay đổi nhạc nền/ducking.
- `rea-video` có model/audio dependencies và license riêng của model; cần rà soát
  trước khi đưa vào bản thương mại.
