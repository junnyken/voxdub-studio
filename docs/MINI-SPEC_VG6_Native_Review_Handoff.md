# VG6 — native evidence review và handoff

04/12/2026; user yêu cầu tiếp tục các đề xuất. Parent PLAN_VIDEO_GROUNDED_SCRIPT.md.

## Goal

Người dùng xem snapshot nguồn/kịch bản, nhập grounding/claim inventory rõ ràng,
review đúng hash rồi mapping lossless vào project Template Studio đang có tài sản.

## Constraints / Scope A–E

A. Dùng evidence/review/adapter contract hiện có; không auto đổi noisy/unreviewed
thành reviewed. Reviewer ID/note explicit, khai báo không thành factual/legal truth.
B. JSON load bounded, hash/adapt ngoài GUI thread; edits invalidate approval.
C. Signal chỉ mang adapted project+mapping manifest sau gate, không tự render.
D. Panel native gắn Studio; errors/warnings/source time/type/text rõ, không nhập
kịch bản như lệnh hệ thống. Prototype cần import fileJSON có schema, không model call.
E. Test stale/missing/noisy/copy/overflow/tamper+handoff; helper fixtures không phải
human UAT. Full regression và Windows candidate mới sau integration.

## Design Choice / Audit

Review panel nằm trong Studio project có base assets hợp lệ; handoff thay text slots
qua adapter validated thay vì đi qua generator lại hoặc tự trim. Giữ source evidence
immutable trong phiên review; dữ liệu nguồn sửa phải tạo report/approval mới.

## Implementation evidence

- ScriptReviewPanel bounded JSON/file load, evidence table/time/quality, editable
  script lines, grounding/claim inventory and explicit reviewer/note. Review and
  adapter QThreads; edits invalidate approval; blocked source cannot handoff.
- Studio button opens owned native panel. Base snapshot hash checked after worker
  mapping to reject parent changes; handoff only text slots, marks preview stale.
  Panel lifecycle included in Studio is_running/defer_close/shutdown; modules explicit
  PyInstaller imports. No automatic render/export or provider call.
- Main focused **79passed**, exit0 (2.02s), includes real adapter host tests.
  Fixture originally1s for4s script failed correctly; set explicit4s, no gate relaxed.
- Full VG6 regression **3625passed,4skipped,2warnings**, exit0 (482.69s).
  Skip3Windows+1explicit local preparation; không coi là Windows candidate proof.
  UI là technical JSON/grounding review, không fullyguided nontechnical editor.
  Native startup từ Studio pass; Windows mới/human UAT vẫn chưa nghiệm thu.

## Success / Rollback

Không có approval/handoff khi reportblocked hoặc stale. Text mapping đủ mọi dòng một
lần, không giữ text chưa duyệt từ baseproject. Handoff đánh preview stale và không
xuất tự động. Owner shutdown phải chờ mọi worker của panel. Nếu fail giữ project
cũ và cho sửa input, không bỏ safety gates hoặc xóa asset người dùng.
