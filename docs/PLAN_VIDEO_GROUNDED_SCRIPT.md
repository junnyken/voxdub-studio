# VG — Video tham khảo → kịch bản có căn cứ → Template Studio

Ngày04/12/2026; user giao thực hiện tuần tự đủ6bước. Không fine-tune/huấn luyện
model, không clone nội dung đối thủ, không bỏ claim/originality/human review.

## Context / Audit Before Build

Local S1 heuristic transcript/shot, S2 confidence nhánh không accuracy đo, S3 công
thức còn hạn chế. script_storyboard trước có MatBao hook/domain/proof fallback;
generator đặt false cho invented/copy dù không so nguồn. SaaS H2/H3 có fingerprint
nhưng chưa pilot live candidate này. Template Studio Windows1d88d92 packaged
clean/upgrade/negative pass không chứng minh chất lượng script/GUI UAT.

## Goal

Biến bằng chứng video có nguồn/mốc thành cấu trúc tham khảo và kịch bản theo brief,
review tường minh trước mapping vào slot template, không bịa chứng minh hoặc cắt ý.

## Constraints

- Không paid AI/network-provider/live pilot khi chưa xác nhận cost/đích dữ liệu.
- Không giả verification từ user-declared proof hay boolean cố định.
- Không mất nội dung review khi compress/map; unsupported phải blocked rõ.
- Tách source evidence, semantic claims, source similarity và user approval.
- Gate nào thiếu evidence vẫn chưa đạt; source snapshot bị đổi làm review stale.

## Scope A–E / ONE Design

A. Bằng chứng có type,timestamp,text/hash,quality state; claim nối đúng brief field,
proof giữ declared/verified phân biệt; review binds content+evidence hash.
B. Compiler/generator local deterministic closed vocab; input nguồn không chạy code
hoặc trở thành instruction; không tuyên bố hiểu video từ transcript rỗng.
C. Adapter Python sang ts project, không endpoint mới hoặc live server state.
D. UI review rõ source→draft→errors→approve; chưa tự render/export khi mới approve.
E. Multibrand/empty evidence/noisy transcript/claim/copy/stale/mapping overflow tests;
pilot real licensed video phải ghi đúng môi trường/chi phí và kết quả chưa đo.

## Thứ tự / nghiệm thu

1. Generic S3/storyboard: bỏ hardcode và false checks; blocked input không ra ready.
2. Evidence contract: timestamp provenance, chất lượng/thiếu, canonical hashes;
   reject unknown/null/NaN/timestamps sai, source không đủ nội dung phải nói thiếu.
3. Grounding/review: claim nối brief facts; similarity chỉ có dữ liệu mới checked,
   không coi lexical pass là factual truth; review hash invalidation.
4. Adapter: explicit mapping reviewed script→template slots. Chặn quá scene/char/
   timing, không cắt ý/synthesize voice/paid AI tự động; manual mapping khi không khớp.
5. Pilot local bộ media sở hữu, known transcript/structure có ground truth độc lập;
   report failure/missing thay vì accuracy giả. SaaS pilot gated theo quyền/cost.
6. Native/Windows UAT và docs; không dùng old artifact thay candidate mới.

## Test Plan / Success Criteria

Mỗi bước focused trước kế tiếp, final adjacent+full regression; source generated
fixtures không được gọi video thực tế đại diện mọi ngành. Không có output claim
verified nếu thiếu chứng cứ; review/adapter phải reject tampered/stale snapshot.
Ba mẫu chỉ nhận mapping fit hợp đồng và đúng asset ownership/root. Không tựpublish.

## Execution evidence

1. Generic generator/storyboard: bỏ MatBao fallback, preserves exact selected lines,
   blocked propagation; booleans chưa kiểm thành null/NOT_CHECKED và proof declared.
2. Evidence immutable source/time/hash/quality, transcript/OCR tách biệt; không I/O
   đọc source ngầm hay xác nhận quyền. Timestamp/unknown/tamper tests.
3. Review hash binds script/brief/evidence, lexical8word overlap chỉ là gate bảo thủ,
   không kiểm semantic truth. Claim inventory do caller khai; bỏ sót claim không tự
   được phát hiện. Người review phải explicitID/note; source noisy/missing blocked.
4. Adapter consumes mọi line exactly once, map explicit text slots, chặn overflow
   và timeline thiếu; không tự narration-align hoặc bỏ ý. Chưa UI integration.
5. Pilot fixture kỹ thuật:9/9 expected cases, real render1080×1920/30frame1s,
   nhưng audio là signal không phải speech, transcript/OCR supplied không đo extraction.
   Generator→slot thực tế TEXT_OVERFLOW; manual rewrite/review cần thiết.
6. Main focused **101passed**, exit0 (5.82s), sau sửa import fixture test.
   Full Python **3599passed,4skipped,2warnings**, exit0,543.49s.
   Chưa native review UI, Windows candidate mới hoặc humanUAT,
   chưa liveSaaS pilot/cost approval; không tuyên bố hoàn tất cả6bước.

## Rollback

Additive/versioned contracts, giữ project/source evidence; quay lại manual script
review khi adapter fail, không bỏ safety để dùng pipeline cũ; không sửa production.
