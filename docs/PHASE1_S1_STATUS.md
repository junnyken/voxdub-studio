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

## Transcript local và S1 có transcript — 13/11/2026

Đã chạy ASR local trên 10 video đối tác, tự nhận diện ngôn ngữ, không upload.
Kết quả: **8/10 video có transcript segment hợp lệ**, tổng **89 segment được
map vào shot** và chạy lại `script-analyze` với transcript + mapping.

Hai ngoại lệ:

- Video 06: audio gần như im lặng (`mean_volume=-91 dB`), không có transcript.
- Video 08: audio có tín hiệu nhưng Whisper/VAD không nhận được lời nói; retry
  không VAD vẫn 0 segment, confidence ngôn ngữ thấp. Giữ `transcript_available=false`.

Kết quả vai trò heuristic (chỉ là tín hiệu cần review, không phải phán quyết nghiệp vụ):

- Video 01: 2 hook, 2 explanation, 4 segment.
- Video 04: 1 cta, 1 segment.
- Video 05: 8 hook, 22 explanation, 8 cta, 38 segment.
- Video 10: 10 hook, 29 explanation, 2 cta, 41 segment.

Transcript tự nhận diện có thể sai ngôn ngữ hoặc câu chữ (đã thấy text nhiễu ở
một số video), nên S1 phải ghi `evidence_mode=heuristic` và chưa được dùng để
bịa claim/sinh kịch bản thương mại. Artifact đầy đủ nằm ngoài Git tại
`/tmp/voidmix-partner-review/s1-with-transcript/` và transcript tại
`/tmp/voidmix-partner-transcripts/`.

## S2 — phân loại công thức kịch bản

Đã thêm `autodub/script_formula.py` và CLI:

```text
voxdub script-formula --input script_analysis.json --output script_formula.json
```

Đã chạy trên 10 video đối tác:

- 05, 10: `hook-explanation-cta`, confidence 0.82.
- 01, 09: `hook-explanation`, confidence 0.68.
- 02, 03, 07: `demonstration-or-visual-sequence`, confidence 0.45.
- 04: `direct-message-cta`, confidence 0.58.
- 06, 08: `timeline_only`, thiếu transcript.

Classifier chỉ mô tả cấu trúc/pacing/role order. Nó cấm tái sử dụng source wording,
logo, footage, audio, claims và identifiable characters.

Đã thêm [product-brief.example.json](../benchmarks/product-brief.example.json) và
`autodub/product_brief.py` để kiểm tra input trước khi sang S3. Product brief bắt
buộc có product, audience, problem, benefits, proof points, campaign goal, CTA và
forbidden claims; thiếu proof/claim sẽ bị chặn, không tự bịa.

## S3 — sinh script sản phẩm có guardrails

Đã thêm `autodub/script_generator.py` và CLI:

```text
voxdub script-generate --brief product-brief.json \
  --formula script_formula.json --output product-scripts.json
```

Generator tạo 3 biến thể `safe`, `balanced`, `strong_hook`. Mỗi biến thể:

- Chỉ dùng cấu trúc nguồn, không copy source wording.
- Chỉ dùng proof points có trong Product Brief.
- Không dùng logo/footage/audio/nhân vật nguồn.
- Chặn claim rủi ro và forbidden claims.
- Gắn `requires_human_review=true` trước khi dựng video.

S3 hiện là template deterministic; chưa tự điền Product Brief vì chưa có sản phẩm
đích của user. Không sinh nội dung thương mại giả.

## Storyboard bước tiếp theo — Mắt Bão

Đã thêm `autodub/script_storyboard.py` và CLI:

```text
voxdub storyboard-build --brief benchmarks/product-brief.json \
  --scripts product-scripts.json --variant balanced \
  --output mata-bao-storyboard.json
```

Đã chạy end-to-end với Product Brief Mắt Bão: storyboard `balanced` gồm 5 cảnh,
23 giây, gồm hook/problem/solution/proof/CTA. Storyboard không yêu cầu asset nguồn,
không tự lấy footage/audio/logo đối tác và vẫn gắn `requires_human_review=true`.
Artifact thử nghiệm nằm ngoài Git tại `/tmp/matbao-storyboard.json`.
