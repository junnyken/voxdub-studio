# TS-T2 — media preflight và renderer bố cục cố định

Ngày 03/12/2026; user giao T2 sau T1, chưa commit/push và chưa nối UI production.
Parent PLAN_TEMPLATE_STUDIO.md. T1 full regression còn chạy ở lúc bắt đầu T2;
T1 focused57 và adjacent128 pass không thay full candidate evidence.

## Context / Audit

Compiler T1 hiện chỉ tạo voxdub.template-plan.v1 và chặn prepare_render. Renderer
storyboard hiện không loop ảnh, text/logo/layout region chưa thực thi, -shortest
có thể cắt timeline. Thêm primitive engine dùng chung có version; không coi field
text tồn tại là renderer đã hỗ trợ, không bật capability trước test output thật.

## Goal

Dựng ba layout nguyên bản từ plan T1 bằng media đã probe, chữ/logo đúng vùng và
output được đo thực, không báo hoàn tất khi thiếu capability hoặc evidence.

## Constraints

- Không UI, TTS/paid AI, provider/cloud, auto publish hoặc script từ template.
- Giữ API storyboard v1 cũ; extension additive với allowlist ba layout.
- Media root/hash validate lại; không giả codec/rights/AI SAFE từ declaration.
- Voice > timeline bị chặn, không trim/stretch; voice ngắn chỉ pad silence đến
  timeline và ghi policy trong evidence. Đây là policy kỹ thuật không đổi nội dung.
- Probe/encode timeout hữu hạn, output tạm rồi validate trước atomic replace;
  không làm mất file output cũ khi fail. Không ghi ra vị trí input assets.
- System Segoe ID phải resolve font có glyph Việt thực; fallback font phải
  đóng gói/ghi evidence rõ, không lặng lẽ font ngoài chưa có quyền.

## Scope A–E / Design Choice

A. Media evidence thực (format/codec/duration/frame/dimensions/hash/font/tool).
B. Primitive media rectangle contain, image loop, text box, logo box trong renderer
hiện có; không viết engine riêng mỗi mẫu. Probe helper tách gọn.
C. T1 adapter chỉ mở capability khi preflight+renderer đúng thực, không đọc trạng thái
hoàn tất từ input. No HTTP/DB changes.
D. Chưa UI production; lỗi code+field cho UI sau; giữ human review output.
E. Real FFmpeg tests ba layout, chữ Việt/ký tự đặc biệt, thời lượng, scene order,
voice pad/long block, codec/root/hash/overflow failures, legacy regression.

## Test / Success Criteria

- Real video đủ duration/fps/canvas đúng, ảnh loop hết scene, video không loop ngầm.
- Chữ/logo không tràn box/safe area, lỗi font/overflow phải chặn.
- Audio voice không bị cắt/đổi tốc độ, silent/no voice rõ; output không stale.
- Malformed plan/unknown primitive/version bị chặn trước encode.
- Focused/legacy/full tests ghi riêng; Windows T2 phải có candidate artifact evidence
  mới, không dùng gate a0923fb thay thế. Native GUI còn gate riêng.

## Kết quả local / giới hạn còn lại

- Extension `render_template_plan()` trong renderer hiện có; helper media preflight,
  font metrics/glyph checks, layout primitives, actual probe/decode và budget hữu hạn.
- `template_studio.render_project()` explicit adapter compile → engine preflight →
  render. `prepare_render()` T1 vẫn fail closed; không mở registry toàn cục hoặc
  tuyên bố input declarations đã probe chỉ vì compiled.
- T2+T1 focused **83 passed** sau adapter; nhóm legacy/editor trước đó **109 passed**.
  Lượt đầu short-video fixture sai cú pháp FFmpeg `.1`; sửa `0.1`, giữ assertion.
- Full Python T2 **crash exit134** khoảng40%, không assertion failure trước abort;
  main đang chạy diagnostic `-x -vv` lấy test chính xác. Chưa coi T2 full regression
  đạt; chưa Windows packaged candidate/Segoe metrics hoặc UI.
- Font fallback Barlow bundled có hash và glyph check, evidence ghi mapping; không
  coi fallback là Segoe thật. Media limit T2 256MiB/asset, ảnh24MP, video<=4096px/
  120fps là budget kỹ thuật mới, cần hiển thị rõ khi nối UI; không tái dùng giới hạn
  25MB của mockup làm production constraint.
- Có render thực 3 layout, frame/duration và audio length, negative/hash/codec/timing/
  overflow/timeout/atomic-output tests; chưa chứng minh bằng visual regression đầy
  đủ text/logo trên mọi frame hoặc chất lượng âm thanh cảm nhận. Chưa mở UI production.
- Không commit/push T0/T1/T2 trong lượt này theo phạm vi user.

## Rollback

Extension additive; nếu thiếu một capability vẫn giữ prepare_render blocked cho
layout cần nó. Không bật UI dựa trên partial implementation; preserve user media
và snapshots, chỉ dọn temp của chính lượt render.
