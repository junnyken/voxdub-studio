# VG7 — Hướng dẫn từ video đến kịch bản có căn cứ

- ID: VG7; parent: VG / VG6; ngày: 04/12/2026.
- Trạng thái: đang thực thi VG7.0/session nền và VG7.1 local jobs; mockup đã kiểm browser, chờ BA duyệt trước productionUI. Chưa nghiệm thu toàn VG7.
- Nguồn yêu cầu: user giao PLAN ONLY; main sở hữu cập nhật plan index và audit review.

## Context

VoxDub Studio là desktop Windows PySide6, engine nặng chạy trong venv/subprocess riêng.
VG6 đã có evidence snapshot, review gắn hash và adapter vào Template Studio, nhưng người dùng
phải chuẩn bị JSON/grounding; chưa có luồng tự trích xuất rồi sửa bằng chứng dễ dùng.
Bốn giới hạn cần khép: giao diện kỹ thuật, chuẩn bị evidence thủ công, thiếu Windows/UAT
đúng candidate, và nguy cơ hiểu kiểm tra trùng chữ thành xác minh sự thật/quyền.

Tài liệu nền đã đọc: `CLAUDE.md`, `docs/PLAN.md` (đầu mục VG/Studio),
`docs/PLAN_VIDEO_GROUNDED_SCRIPT.md`, `docs/MINI-SPEC_VG6_Native_Review_Handoff.md`,
`docs/PILOT_GROUNDED_SCRIPT.md`; không đọc rộng `TEST_LOG.md`.
Áp dụng cấu trúc Playbook v2 tại `../hoc-tap-marcom/MINI_SPEC_PLAYBOOK.md` và
`/home/coder/.claude/skills/ui-ux-resource-navigator/SKILL.md` cho hệ thống UI/trạng thái/wording.

Bằng chứng cũ, không suy rộng:
- VG6 full regression: **3625 pass, 4 skip** theo handoff; không phải Windows VG6 proof.
- Studio Windows `1d88d92`, run `47260250893`: clean/upgrade/negative ba template đạt;
  artifact này có trước VG6, không chứng minh wizard VG7 hoặc native human UAT.
- Whisper tiny offline trên fixture thuộc dự án: espeak tổng hợp, 8 segments,
  WER **21,11% = 19/90**; không phải tiếng người, OCR accuracy hay độ chính xác thị trường.
- Working tree VG6 đang uncommitted: bảo toàn toàn bộ, không reset/stash/ghi đè.

## Goal

Giúp người dùng không chuyên tạo và sửa kịch bản từ bằng chứng video có truy vết, rà đúng phiên bản rồi chuyển đủ nội dung vào template mà hiểu rõ phần chưa được xác minh.

## Constraints

1. Chỉ điều phối engine/validator/adapter hiện có; không tạo pipeline ASR/OCR thứ hai.
   GUI/file extract/probe chỉ khởi chạy sau khai báo quyền sử dụng cho tác vụ đọc;
   không cần quyền thì chỉ cho lưu form nháp, không hash/decode/extract nguồn.
2. Offline với engine đã cài không cần tài khoản/dịch vụ; không tự tải model hoặc gọi provider.
3. ASR/OCR là bản trích chưa rà; không tự gán `quality=reviewed` hay giả xác nhận con người.
4. Giữ text gốc, chỉnh sửa, mốc, nguồn và lịch sử; không cắt bỏ dữ liệu để qua gate.
5. Tách rà nội dung, xác minh ngữ nghĩa và khai báo quyền; không hứa bảo đảm bản quyền.
6. Mọi sửa đổi liên quan làm approval/preview phụ thuộc hết hiệu lực; thiếu dữ liệu phải nói rõ.
7. Không nới ngưỡng lexical để báo xanh, không dùng AI judge tự kết luận SAFE.
8. Chỉ native Qt trong app, tokens hiện có; BA duyệt mockup và chữ tiếng Việt trước khi code UI.
9. Phiên lập kế hoạch chỉ ghi file này; không source/tests/settings/docs khác, test/install/network,
   CI/push/deploy/paid AI hoặc agents; không coi kế hoạch là quyền release.

## Audit Before Build — dẫn chứng và gap

Các dòng dưới là vị trí của working tree được đọc, phải đối chiếu lại trước implementation.

| Nơi hiện có | Đã đúng | Gap cần khép / loại |
| --- | --- | --- |
| `autodub_gui/script_review_panel.py:79`, `:89`, `:113`, `:148` | Evidence view, JSON bounded, reviewer/note, invalidation | JSON là đầu vào chính; thiếu wizard/correction; UX/state |
| `autodub/script_evidence.py:16`, `:65`, `:126`, `:135` | Type/time/hash, snapshot immutable, strict schema | Chưa lưu original/corrected/reviewer history; domain/provenance |
| `autodub/script_review.py:45`, `:85`, `:128`, `:146` | Ref/claim binding, lexical, approval recompute | Claim do caller khai; không tự phát hiện đủ claim hay xác minh truth; vocabulary |
| `autodub/script_template_adapter.py:9`, `:24`, `:34` | Mọi dòng dùng đúng một lần, chặn overflow/timing | Generator dài không fit; cần UI giải thích và sửa có review mới; UX |
| `autodub_gui/template_studio_page.py:28`, `:50`, `:632`, `:653` | Import 256 MiB, root/hash, parent snapshot gate | Chưa entry wizard; preview đổi phải mất xác nhận; integration |
| `autodub/flow_blueprint.py:59`, `:259`, `:271`, `:401`, `:448` | Sampling/dedup, ASR/OCR reusable, thiếu evidence có cảnh báo | Bundle trong RAM, tự chọn cloud OCR, evidence bị giới hạn; privacy/data |
| `autodub/transcribe_tool.py:487`, `:619`; `autodub/speech/transcriber.py:479` | ASR wrapper/cancel/streaming | Cần snapshot raw trước merge/filter và resume theo danh tính input; data |
| `autodub/media/text_regions.py:550`, `:640` | Local OCR có lựa chọn rõ, cloud branch riêng | Wizard phải khóa local, giữ raw observations và coverage; service |
| `autodub/subprocess_watchdog.py:47`; `autodub/config.py:644`, `:750`, `:834` | Watchdog, tìm engine/model cũ | Job cần quản lý timeout/resource/fallback thực tế; observability |
| `autodub_gui/workers_setup.py:222`, `:259`; `autodub_gui/setup_wizard.py:617` | Setup worker và đường cài có sẵn | Setup đọc stdout/wait chưa bounded; không chạy ngầm trong extraction; lifecycle |
| `autodub_gui/pages/voice_library.py:293`; `autodub_gui/tokens.py:1` | Mẫu thư viện/preview, bộ token native | Tái dùng pattern, không coi thư viện voice là engine registry; UX |

## ONE Design — điều phối cục bộ trên hợp đồng hiện có

Một session versioned trong project nối: source → extraction wrappers → evidence revisions →
brief/claim registry → generator/review hiện có → adapter → Studio preview.
Controller sở hữu worker và snapshot, UI chỉ phát hành động; không dùng FlowBlueprintWorker
vì worker đó gọi SaaS sau extraction. Tách/harden helper local trong wrapper hiện có khi cần,
không sao chép thuật toán. Khóa `BO_DOC_CUC_BO` ngay cả khi SaaS đã cấu hình;
không gọi nguyên wrapper có cloud auto-selection hoặc dùng bản evidence đã bị giới hạn làm archive.

### Scope A — Domain model, trạng thái và provenance

- Thêm session envelope có schema version; giữ `script-evidence-v1` và ý nghĩa enum cũ.
  Bản mới lưu revision; chuyển sang v1 bằng projection có validation, không bỏ provenance archive.
- Source: ID, media SHA-256 thực đọc, size/duration/metadata đã probe, reference local,
  rights declaration + người khai/thời điểm/phạm vi/attachment refs; không lưu cookie/token.
- Record: stable ID, source hash, type ASR/transcript hoặc OCR riêng, interval hợp lệ,
  `original_text` bất biến, `corrected_text`, revision/parent hash, engine/model/version/options,
  trạng thái extraction, coverage và reviewer ID/time/action/note/content hash.
- Trạng thái job bắt buộc: `idle → validating → extracting → partial|extracted`;
  nhánh `engine_missing|cancelled|timed_out|resource_failed|failed`; retry tạo attempt mới.
- Trạng thái record: `extracted/unreviewed → corrected → reviewed_by_user` qua xác nhận rõ;
  record không sửa vẫn cần xác nhận nếu được dùng; missing/noisy không tự thành reviewed.
  Đây là trạng thái envelope, không đổi enum v1; chỉ projection đã có review hợp lệ mới đặt `reviewed`.
- Trust độc lập: extraction quality, human review, `semantic_verified` và `rights_declared`.
  VG7 không tự tạo semantic verification; vắng chứng cứ là unknown/not verified.
- Session: `draft → evidence_pending → brief_pending → script_pending → ready_for_user_review
  → reviewed_by_user → ready_for_media_preflight`; blocked/stale giữ lý do và đường sửa.
  Preview giữ `ready_for_review`; export chỉ sau xác nhận preview đúng hash (`export_reviewed`
  là nhãn nghiệp vụ dự kiến, không sửa enum Studio). Các trạng thái này không là `release_approved`.
- Save atomic snapshot + manifest hash, tách raw/completed/partial; partial không được giả complete.
  Kết quả worker chỉ apply khi session ID/generation/input hashes còn khớp; late result bị loại.

### Scope B — Service / engine

- Reuse prepare_audio/transcribe, read_text_regions, sampling/dedup và media preflight.
  Giữ raw ASR/OCR trước strip/merge/filter/cap; derived view có link về record gốc.
  Giới hạn gửi/xem không được xóa raw; hiển thị sampling policy và vùng chưa đọc được.
- Reuse import bounded 256 MiB cho source mp4 của lát cắt đầu; reuse probe/codec/dimension/
  duration/resource checks của Studio, không suy đuôi file là media hợp lệ.
  VG7.0 chốt ma trận limit thực tế từ validator; 90s là khuyến nghị coverage, không hard limit giả.
  Ngoài format/limit đã xác nhận: báo rõ unsupported, không tự mở rộng downloader/platform.
- Cache key = media hash + engine/model digest/version + options/language + sampling policy/schema.
  Resume chỉ reuse chunk hoàn tất được kiểm hash; đổi một thành phần phải invalidate phần phụ thuộc.
  Rerun không ghi đè sửa tay; đưa revision mới vào diff để người dùng chọn.
- Mỗi pha có timeout/no-progress watchdog, cancel_event và giới hạn RAM/CPU/disk đã công bố;
  worker con phải kết thúc/thu hồi, host chờ shutdown, không QThread.terminate hoặc orphan process.
  Resource failure giữ phần hợp lệ; fallback/model đổi phải hiện tên thực tế, không âm thầm giảm chất lượng.
- Engine thiếu: báo tên, mở đúng Library/Setup hiện có, cho quay lại/retry hoặc nhập tay có provenance.
  Không tự cài trong job; chỉ reuse setup sau khi harden watchdog nếu cần tích hợp trực tiếp.
- Nguồn/attachment là dữ liệu không tin cậy: strict bounded JSON (2 MiB hiện có), schema/version,
  duplicate key/NaN/unknown field/path traversal/symlink checks; giới hạn depth/count/text/attachment
  phải chốt ở audit. Không eval, thực thi nội dung hay coi prompt injection trong video là lệnh.
- Không gửi media/frames/brief ra ngoài, không log secret/URL credential; log ID/hash/trạng thái
  và thời gian thay nội dung nhạy cảm, giữ dữ liệu dưới project root và có thao tác dọn minh bạch.

### Scope C — Contract local, brief và claim registry

- Python API/session file, không endpoint/DB/service mới. Operation dự kiến:
  validate/import, start/cancel/resume, revise/confirm evidence, bind facts, draft/review, map.
  Mỗi mutation nhận expected revision/hash; conflict trả stale với snapshot hiện hành, không ghi đè.
- Registry: claim ID/text/type (định lượng, tính năng, chứng thực, so sánh, khác), brief field,
  script line IDs, evidence refs, proof attachment ID/type/hash, người cung cấp và declaration status.
  Attachment types: tài liệu nội bộ, chứng nhận, bảng thông số, URL/tài liệu khác; allowlist parser
  theo loại, không chạy macro/script hoặc tự mở URL. `trusted?` mặc định unknown;
  human-supplied không là verified, hash chỉ bảo đảm đúng bytes đã tham chiếu.
- Form bắt người dùng kê claim theo dòng, kể cả xác nhận danh sách rỗng; giải thích máy có thể bỏ sót.
  OCR/transcript chỉ chứng minh nguồn có chữ đó, không chứng minh fact của thương hiệu mới.
- Reuse deterministic generator/brief/storyboard; cấu trúc hook/body/CTA là gợi ý cần sửa,
  không là kết luận hiểu toàn bộ video. Không bịa proof, thông số, role hoặc claim còn thiếu.
- Review hash bao gồm projection evidence + registry/attachment manifest + brief + script;
  envelope bổ sung phải bind vào approval version mới, không nhét unknown fields vào v1.
  Thay evidence/claim/proof/brief/script phải review lại; thay mapping/assets/template làm preflight/preview stale.
- Lexical scan phải chạy trên toàn bộ text trích xuất có sẵn (kể cả unreviewed/noisy),
  đồng thời đánh dấu độ tin cậy; chỉ gate grounding mới đòi reviewed projection.
  Không cho né so nguồn bằng cách không chọn review record chứa câu đã sao chép;
  OCR/ASR chưa đọc được thì báo coverage gap, không kết luận không sao chép.
- Claim registry phải ghi rõ mỗi attachment chứng minh phạm vi nào; không gắn toàn
  bộ tài liệu làm proof cho mọi claim hoặc lấy claim video nguồn sang brand mới.
- Lexical hiện có: 8 từ liên tiếp block, 3 từ cảnh báo; nhãn “trùng chữ tham khảo”,
  không “an toàn bản quyền/đúng sự thật”. Cụm ngắn phổ thông dễ false positive;
  pilot ghi false positive/negative riêng, không chỉnh threshold cho xanh hoặc auto SAFE bằng AI.

### Scope D — Wizard 6 bước native Qt

Brief UI: người làm nội dung/BA ít kỹ thuật; việc chính chọn nguồn, sửa evidence, review/map;
ngôn ngữ Việt, dark theme cùng app, mật độ cân bằng. Tham chiếu nội bộ: Studio flow,
review table và Library preview; dùng PySide6/tokens/icon hiện có, không web UI hoặc thư viện mới.

| Bước | Người dùng thao tác | Điều kiện tiến tiếp / lỗi tại chỗ |
| --- | --- | --- |
| 1. Nguồn và quyền | Chọn mp4 local, xem size/thời lượng, khai phạm vi quyền | Valid source/hash; thiếu khai báo chỉ lưu nháp, không handoff |
| 2. Trích nội dung | Chọn engine có sẵn, chạy/dừng/tiếp tục | ASR/OCR riêng, progress thực; missing/partial chỉ rõ phần thiếu |
| 3. Sửa bằng chứng | Video/audio đồng bộ timestamp, seek/loop đoạn, hai tab lời nói/chữ hình | Original cạnh corrected, diff/undo; giữ sửa tay khi rerun; xác nhận đúng revision |
| 4. Brief và căn cứ | Điền thương hiệu/mục tiêu/facts, gắn proof refs | Fact/claim chưa có căn cứ hiện rõ, không tự tạo chứng nhận |
| 5. Kịch bản và rà | Xem/sửa từng dòng/role/time/ref, khai claim, xem lỗi/cảnh báo, reviewer/note | Review exact hash; lỗi block giữ đường quay lại đúng record/dòng |
| 6. Template và xem thử | Chọn template/assets, map dòng→slot, preflight/render, xem/nghe rồi xác nhận | Mapping đủ, không overflow; preview/export theo gate Studio, không tự xuất |

- Bước 3: mỗi record thay đổi phải xác nhận riêng hoặc batch với danh sách ID/revision,
  diff và phạm vi cụ thể hiện ra, người dùng chủ động xác nhận đã đối chiếu; không checkbox mặc định.
  Phạm vi bắt buộc là records được viện dẫn + records đã sửa; mọi source phải có evidence dùng được
  theo review hiện tại. Không ép xem hết video nếu BA chưa chốt chính sách chính xác;
  phần chưa rà vẫn unreviewed, không tuyên bố đã rà toàn bộ hay bỏ record để né lexical check.
- JSON nằm trong drawer “Nâng cao”, không mở mặc định; import cũng phải qua validation,
  không chấp nhận reviewer flags tự khai như bằng chứng hành động UI.
- Không fit: chỉ rõ slot/dòng/char/time; cho đổi template, mapping hoặc sửa draft.
  Adapter giữ nguyên văn/mọi dòng đúng một lần; nếu có thao tác tóm tắt tự động sau này,
  chỉ sinh NEW DRAFT, hiển thị diff, hash mới và review lại; tuyệt đối không truncate.
- Mỗi bước thiết kế đủ empty/loading/partial/error/unsupported/no permission và stale;
  không dùng số 0 cho unknown. Back/save/reopen không mất sửa; focus dẫn tới lỗi.
- Wording tập trung trong copy module, mọi câu mới `[ĐỀ XUẤT — chờ BA duyệt]`;
  nói chuyện gì xảy ra/cách sửa, không đẩy stack trace ra UI.
- Tokens màu/chữ/spacing/radius hiện có; bàn phím, focus, accessible label, tương phản AA,
  dấu tiếng Việt, resize/scroll và DPI 100/150/200%; không chỉ dùng màu báo trạng thái.
- Prompt cho mockup: “Dùng Qt/tokens Studio, dựng 6 bước ở bảng trên với dữ liệu dài/ngắn,
  thiếu engine/partial/stale; giữ ASR/OCR riêng và diff; không badge verified/SAFE; dùng copy key”.
  BA duyệt clickable mockup và toàn bộ trạng thái trước VG7.4 code UI; không tạo mockup trong phiên này.

### Scope E — Kiểm chứng và nghiệm thu

- Unit: strict parsing, source hash, revision/projection, review provenance, claim/proof refs,
  cache invalidation, late worker result, partial snapshot, state→button/wording.
- Integration dùng file/engine thật: source→ASR/OCR→sửa→review→adapter→Studio;
  cancel/timeout/OOM/disk-full/missing engine/reopen-resume không mất correction hoặc nhận stale.
  Mocks kiểm orchestration/state; mock model không phải bằng chứng ASR/OCR accuracy.
- Regression: VG6 gates, cả ba template, copied text split across lines, unknown/empty/noisy,
  timestamp sai, tamper/stale, source injection, root escape, overflow và preview invalidation.
  Chạy focused trước, adjacent/full sau integration; ghi command/environment/result/skip thật.
- Windows frozen gate trên **exact candidate mới** có toàn wizard và orchestration:
  source commit + manifest diff nếu chưa commit, artifact SHA-256/build/run ID, Windows/hardware,
  engine/model/version/options. Clean + upgrade (giữ project cũ/correction), ba template gốc,
  positive có ASR/OCR thật và valid negative độc lập (media sai, thiếu engine, stale, overflow).
- Native interaction phải có người thao tác ở DPI 100/150/200: chọn file, sửa record, batch confirm,
  seek/audio playback nghe được, back/reopen/cancel/close, map/preview/export; tự động offscreen
  không thay human UAT. BA/người làm nội dung chạy ba case: đủ dữ liệu; noisy cần sửa;
  thiếu/copy/overflow bị chặn rồi sửa đúng. Ghi người chạy, input hash, bước, expected/actual và lỗi.

## Pilot — đề xuất cần BA chốt, chưa đo

- Đề xuất 24 clip có quyền dùng: 6 tiếng người rõ, 6 tiếng người nhiễu/giọng khác/chồng lời,
  6 OCR tiếng Việt (dấu nhỏ, chuyển động, chữ chớp), 6 thiếu tiếng/thiếu chữ/ASR–OCR mâu thuẫn.
  Thêm 4 fixture synthetic kiểm biên riêng, không gộp thành accuracy tiếng người.
- Lưu license/consent và media hash; ground truth do người độc lập chép/đánh mốc/gán role,
  người thứ hai xử lý bất đồng; không lấy output engine làm đáp án.
- Báo WER cho speech, CER cho OCR (công bố normalization), coverage/missing và role accuracy
  riêng; role có thể N/A khi chưa có ground truth. Không gộp thành “hiểu video %”.
- Báo lexical false positive/negative với mẫu copy và cụm phổ thông; thời gian sửa của người,
  median/p95 extraction/end-to-end/resume và peak RAM/VRAM/disk theo CPU/GPU/RAM/OS/model.
- Gate số **đề xuất, BA phải ký trước pilot**: speech rõ WER ≤20%, OCR rõ CER ≤15%,
  role accuracy ≥85% trên mẫu đủ nhãn; nhóm nhiễu báo riêng, không loại khỏi báo cáo.
  Đề xuất 0 stale approval/auto-reviewed/mất correction, 100% negative gate chặn đúng;
  latency chỉ chốt ngân sách sau baseline phần cứng, không bịa thời gian/ROI chưa đo.
  Mẫu nhỏ chỉ là pilot, không tuyên bố thống kê thị trường; fail phải sửa/giới hạn scope và chạy lại.
- Trước pilot chốt phân tầng ngôn ngữ/nội dung, micro/macro và denominator kể cả
  record thiếu; báo missing/failure, không chỉ mẫu nhận dạng thành công. Các ngưỡng
  đề xuất không là mặc định release hoặc chứng nhận accuracy thị trường.

## Stages, dependencies và file dự kiến

| Stage | Deliverable / dependency | Điều kiện thoát quan sát được |
| --- | --- | --- |
| VG7.0 audit/mockup | Chốt limits, state/schema, token/copy, checklist UAT; main audit, BA mockup approval | Gap/file refs xác nhận, BA ký policy review/pilot/wording |
| VG7.1 source/extraction | Sau 7.0; local orchestration/cache/worker lifecycle | Engine thật ra raw ASR/OCR, cancel/resume/missing không giả complete |
| VG7.2 correction | Sau 7.1; versioned editor/provenance | Sửa/rerun/reopen giữ original/correction, explicit confirm, stale bị chặn |
| VG7.3 claim/draft | Sau 7.2; registry + generator/review projection | Claim/proof thiếu rõ ràng; thay bất kỳ căn cứ phải review hash mới |
| VG7.4 mapping/UI | Sau 7.3 và BA duyệt mockup; wizard nối Studio | 6 bước dùng không cần JSON; lossless/overflow/preview gates giữ nguyên |
| VG7.5 Windows/pilot UAT | Sau 7.4; frozen exact candidate + corpus có phép | Báo kết quả thật từng gate, BA UAT ký; thiếu proof giữ chưa nghiệm thu |

Tái dùng/chỉ sửa phần gap khi implementation: `autodub/{flow_blueprint,transcribe_tool,
script_evidence,script_review,script_generator,script_storyboard,script_template_adapter}.py`,
`autodub/media/text_regions.py`, `autodub_gui/{script_review_panel,template_studio_page,
script_review_copy,template_studio_copy}.py`; `autodub.spec` cho frozen imports nếu cần.
Dùng config/watchdog/setup/library hiện có; không sửa toàn engine hoặc settings ngoài gap xác nhận.
File mới dự kiến: `autodub/guided_script_session.py`, `autodub/guided_script_jobs.py`,
`autodub_gui/guided_script_wizard.py`, `autodub_gui/guided_script_copy.py`, tests tương ứng
và fixture manifest có license. Tên/module cuối cùng main audit để tránh chức năng trùng.
Docs implementation/evidence sau này do main cập nhật đúng phạm vi; phiên này không đổi index/log.

## Execution checkpoint — 04/12/2026

- Session nền có original/corrections/history, explicit revision/hash confirmation,
  safe atomic snapshots và merge attempts không ghi đè sửa tay. Main focused101pass
  cùng evidence/review; technical archive limits ghi trong module, chưa productionUX.
- Source jobs rights-before-IO, MP4copy/hash/probe và partial journal. Default không
  gọi ASR/OCR wrapper chưa đủ offline/cancel/raw guarantee; adapter trusted explicit.
- GuidedWhisperASR local_files_only CPUint8 qua venv con, verified model inventory,
  raw protocol/timeouts/cancel. Main ASR/jobs/session **62passed**,8.48s.
- Actual project speech fixture chạy qua jobs+adapter: **extracted8records**,0confirmed,
  output `/tmp/voidmix-vg7-asr-verified-jk4r0mat`. Không modeldownload/provider.
  Raw cuối53s vượt source52.79s: giữ raw journal nguyên, session projection cắt giao
  tối đa0.5s ở cuối với options engine timestamps và quality=noisy; không coi timestamp
  là chính xác hoặc auto-reviewed. Vượt lớn vẫn failclosed. Policy cần BAreview.
- Mockup6screen local đã click Chromium rights gate/simextract/correction/confirm/
  edit invalidation/navigation, zero pageerrors; [entry](mockups/guided-script/index.html).
  Worker mockup lỗi sau ghi files, main syntax/browser kiểm; không claim worker pass.
- **Chưa OCR thật, chưa chunkresume, chưa Windows adapter pipe compatibility**,
  chưa nativewizard production/BAapproval/humanUAT/pilot24clip/fullregressionVG7.
  Không commit/push/deploy hoặc gọi paidAI trong checkpoint này.

## Execution checkpoint — adapters/resume/native (04/12/2026)

- User duyệt baseline mockup6bước và pilot paidAI tối đa100000VND, chỉ ownedfixture;
  chưa gọi vì chưa xác minh provider/pricing/costmeter. Không cần dùng budget để
  thay actuallocal engine tests hoặc tự coi factual/rightsverified.
- OCR local adapter RapidOCR raw text/bbox/confidence, emptysample/timestamp policy,
  no download/cloud. Main realOCRfixture +adaptertransportcache **106pass**;
  fixture DejaVu font thiếu được đổi bundledBarlow, không nới OCRassertion.
- Combined actual jobs trên projectowned video:8transcript+12OCR, extracted,
  0confirmed; `/tmp/voidmix-vg7-combined-s1y4p3k0`.
- ASR pipe transport portable bounded reader/Win32 polling thay selectorsanonymous
  pipe. Linux tests pass; actualWindows still pending.
- ASR chunkrunner actual ALACsample segmentation + cache complete/reuse/conflict.
  Probe decimal finalboundary từng blocked; policyv2 floorleft/ceilright max1sample
  ghi cacheidentity. Real source3chunks extracted rồi3reused/0inference lần2;
  `/tmp/voidmix-vg7-resume-real-91s0917k`. Contextloss remains explicit.
- Windowscache nativeWin32handles/lockancestors/reparse/finalpath backend implemented;
  mockedbranch tests pass, nativeWindowstest skipLinux. No claim nativeverified.
- Nativewizard6steps implemented and Studioentry integrated after userbaseline
  approval; review/correction/mapping uses existingcontracts, noJSONdefault.
  Focusedwizard/cache/ASR **108pass1Windows skip**; hostUI **50pass**.
- FullVG7 running; resources/modules/workers added PyInstaller. Nativewizard still
  lacks playbackseek/fullbrief-scriptdraftpersist/chunkresumeUI and OCRchunkresume;
  those are explicit remaining items, not completeUX or humanUAT.
- FullVG7 lượt đầu **3754passed/4failed/6skipped/2warnings**, exit1 (747.39s).
  Failures: dấu vết3catch exception wizard và UTF8 worker OCR/ASR; sửa source
  logger+stdout/stderrUTF8 trước print, giữ assertion. Focused **70passed/1OCRoptin
  skipped**, exit0 (7.84s). Full hậu4fix **3758passed/6skipped/2warnings**,
  exit0 (619.59s). Skip1Win32cache+3Windowsconsole,1OCRoptin+1localpreparation;
  không thay actualWindows hoặc humanUAT.
- GitHubprivatecredentialcache empty, no newWindowscandidateCI launched in this
  checkpoint; allVG6/VG7 working changes retained local, not commit/push/deploy.

## Local gap completion checkpoint

- Wizard đã nối ASRresume và OCRoriginal-frame resume qua background worker,
  source/session expectedhash/generation, giữcorrections và làmreview stale.
- Qt playback/audio/rowseek range theo timestamp; rights+privateacquisition rehash
  trước mởfile, lỗicodec giữ manualcorrection, play không confirmreview.
- Full draft5MiBversion/checksum atomicworker: brief/allvariants/editedlines/refs/
  claim/mappingchoices/notes/navigation/correctionhistory. Load clearsactive rights,
  confirmations/approval/liveStudio mapping; giữoriginaltext/history, không fakeapproval.
- Main focused **74passed**, exit0,12.14s. Worker draftprevious25pass không thay
  mainverification; playback tests fakeplayer kiểmcontrol, chưa evidence ngheNative.
- RealRapidOCRframe resume originalvideo: first3extracted, second3reused/0inference,
  `/tmp/voidmix-vg7-combined-s1y4p3k0/ocr-resume-{first,reuse}.json`.
  Khôngvideochunk/reencode hoặc suy sampledframe=continuouscoverage.
- Module draft/OCRresume thêmhiddenimports; fullpostintegration đang chạy.
- ChưaWindowscandidate/actualaudioDPIhumanUAT/corpus24clip; không paidcall/commit/
  push/deploy. Cầncredential sátWindowsCI, không cầnđể tiếp tụclocal.

## Resume/playback precision review checkpoint

Full local-completion **3793passed,6skipped,2warnings**, exit0 (500.29s), chưa
Windows/UAT. Independent static review vẫn phát hiện5khe hở: path-only playback
verification, late row callback, sessionchange chưa stopplayer, rerunlocal_ref
binding mismatch và sub-samplechunkorigin. Đang sửa hẹp và thêm explicitnegative
regression, không coi fulltestgreen là đảm bảo không lỗi. OCRsamplewindow1ms chỉ
là thời điểm khung, không continuousduration. Không hứa timestampASR chínhxácword
alignment từ engine khi chưa có groundtruth.

## Precision fixes checkpoint

- Playback mỗi play/seek hash lại ngoàiUI; callback binds generation/session/source/
  stable recordID/requesttoken, latestselection wins. Reset player/source/interval
  khi rights/source/session/load/resume/stop đổi; không chỉ cache path.
- Rerun cùng bytes giữ acquisitiongốc theo session.local_ref; newattemptjournal vẫn
  archive, không làm draft/resume mất binding. Parentchanged outcomes blocked.
- Chunk policyv3 snap sharedinterior integer samples, finalceil<=onesample;
  descriptor actualsampleleft/right/rate/sourceorigin và oldcacheinvalidated.
  Không overlap/gap giữa adjacentchunks do làm tròn độc lập; timestampASR vẫn
  modelestimate, không claim wordalignment truth.
- Main precisionfocused **115passed/1Win32skip**, exit0,17.99s. Fullpostprecision
  **3805passed,6skipped,2warnings**, exit0,573.86s. Tests source/timing/state không
  thay audiblenativeWindowsUAT; skipWin32cache/3Windowsconsole/OCRoptin/preparation.
- Chưacommit/push/CI; khi fulllocalgreen cần cachecredential nạp sátpush.

## Acceptance checklist và rollback

- [ ] Người không chuyên hoàn tất 6 bước, hiểu unknown/reviewed/rights declaration qua UAT.
- [ ] Engine thật chuẩn bị evidence; correction/history sống qua cancel/resume/rerun/reopen.
- [ ] Không record tự reviewed; confirmation có phạm vi/revision/reviewer rõ, stale luôn chặn.
- [ ] Claim/proof/lexical labels không hứa factual/legal verification; không auto SAFE.
- [ ] Không cắt dòng để fit; mọi thay draft review lại; preview/export giữ gate riêng.
- [ ] Windows exact candidate, DPI/audio/manual UAT và pilot có artifacts/kết quả thật.
- [ ] Main audit và BA ký các gate; ready for review/export reviewed không là release approved.

Rollback additive: ngừng entry wizard, quay lại panel VG6/manual review với gates nguyên vẹn;
không mở v1 bằng cách bỏ trường v2 âm thầm. Giữ archive/source/assets/correction, backup trước
migration; phục hồi snapshot last-known-good đã kiểm hash. Khi handoff fail giữ Studio project cũ;
không downgrade approval, xóa dữ liệu hoặc vô hiệu safety để tạo output.

## Exclusions / blockers riêng

Paid provider, cloud analysis/production, SSL, account/billing, training/fine-tune, semantic fact
verification, legal clearance, tự narration alignment và auto publish không thuộc VG7.
Cloud/production/SSL là blocker riêng khi được giao sau, không phụ thuộc của luồng local offline.
Thiếu engine/model, license corpus, BA policy/mockup, máy Windows/audio hoặc reviewer thật
phải ghi blocked đúng gate, không thay bằng mock/fixture cũ để tuyên bố đạt.
Nếu về sau dùng web mockup preview: reuse đúng beta/API nếu cần, chỉ preview service cần thiết,
TTL tối đa 4 giờ có watchdog/lệnh dừng, giới hạn tài nguyên; kết thúc dừng và gỡ route.
Không bật preview/beta/deploy trong phiên lập kế hoạch này; không lịch cam kết hoặc ROI chưa đo.
