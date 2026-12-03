# TS-T1 — schema, snapshot và compiler

Ngày 03/12/2026. **T1 full local regression đạt: 3459 passed, 3 Windows-only skipped, exit 0; Windows T1 chưa chạy.** Phạm vi được user giao sau khi đồng ý T0; không mở UI production
hoặc renderer text/logo ở mốc này. Parent: PLAN_TEMPLATE_STUDIO.md.

## Context / Audit Before Build

T0 có 4 màn mockup và hợp đồng ba layout; user yêu cầu tiếp T1 trước renderer.
Renderer hiện đọc scene asset/duration, chưa thực thi text/logo/layout region;
compile không được trả trạng thái ready-for-render để caller cũ bỏ qua các field.
Asset hash/probe chưa phải bằng chứng quyền pháp lý. Quyền sử dụng cần khai báo,
nhưng không biến khai báo thành AI SAFE hoặc codec đã kiểm.

## Goal

Biên dịch đúng ba template đã chốt thành intermediate plan có version, lưu/mở lại
snapshot nhất quán và từ chối render khi thiếu capability hoặc evidence thực.

## Constraints

- Không schema chứa code/filter tùy ý, URL remote, layer/scene tự thêm.
- Fail closed unknown version/key/type/capability, NaN/Inf/bool giả numeric.
- Local-only, không TTS tự động/paid AI/model download/cloud hoặc UI mới.
- Atomic save, kiểm path/hash; không báo rendered/exported khi mới compile.
- Không dựa vào trường codec do người dùng tự nhập để công bố đã probe.

## Scope A–E

A. Versioned template/project schema + 3 JSON original; duration1..60 giây,
1080×1920/30fps, chia frame nguyên bảo toàn tổng thời lượng, contain/cắt thẳng.
B. Compiler deterministic và error code+field path; voice-file optional, brand/voice
snapshot không liên kết sống với server.
C. Python API list/load/validate/compile/save/load snapshot/prepare-render; không HTTP/DB.
D. Chưa UI; giữ mockup và contract tài liệu làm baseline.
E. Unit/integration local cho cả 3 mẫu, invalid/tamper/path/hash/atomic failure,
prepare-render blocked khi thiếu image-loop/text/logo/layout/timing.

## ONE Design Choice

Compiler stdlib vào intermediate plan riêng, không đưa field chưa hỗ trợ cho
storyboard renderer v1 và không tạo engine thứ hai. T2 adapter mới chuyển plan
đã kiểm thành engine input; T1 chỉ kiểm contract và provenance local.

## Test Plan / Success Criteria

- Ba mẫu compile ổn định theo cùng input, giữ đúng slot order và tổng frame.
- Dữ liệu lạ/thiếu/quá giới hạn/tamper không được trạng thái completed.
- Save/load giữ exact template version/hash và asset snapshot; file đổi bị phát hiện.
- Rejected write giữ file cũ; không đọc path ngoài root hoặc symlink escape.
- Render-preparation báo capability/evidence thiếu, không tự chạy subprocess.
- Chạy focused test trước regression; chưa có T1 Windows packaging bằng chứng thì
  giữ unverified. Full pass mốc cũ không thay evidence source mới.

## Kết quả thực thi

- Thêm `schemas/template.v1.json`, `schemas/template-project.v1.json`, ba definition
  trong `templates/original/` và `autodub/template_studio.py`.
- Schema runtime subset đóng; canonical hash, template exact-byte hash, root-relative
  assets/hash, snapshot atomic và phát hiện snapshot/template/asset bị đổi.
- Compiler phân bổ frame nguyên bảo toàn tổng; không đánh metadata là đã probe.
- `prepare_render()` chặn mọi template tại T1; không có render/export output giả.
- Worker native lỗi sau khi ghi code; main đọc module và chạy **57 test T1 pass**,
  rồi nhóm T1+renderer+GUI+sandbox **128 passed**, exit 0 (7.82s).
- Full Python T1: **3459 passed, 3 Windows-only skipped, 2 warnings**, exit 0
  trong 495.24s; chưa tính làm bằng chứng T2 hoặc Windows packaging.
- Chưa Windows T1 packaging. Media import/copy, codec/alpha/
  timing probe, real font width, T2 render adapter và UI vẫn chưa triển khai.

## Rollback / Gate tiếp

Thay đổi additive; giữ snapshot mới, không tự downgrade/ghi đè project người dùng.
T2 chỉ bắt đầu sau main review T1 và test; T3 UI phải theo layout/copy đã duyệt,
không suy user approval thay cho nghiệm thu interaction thực tế.
