# Phase 1 + S1 — trạng thái thực thi

## Đã thực thi

### Phase 1

- `autodub/segment_shot_mapping.py`: mapping segment transcript → shot theo
  overlap, không đổi timestamp/TTS; đánh dấu segment cắt qua shot boundary.
- `autodub/shot_cache.py` + `rea_video_adapter.analyze(cache_dir=...)`: cache
  theo SHA-256 video + rea-video version + options; cache hit không gọi lại
  subprocess; ghi atomic `breakdown.json`.
- Gate độc lập đã được bảo vệ bởi `ground_truth_independent=true`.

### S1

- `autodub/script_analysis.py`: schema `voxdub.script-analysis.v1`, phân tích
  heuristic hook/problem/proof/CTA khi có transcript; pacing/shot strategy
  khi chỉ có breakdown; không bịa transcript hoặc claim.
- CLI:

```text
voxdub script-analyze --breakdown breakdown.json [--transcript transcript.json] \
  --output script_analysis.json
```

- Artifact có `transcript_available`, `evidence_mode`, roles, average shot
  duration, cuts/minute, limitations.

## Đã chạy trên 10 video đối tác

Đã tạo output tạm tại `/tmp/voidmix-partner-review/script-analysis/`.
Vì chưa có transcript gắn với các breakdown này, cả 10 report đều ghi rõ
`transcript_available=false`; chỉ kết luận pacing/visual structure, chưa kết luận
hook/problem/proof/CTA.

Các số đo nổi bật:

- Video 01: 22 shot, 2,047s/shot, 29,31 cuts/phút.
- Video 05: 31 shot, 2,375s/shot, 25,27 cuts/phút.
- Video 07: 8 shot, 1,746s/shot, 34,37 cuts/phút.
- Video 09: 20 shot, 1,278s/shot, 46,94 cuts/phút.
- Video 10: 76 shot, 1,883s/shot, 31,87 cuts/phút.

## Chưa hoàn thành trong Phase 1 + S1

- Chưa nối mapping vào GUI Editor; hiện là JSON artifact/CLI.
- Chưa có transcript thật cho 10 video đối tác nên chưa phân tích được lời
  thoại/hook/problem/proof/CTA đáng tin.
- Chưa có GUI chỉnh shot boundary.
- Chưa auto-retime TTS; cố ý giữ nguyên vì shot và speech segment khác nhau.
- Chưa tạo script sản phẩm mới; đó là S2/S3 sau khi S1 có transcript + review.
- Chưa có claim/originality gate đầy đủ cho script sinh mới.

## Các bước kế tiếp

1. Chạy transcript local cho 10 video, giữ artifact riêng từng video.
2. Chạy lại `script-analyze --transcript` để có vai trò hook/problem/proof/CTA.
3. Review mẫu trên các video có transcript trước khi mở rộng classifier.
4. Thêm GUI timeline + mapping review.
5. Mở S2: phân loại công thức kịch bản và tone.
6. Mở S3: product brief → sinh 3 script mới, kèm cổng claim/originality.
