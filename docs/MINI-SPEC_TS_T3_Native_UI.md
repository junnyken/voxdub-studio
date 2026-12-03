# TS-T3 — UI native Template Studio

Ngày 03/12/2026, user yêu cầu tiếp tục xây dựng theo plan đã chốt. T0 baseline
được chấp thuận; T1 full3459pass/3Windows skip; T2 focused83pass và full đang chạy.
Không commit/push hoặc phát hành lượt này.

## Goal

Người dùng đi luồng native gallery→slots→brand/voice→preview/review/export bằng
compiler/renderer thực, lưu/mở lại snapshot và không xuất nhầm preview stale.

## Constraints / Scope A–E

A. Exact T1 project schema; copy file vào asset root riêng của dự án, hash/declaration
người dùng, không giả legal SAFE. Giới hạn256MiB rõ; codec/alpha/timing do preflight.
B. Import/hash/render ngoài GUI thread; snapshot immutable trong mỗi job, output
preview riêng và chỉ copy atomic sau explicit review cùng plan/hash.
C. Reuse ts.compile_project/save_snapshot/load_snapshot/render_project, không HTTP.
D. QWidget/components/tokens hiện có, wording tập trung, 3 template original;
đủ missing/error/unsupported/loading/stale; không timeline, không paid AI/TTS.
E. Qt offscreen unit lifecycle/save/reopen/review invalidation và 1 real render,
legacy tests; full regression candidate mới, Windows interactive T4 còn riêng.

## Design Choice

Một page native nhiều bước, worker sở hữu I/O nặng, main thread chỉ cập nhật UI.
Preview hash phải còn khớp dữ liệu hiện tại khi review/export; thay file dù không
đổi text vẫn cần kiểm hash trước xuất. Không tự báo export thành công bằng giả lập.

## Local verification 03/12

- Native page 4 bước, import/hash QThread, save/reopen, real render adapter,
  Qt playback, review/hash stale gate và export atomic no-clobber.
- Main nối entry từ Home; page hidden trong sidebar để không làm menu dài thêm;
  PAGE_COUNT24 và FEATURES đồng bộ. PyInstaller thêm schemas/templates/font fallback.
- Main targeted UI+compiler+renderer+sidebar/features: **124 passed**, exit0 (35.61s).
  Full diagnostic trước integration app cuối: **3499 passed,3 skipped,2 warnings**,
  exit0 (484.37s); lượt full trước đó abort134 khoảng40%, chưa tái hiện/root-cause,
  không gọi intermittent crash đã fixed chỉ vì rerun xanh.
- Native gallery offscreen khởi động/chụp ảnh được; Qt multimedia cảnh báo thiếu
  PipeWire/PulseAudio trong workspace, không coi đây là bằng chứng nghe âm thanh.
- Chưa Windows packaged T3 hoặc DPI/UAT; preparation script pass không thay artifact.
- Chưa commit/push T0–T3 theo phạm vi user.

## Final integration verification

- Thêm native end-to-end cho cả ba template: project qua UI, import nền PNG,
  voice/logo ở announcement, save/reopen, render thật, output probe/hash, helper
  export exact bytes và negative stale/asset tamper. Không giả playback/review.
- Native/compiler/renderer focused: **99 passed**, exit0 (39.12s).
- Full candidate integration: **3501 passed,3 Windows-only skipped,2 warnings**,
  exit0 (533.95s). Lượt này không tái hiện Qt abort trước; chưa xác định nguyên
  nhân intermittent crash nên không ghi đã fixed triệt để.
- Diagnostic `--tu-kiem-template` chuẩn bị frozen Windows, từ chối source;
  local real exercise+packaging tests **5 passed**, exit0 (15.66s).
  Chưa Windows artifact execution, chưa UAT nghe/xem native trên Windows.
- Backend thiếu mongodb-memory-server sau thay đổi môi trường; npm ci từ lockfile
  --ignore-scripts khôi phục. Retry backend **852pass/1skip**, website79pass/buildpass.
- npm audit backend: **1 critical,7 high,2 moderate**, gồm mongoose/fastify/axios/
  nodemailer và dependencies. Không auto audit-fix; release security blocker riêng.
- Không commit/push lượt này; Windows candidate cần đưa exact source lên ref CI
  hoặc runner Windows đã ủy quyền, không chạy remote ref cũ thay cho bản local.

## Success / Rollback

- Native main entry truy cập được page mà không thêm overload sidebar không kiểm.
- Save/reopen đúng dữ liệu; errored/cancelled operation không phá source/last output.
- Export chỉ exact preview reviewed, stale/failed bị chặn, app close không hủy thread sống.
- Test và limits ghi thật; UI native local không thay Windows packaged UAT.
- Additive page/entry; lỗi thì giữ editor cũ và dữ liệu user, không downgrade snapshot.
