# QT — Quick Template Studio

- ID: QT; parent: Template Studio desktop local-first; ngày: 08/12/2026.
- Tác giả: Codex theo phạm vi user giao; trạng thái: PLAN + mockup đề xuất, chưa BA review.
- Trạng thái thực thi 08/12: QT1a/QT1b, QT2 artifact, QT3 lifecycle/native UI và QT4
  safety core đã code; main kiểm gộp 296 passed / 2 opt-in skipped. Ba polished-v2
  candidate đã tạo và deep verify độc lập đạt; gallery native ưu tiên bộ mới.
  User chưa hài lòng chất lượng thị giác bản cũ; chồng chữ/cắt chữ khi chuyển cảnh
  bản mới vẫn là giới hạn quan sát, chưa được human aesthetic approval.
  QT4a quote server foundation có 9 test main kiểm đạt nhưng execution unavailable;
  provider/capped billing/client quote+diff wiring còn thiếu. QT5 Windows/human UAT mở.
  Chi tiết lệnh và giới hạn tại `docs/TEST_LOG.md`.
  Quyền hiện tại của user là full plan → construction theo thứ tự chặng, không chỉ viết tài liệu.
- Media matrix tiếp theo xác nhận contain zoom cắt mép, SAR2:1 bị méo và AAC loud
  overshoot (6fail/6pass); đang sửa runtime, không hạ tiêu chí regression. Chuẩn bị
  thêm entry smoke quick dành cho bản đóng gói để không dùng nhầm smoke v1; chưa có
  bằng chứng chạy Windows hay quyền publish/paid AI từ bước này.
- Contrast follow-up hoàn tất: runtime chữ 64px với nền đệm tối theo từng khối,
  main 139 test đạt; ba contrast-v4 12s deep verify đạt, native gallery đã chọn bộ mới.
  Catalog regression 2 test đạt; human thẩm mỹ/Windows/UAT chưa nghiệm thu.
- Tiếp tục theo chốt của user: ưu tiên sửa chữ/chuyển cảnh → nhịp ba mẫu → media
  thực tế → thao tác sửa → Windows/UAT → AI; không mở rộng tính năng. Đang tách
  project headline/CTA khỏi scene motion, tạo candidate text-safe-v3 không ghi đè
  bản cũ; UI chỉnh giây/crop-preview đang làm. Chữ baked trong source không tự tách.
- User đồng ý bổ sung kiểm tra trong cùng phạm vi: crop/zoom giữ chủ thể gần mép và
  preview khớp output; nhịp đọc trên màn hình điện thoại, tránh black tail/giật;
  WAV onset/tail/mức âm và lỗi quá dài; mọi đổi media/thứ tự/chữ/thời lượng phải
  invalidate preview/review, save/reopen giữ chỉnh sửa. Đây là tiêu chí kiểm chứng,
  không phải kết quả đã đạt hoặc quyền mở thêm tính năng.
- Phạm vi planning-only của lượt khảo sát đã kết thúc. Code/test local theo các chặng được phép;
  không tự suy thành quyền production/deploy/restart, publish, đọc secret hoặc paid AI call.
- BA wording/mockup review và human Windows UAT chưa diễn ra; không bịa approval.

## Context và Audit Before Build

Đã đọc `CLAUDE.md`, định hướng hiện hành `docs/PLAN.md`, `docs/PLAN_TEMPLATE_STUDIO.md`,
Mini-Spec Playbook v2 tại `/home/coder/workspace/projects/hoc-tap-marcom/MINI_SPEC_PLAYBOOK.md`,
UI Resource Navigator và skill mockup/UI-UX. Chọn tham chiếu nội bộ: gallery hiện hành,
worker/export hiện hành và `autodub_gui/tokens.py`; không lấy UI/asset bên ngoài.

| Evidence thực đọc | Đúng cần giữ | Gap xác nhận |
|---|---|---|
| `templates/original/{product-focus,service-steps,announcement}.json`, `schemas/template.v1.json` | 3 mẫu nguyên bản, hash exact bytes, version cố định | Bố cục tĩnh, contain/cut; product chỉ 3 ảnh; text bắt buộc |
| `schemas/template-project.v1.json`, `autodub/template_studio.py` | Schema đóng, canonical compile/snapshot, đường dẫn tương đối, hash tài sản | Không hỗ trợ media list 1..N hoặc motion/optional text |
| `autodub/template_media.py` | Probe/decode thật, font/glyph metrics, budget, chặn video thiếu thời lượng | Chưa pan/zoom, dissolve/slide; validate_plan tái dựng đúng v1 |
| `storyboard_renderer.py:render_template_plan` | Adapter trong renderer hiện có; kiểm frame/canvas/fps/decode trước publish | Loop ảnh, overlay tĩnh, concat cut; không phải motion renderer |
| `autodub_gui/template_studio_page.py` | QThread sở hữu lifecycle; copy/hash, stale, review/export atomic | Gallery là sketch, form slot + brand riêng, tạo folder trước; `_declaration` ép non-AI |
| `tests/test_template_{studio,renderer,studio_page,studio_integration,packaging}.py` | Regression compiler/render/UI/packaging có sẵn | Chưa evidence cho quick motion hoặc real quick demo |

Input UAT của user: form-heavy, 3 layout tĩnh, không hiệu ứng; muốn chọn mẫu hoàn chỉnh,
thêm ảnh/video rồi tự dựng, chữ tùy chọn. Không có screenshot UAT đính kèm trong phiên
để trực tiếp kiểm pixel/Windows; main cần gắn screenshot/run/phiên bản thật vào QT0/QT4.
Tài liệu cũ có trạng thái lịch sử khác code: dùng code đọc được cho audit, không nhận
kết quả packaged v1 là evidence quick-mode mới.

## Goal

Người dùng chọn một mẫu hoàn chỉnh, thêm nhiều ảnh/video, tùy chọn chữ/nhận diện,
xem MP4 đúng kết quả rồi xuất local mà không tự chia slot hoặc dựng timeline.

## Constraints

1. Additive; giữ nguyên bytes 3 template v1, schema/compiler branch/hash/snapshot v1.
2. Một compiler quick wrapper và renderer hiện có; không engine song song; core không HTTP/DB mới. Optional AI QT4 có contract
   server additive riêng, không coi là endpoint đã tồn tại.
3. Không filter FFmpeg/script/URL/plugin tự do từ JSON; chỉ trusted profile versioned.
4. Không loop video ngầm, kéo giãn thời gian hay cắt voice ngầm; preview phải phản ánh crop/timing thật.
5. Khai quyền không phải xác minh pháp lý/SAFE. Ẩn form không được bỏ gate backend.
6. Ảnh AI có đường review/evidence riêng; không blanket ban bằng checkbox non-AI.
7. Không tải media/nhạc bên ngoài; demo dùng nguồn tự sở hữu hoặc tạo bằng công cụ nội bộ.
8. Không ship nhạc có bản quyền chưa được cấp phép; audio mặc định tắt, dùng file có quyền.
9. Không secrets/provider key trong project/log/mockup; không auto publish hay paid fallback.
10. UI Resource Navigator §6.5 yêu cầu người phụ trách duyệt wording nghiệp vụ;
    BA mockup review là mốc nghiệm thu UI đã chọn, không chặn core implementation.
    Windows/native human UAT là gate riêng, không thay bằng HTML hay số test tự động.

## Design Choice — một hướng duy nhất

### A. Domain model / contract

Thêm `voxdub.quick-project.v1` wrapper riêng, không ép vào `template-project.v1` bằng
text giả hoặc sửa mẫu cũ. Thêm `voxdub.quick-profile.v1` trusted catalog và
`voxdub.template-plan.v2` cho motion; v1 dispatcher giữ nguyên. Quick compile tạo v2
plan đóng → renderer hiện có dispatch theo version → preflight độc lập tái compile
và so canonical plan. Không để wrapper bypass validate_plan v1 hoặc nới v1 reader.

Wrapper chứa profile `{id,version,sha256}`, media ordered IDs, optional text/brand,
asset manifest/declarations/review refs, consent snapshot, timing/crop/audio choices;
snapshot thêm compiler/profile/renderer/quality/font versions + plan/hash/output manifest.
Unknown version/effect/field → lỗi trước render; asset root local không lưu absolute path.
Mọi stage lưu revision/hash; thay input làm stale preview và xóa human-review completion.

| Profile nguyên bản mới (label nội bộ) | Media | Mặc định | Motion trusted |
|---|---|---|---|
| product-clean | 1..8 ảnh/video | 4s/mục; contain | Ken Burns ảnh nhẹ + dissolve |
| service-rhythm | 1..8 ảnh/video | 3s/mục; contain | slide chuyển cảnh + title fade |
| announcement-story | 1..8 ảnh/video | 5s/mục; contain | fade mở/kết + dissolve |

N=8 là trần quick profile v1; 1 media vẫn hợp lệ, không nhân bản để lấp 3 slot.
Thứ tự bulk import được hiển thị và cho sửa bằng nút lên/xuống ngoài drag-drop.
Title ≤80, CTA ≤120 ký tự; null/missing/chuỗi trắng chuẩn hóa thành không có overlay.
Không chèn chữ demo vào video khách, không giữ hộp chữ trống; brand/logo/voice đều optional.
Có chữ: NFC, glyph/wrap/line bounds/safe-area thật; quá giới hạn báo sửa, không cắt âm thầm.

### B. Service / engine

- Reuse copy/hash/path checks, budget, probe/decode, font measurement, atomic snapshot,
  renderer/output verification; chia helper dùng chung chỉ khi bảo vệ regression v1.
- Effect allowlist đóng: `ken-burns`, `fade`, `dissolve`, `slide`, `title-fade`;
  `none`/`cut` là absence/default, không nhận expression hoặc tọa độ tùy ý.
- Profile pin easing/direction/amplitude/duration_frames; Ken Burns chỉ ảnh, deterministic
  từ index/profile/version (không random thời gian). Zoom tối đa 1.06; dịch trong vùng ảnh,
  contain giữ đủ ảnh trong viewport; cover là lựa chọn rõ, preview hiển thị vùng sẽ crop.
- Scale một lần về working size hữu hạn, output 1080×1920/30fps/yuv420p H.264;
  quality snapshot v1: CRF 20/preset medium, upscale tối đa 2×, cảnh báo nguồn nhỏ.
  Preview và export dùng cùng MP4 đã kiểm, không render export khác chất lượng âm thầm.
- Safe-area motion/text/logo ≥8% canvas; snapshot font thực dùng + SHA, glyph metric;
  không suy Segoe trên Linux giống Windows. Motion không kéo chữ ra ngoài safe-area.
- Timeline dùng integer frames. d_i là đóng góp mỗi mục: ảnh default*30;
  video min(default*30, floor(actual decoded duration*30)), không lặp video.
  Clip không đủ 1 frame bị từ chối; tổng tối đa 1800 frames; quá trần yêu cầu bớt/rút cảnh.
- Overlap o_i ≤min(12, floor(d_i/4), floor(d_(i+1)/4)) frames; clip i dài
  d_i+o_i (o_last=0), start kế tiếp = start_i+clip_i-o_i.
  T=Σclip_i−Σo_i=Σd_i EXACT. Video chỉ được overlap khi có source handles
  ≥clip_i frames; thiếu thì giảm o_i (có thể về 0/cut), không loop/freeze để bù.
  UI báo thời lượng đã thích ứng; explicit duration không khả thi thì yêu cầu sửa.
- Fade đầu/cuối nằm trong timeline; title fade không thêm frame. Kiểm decode/count
  mọi output đạt chính xác T, không chỉ tolerance duration hay metadata khai báo.
- Audio mặc định none; video gốc muted có nhãn. Đường bắt buộc bản đầu là WAV/PCM
  có quyền (voice hoặc nhạc tự sở hữu), reuse v1 reject-longer/pad-shorter + AAC 128k.
  QT1b phải render âm thanh nghe được và test waveform, không bỏ audio để đóng phase.
  Voice dài hơn T yêu cầu sửa; ngắn hơn pad silence, không time-stretch/cắt ngầm.
  Giữ audio nguồn MP4/mix nhiều track ngoài bản đầu: disabled với lý do, không quảng
  cáo như capability đã hỗ trợ. Không tự thêm nhạc/TTS.

### C. API contract (Python local, tên mới đề xuất)

`quick_template.compile_quick_project(project, asset_root)` → closed v2 plan;
`template_media.validate_quick_plan/preflight_quick` kiểm độc lập; dispatch additive
trong `render_template_plan`; result version mới có plan/output SHA, T, probe/font,
review-required. Không đổi result v1. Save/load quick snapshot riêng, không migrate ngầm.
Lỗi có code + media ID/field + cách sửa; rights/AI policy kiểm ở backend cả preview/export.

### D. UI surfaces / rights / lifecycle

3 bước: gallery → bulk media + headline/CTA/brand optional → MP4 preview & export.
Chọn mẫu trước; bấm đồng ý mới tạo project tạm và copy media; không ép chọn folder.
Consent ghi rõ copy local, dung lượng dự kiến, nơi lưu tạm, lưu/xóa khi đóng.
Thư mục tạm do app sở hữu; save-as atomically giữ manifest/hash, đóng cho lưu hoặc xóa;
không xóa source hay draft người khác. Worker copy/probe/hash/render ngoài main thread,
không terminate QThread; shutdown chờ hữu hạn, cleanup sau worker, disk-full phục hồi.

Checkbox rights: “Tôi có quyền dùng các tệp đã chọn để tạo và xuất video này, kể cả
hình ảnh người xuất hiện và âm thanh nếu có.” Chỉ áp batch IDs/hash đang hiển thị;
file thêm/thay đổi phải xác nhận lại. Lưu declaration theo từng asset, không tự bịa
owner/license/source từ một tick; thiếu thông tin policy bắt buộc → Advanced chỉ rõ mục.
Advanced có asset detail/provenance/AI origin/review evidence và JSON chỉ đọc để kiểm kỹ thuật;
JSON không phải luồng chính, không có raw filter editor. Không gọi declaration là legal SAFE.
Ảnh AI nhập ngoài: vẫn blocked trong bản quick đầu tiên; cần capability/review path
riêng có evidence trước khi hỗ trợ, không enabled chỉ bằng checkbox hoặc BA mockup approval.

Mọi màn có pending/loading/empty/partial/error/no-permission; preview thêm stale,
unsupported codec/Qt playback failure, missing rights/AI review, ready-for-review.
Chỉ MP4 render/probe/hash thật mới bật play/review/export; lỗi playback không nhận đã xem.
Mockup: 4 file gallery/media/preview/advanced; pending demo rõ, không video giả.

## QT0 — Mockup và contract (ước tính 1 ngày, chưa gate)

- Context/audit: baseline trên + screenshot UAT do main đối chiếu; goal: chốt luồng 3 bước.
- Scope/files: file plan này; `docs/mockups/quick-template/{index.html,app.js,design-system.css,
  DESIGN-ARCH.md,README.md,mockup.json,screens/*.html}`. Chưa source/schema thực thi.
- Test: static local links, manifest/screen correspondence, JS syntax; main kiểm browser,
  keyboard, 375/768/Windows scale; BA wording/crop/rights/AI policy review ghi người/ngày.
- Acceptance: 4 màn nhỏ clickable, không folder-first; text bỏ trống được; trạng thái
  pending real MP4; contract/timing/rights path được main review. Không assert BA reviewed.
- Exit: core QT1 được user hiện tại cho phép; BA mockup review là điều kiện QT3 UI.

## QT1 — Compiler + versioned motion renderer (tách QT1a/QT1b bên dưới)

- Context/goal: reuse engine hiện có để render quick v2 đúng frames, giữ v1 bất biến.
- Files đề xuất: `autodub/quick_template.py`, `schemas/quick-project.v1.json`,
  `schemas/quick-profile.v1.json`, `schemas/template-plan.v2.json`, `templates/quick/*.json`,
  `autodub/template_media.py`, `storyboard_renderer.py`; không sửa templates/original/v1 schema.
- Tests đề xuất: `tests/test_quick_template.py`, `tests/test_quick_renderer.py`;
  chạy regression `test_template_studio.py`, `test_template_renderer.py`, integration/packaging.
- Unit: 1/8/9 media, absent/blank/Unicode text, unknown versions/filters, deterministic hash,
  source-short/VFR/frame rounding, overlap algebra, handles/cut fallback, contain/cover.
- Integration: FFmpeg thật mọi effect, mixed image/video, exact T/fps/canvas/decode,
  audio policy, font/quality snapshot, timeout/disk-full/hash tamper/path/TOCTOU.
- Acceptance: đếm frame EXACT kể cả 1-frame/odd lengths; motion chứng minh bằng frame samples;
  golden canonical v1 plan/snapshot + exact template SHA không đổi; v1 suite pass.
- Live verification: fixture tự tạo local; ghi run/tool versions/probe/hash, không claim Windows.

## QT2 — Ba demo MP4 thật (ước tính 1 ngày, sau QT1)

- Goal: chọn mẫu dựa trên kết quả motion thật, không sketch gắn nút play giả.
- Files đề xuất: `scripts/render_quick_template_demos.py`, `templates/quick/demos/`
  (source/generated fixtures + MP4 + thumbnail + manifest), `tests/test_quick_demos.py`.
- Nguồn tự vẽ/tạo hình học bằng code nội bộ, video source tự render, WAV âm nhạc/voice nghe được
  tự tạo hoặc tự sở hữu có evidence; silence không phải audio completion; không tải stock/nhạc/logo khách hoặc provider-generated asset.
- Test: render cả 3 profile qua QT1, full decode/count T, output/source SHA, provenance,
  sample frames thể hiện effect; thumbnail đúng output. Chỉ sau đó status `demo_ready`.
- Acceptance: 3 MP4 phát được có nhãn “Demo tự tạo — không phải kết quả khách hàng”;
  manifest pin renderer/profile/source/version. Thiếu MP4 giữ placeholder awaiting-real-MP4.

## QT3 — Native quick mode, bulk defaults, Advanced (ước tính 2–3 ngày)

- Context/goal: sau BA mockup review và QT1/QT2; người mới hoàn tất không tự chia slot.
- Files đề xuất: `autodub_gui/template_studio_page.py`, `template_studio_copy.py`,
  `autodub_gui/quick_template_panel.py`; colors lấy `autodub_gui/tokens.py` hiện có.
- Tests: `tests/test_quick_template_page.py` + `test_template_studio_page.py`,
  `test_template_studio_integration.py`, `test_template_packaging.py` (PyInstaller resource audit).
- Unit/integration: select-first, consent/temp copy, reorder/remove/replace/8 cap, blank text,
  per-asset rights scope, AI pending, stale/revision races, hash export, no-clobber,
  save/reopen/close/discard, source unchanged, worker/shutdown/Qt failure/disk error.
- Acceptance: 3 bước native, demo MP4 thật; JSON chỉ Advanced; no-rights/stale/review-missing
  export blocked cả backend; old projects mở/export qua v1, không tự chuyển quick.
- Live: main dùng Windows QtMultimedia, bàn phím/DPI; chưa human UAT không gọi release-ready.

## QT4 — Optional AI (tách QT4a/QT4b; Windows UAT chuyển QT5 bên dưới)

- Goal: nghiệm thu quick local độc lập AI; optional AI chỉ bật khi có path/evidence thật.
- Files dự kiến: `autodub/quick_template_ai.py`, `autodub_gui/quick_template_panel.py`,
  reuse `autodub/script_review.py`, `script_evidence.py`, `story_image.py` sau audit adapter;
  `tests/test_quick_template_ai.py`, `docs/TEST_LOG.md`, `docs/ARCH.md`, `docs/FEATURES.md`.
- Không có ngân sách paid pilot được cấp ở lượt này; 100.000 VND trong bản cũ không
  phải consent chi tiền. Chưa cấu hình provider/pricing → unavailable,
  không fake AI, không call, không dự báo giá bịa. Không cần AI để pass core quick UAT.
- AI text/order/crop: opt-in từng loại, patch revision/hash + diff, accept/reject từng mục; không tự điền
  claim sản phẩm/owner/license. AI image giữ provenance/review evidence riêng, không tick bypass.
- Test: offline/no provider/price unknown/quota/error không mất draft, no-paid-fallback,
  optional blank fields không trigger AI; nếu bật thật cần explicit consent/cost cap/audit thật.
- Windows UAT: clean + upgrade packaged, fonts có dấu/DPI 100–200%, Qt playback/audio,
  Unicode/long paths/read-only/disk-full/cancel-close; 3 profile × ảnh/video/mixed × chữ trống/có.
- Acceptance: main ghi screenshots + MP4/probe/hash + version/run + người dùng nghiệm thu;
  export exact reviewed bytes, source không đổi; AI chỉ ghi đạt cho đường đã chạy thật.

## Resources, risks, rollback và báo cáo

- Reuse Python/PySide6/Pillow/FFmpeg/ffprobe và font đã bundle; không install/framework mới.
  Giữ budget hiện có 240s tổng/90s stage, source ≤256MiB/tệp, ảnh ≤24MP; batch ≤8 media,
  cộng logo/voice tối đa 10 assets trong schema mới, không nới maxProperties v1.
- QT1 đo peak RAM/time/disk trên fixture 8 media trước enable; dự trù disk copy + intermediates
  + output, thiếu disk thì chặn trước copy/render. Không hứa SLA khi chưa đo Windows.
- Risks: FFmpeg xfade/timebase/quality/scale jitter; font metric khác Windows; codec/VFR/audio;
  TOCTOU hash→read, hardlink/replace/symlink; temp cleanup/crash; AI policy chưa approved.
  Rehash private copies sát render/export, snapshot handle policy; lỗi thì fail closed.
- Rollback: tắt entry quick/catalog mới, giữ reader/snapshot quick để không mất dự án;
  v1 không bị rewrite. Không rollback bằng xóa tài sản/source/draft hoặc hạ gate quyền.
- Mỗi stage báo: Summary, Audit, Design Choice, Changed Files, New API/State, Tests thật,
  Live Verification, Remaining Limits theo Playbook. Không nhận planned test là pass.
- Evidence hiện có: audit code/schema/test tĩnh; mockup cũ là mô phỏng. Thư mục
  `docs/mockups/quick-template/screens/` rỗng, chưa có quick mockup file. Còn thiếu:
  screenshot UAT trực tiếp, BA review, renderer motion, 3 demo MP4, native quick UI,
  packaged Windows/human UAT, provider/pricing/AI path được duyệt.

## Audit bổ sung 08/12 — sự thật và phân loại gap

Các tham chiếu dưới là source hiện tại, không phải chứng nhận đã chạy:

| Gap | Evidence file:symbol | Kết luận / hành động |
|---|---|---|
| Domain/contract | `autodub/template_studio.py:validate_project,compile_project,load_snapshot`; `schemas/template-project.v1.json` | v1 required text, assets ≤8, whole-second timeline; không sửa v1 để nhét quick. `_validate` chỉ hỗ trợ closed subset, `oneOf` hiện so const; schema quick không được dùng union/null/$ref rồi tưởng evaluator đã validate. Dùng absent field cho text optional, mở rộng validator riêng có test nếu cần. |
| State/evidence | `autodub/template_media.py:validate_plan,preflight` | Recompile canonical v1 và private-copy/hash đã có. Backend hiện chặn MỌI `ai_origin`, không chỉ checkbox UI; không thể enable AI media bằng cách giấu checkbox. Giữ block đó cho v1 và quick đầu tiên. |
| Media/timing | `autodub/template_media.py:probe,duration,preflight` | MP4/H264, ≤4096 mỗi chiều, ≤120fps, PCM/WAV; duration metadata chưa đủ chứng minh VFR handles. Quick cần actual decoded frame timestamps → CFR30 count có budget, lưu probe evidence có hash, không tin metadata caller. |
| Renderer/audio | `storyboard_renderer.py:render_template_plan` | Static contain/overlay, concat cut; voice mux `apad`, AAC128k, output full decode + frame count + audio duration. Chưa motion/xfade/crop. Existing audio tests `tests/test_template_renderer.py:test_actual_video_voice_padding_not_shortest` dùng constant PCM; không chứng minh nhạc/voice nghe được hay chất lượng. |
| UI/lifecycle | `autodub_gui/template_studio_page.py:import_asset,export_preview,_declaration,_changed,_rendered,shutdown` | Copy/hash, stale, atomic export và Qt worker lifecycle có sẵn; gallery sketch; source/owner/license + non-AI là bắt buộc. New quick backend không tự điền declaration hoặc review. |
| Evidence review | `autodub/script_review.py:build_review,approve_review,validate_approval`; `autodub/script_evidence.py:validate_evidence`; `autodub/script_template_adapter.py:adapt_reviewed_script` | Reuse hash/review/evidence semantics; adapter v1 đòi map mọi text slot, không dùng nguyên xi cho quick optional fields. Text có khẳng định mới phải có evidence và review; lexical check không xác minh sự thật. |
| Provider/cost | `autodub/saas_client.py:assist_day_du,_assist_goi,is_configured`; `autodub/story_image.py:kiem_anh,sinh_mot_anh` | Có gateway client thật, actual `creditCharged`, generation và review là hai khoản riêng; image generation không thay text/order/crop suggestion. Không gọi các hàm này trong audit. |
| Provider capability | `control_server/src/routes/ai.js` `/assist`; `control_server/src/prompts/assist.js`; `control_server/src/services/ai-gateway.service.js:callWithFallback` | Task allowlist đóng + server prompt/schema + provider roles/fallback đã có; chưa task quick suggestion. Không gửi task tùy tiện vào existing endpoint hay gọi provider trực tiếp desktop. |
| Pricing/permission | `control_server/src/routes/config.js` `/app`; `control_server/src/services/assist-billing.service.js` | Config exposes segment/cloud pricing, không quick suggestion quote. Precheck/charge/replay là nền tái dùng, không tự đồng nghĩa consent hay cap. Không đọc DB/key/env để đoán provider/giá đang bật. |
| Packaging | `autodub.spec` datas/hiddenimports; `tests/test_template_packaging.py`; `tests/test_packaged_template_smoke.py` | Bundle chỉ templates/original, chưa quick catalog/demo/new modules. Static test không thay clean/upgrade/native Qt/audio Windows. |
| UX/observability | `docs/mockups/template-studio/{README.md,screens/*.html}`; `docs/mockups/guided-script/README.md`; `docs/mockups/quick-template/` | Mockup cũ mô phỏng, không sample rendered gallery; quick thư mục rỗng. Chưa có novice human UAT measurements. |

Không audit lại dub/ASR/billing chung/deploy; đọc gateway/billing chỉ ở ranh giới optional AI.
Không mở `.env`, credentials hoặc request mạng. Team env hiện là `mk`, tracking không bắt buộc;
không có mã task được user giao, không thực hiện MCP production write.

## Scope A–E tổng hợp và dependency map

- **A — Domain:** quick-project/profile/plan/snapshot version riêng; media ordered ID,
  probe hash, timing frames, crop, optional text, bounded WAV track, declarations,
  revision và review-bound hashes. Không migration DB, không đổi nghĩa enum v1.
- **B — Service:** bounded inspect → deterministic assign/compile → revalidate/private
  copy → renderer dispatch v2 → decode/output proof → review → exact-byte export.
  Audio là supported WAV path bắt buộc; suggestions là optional adapter riêng.
- **C — API:** core là Python local API dưới đây; không HTTP mới cho local quick.
  Optional AI mới cần server task + quote contract ở QT4a; chưa existing capability.
- **D — UI:** gallery video thật → drag/drop hoặc file picker → auto scenes + optional
  headline/CTA → preview/edit/review/export. Required: ≥1 media, quyền/provenance thật,
  xác nhận review output; không bắt title/CTA/brand/folder hoặc AI. Advanced chứa timing,
  crop, WAV, quyền từng asset, evidence, technical JSON read-only.
- **E — Tests:** unit contracts; real FFmpeg media/output integration; v1 regression;
  static bundle + packaged Windows clean/upgrade; human novice UAT độc lập số tests.

Dependency thực thi: QT0 audit/contract (plan này) → QT1a → QT1b → QT2 → QT3 → QT5.
QT0 mockup/wording review chạy song song core; review UI trước nghiệm thu QT3.
QT4a → QT4b optional AI có thể sau QT3, không chặn local release/UAT. QT5 đo riêng
core không AI và optional AI nếu thật sự available; không gộp hai kết quả.

| Phase có giới hạn | Files chính xác dự kiến và dependency | Exit observable |
|---|---|---|
| QT1a (brief bên dưới, 1–2 ngày) | `autodub/quick_template.py`, `autodub/quick_template_media.py`, `schemas/quick-project.v1.json`, `schemas/quick-profile.v1.json`, `schemas/template-plan.v2.json`, `templates/quick/product-clean.json`, `tests/test_quick_template.py` | Compile/probe deterministic một profile, không renderer/UI/provider mới; lỗi guardrail có field/asset ID. |
| QT1b (2–3 ngày) | Sau QT1a: `storyboard_renderer.py`, `autodub/quick_template_media.py`, `autodub/quick_template.py`, `templates/quick/{service-rhythm,announcement-story}.json`, `tests/test_quick_renderer.py` | Ba profiles render effect thật + WAV thật; v1 dispatch giữ nguyên; exact frames và audio evidence. |
| QT2 (1–2 ngày) | Sau QT1b: `scripts/render_quick_template_demos.py`, `templates/quick/demos/{manifest.json,product-clean.mp4,service-rhythm.mp4,announcement-story.mp4,product-clean.jpg,service-rhythm.jpg,announcement-story.jpg,sources/}`, `tests/test_quick_demos.py` | Ba reference MP4 có motion/audio, provenance và hashes; manifest gắn reference frames/quality review. |
| QT0 UI docs (song song core) | `docs/mockups/quick-template/{index.html,app.js,design-system.css,DESIGN-ARCH.md,README.md,mockup.json,screens/gallery.html,screens/media.html,screens/preview.html,screens/advanced.html}` | Native flow proposal clickable, demo pending đến QT2; không claim approved. |
| QT3 (2–3 ngày) | `autodub_gui/quick_template_panel.py`, `autodub_gui/template_studio_page.py`, `autodub_gui/template_studio_copy.py`, `autodub/quick_template.py` (save/load snapshot), `schemas/quick-snapshot.v1.json`, `autodub.spec`, `tests/test_quick_template_page.py`, `tests/test_template_packaging.py`, `tests/test_packaged_template_smoke.py` | Real gallery/player/edit, copy/rights lifecycle, source unchanged, old navigation preserved; bundle có quick assets/modules. |
| QT4a (optional, 1–2 ngày) | `control_server/src/prompts/assist.js`, `control_server/src/routes/ai.js`, `control_server/src/services/assist-billing.service.js`, `control_server/src/services/quick-suggestion-quote.service.js` (mới), `control_server/tests/quick-suggestions.test.js`, `autodub/saas_client.py` | Offline contract tests quote/cap/task/schema/idempotency; không deploy/config/paid call trong phase code. |
| QT4b (optional, 1–2 ngày) | Sau QT4a: `autodub/quick_template_ai.py`, `autodub_gui/quick_template_panel.py`, `autodub_gui/template_studio_copy.py`, `tests/test_quick_template_ai.py` | Text/order/crop suggestions + review diff + truthful unavailable/error/cost; real provider pilot chưa chạy thì ghi chưa verified. |
| QT5 (lịch người thật riêng) | `tests/test_quick_demos.py`, `tests/test_packaged_template_smoke.py`, `docs/QUICK_TEMPLATE_UAT.md`, `docs/TEST_LOG.md`, `docs/ARCH.md`, `docs/FEATURES.md`, `docs/API.md` nếu QT4 contract đổi | Windows candidate evidence + novice sessions với số đo raw/anonymized; không invent acceptance. |

Mỗi phase là mini-spec hẹp của epic QT, dùng chung Context/Constraints/ONE Design Choice;
trước khi code đối chiếu gap và ghi delta vào mini-spec phase, không mở rộng sang subsystem khác.
Ước tính là engineering effort, không phải cam kết lịch BA/human availability.

## QT1a — first implementation brief (tên báo cáo ngắn: QT1)

**Goal:** compiler nhận 1..8 media đã kiểm, tự phân cảnh product-clean với text optional,
trả closed plan v2 có timing/crop/audio policy xác định, không đụng contract v1.
Không render MP4 hoặc tuyên bố hoàn tất motion/audio tại QT1a.

**Interfaces đề xuất cần implement đúng shape:**

```python
# autodub/quick_template_media.py
inspect_quick_assets(project, *, asset_root, ffmpeg_path='ffmpeg',
                     ffprobe_path='ffprobe', total_timeout_s=240,
                     stage_timeout_s=90) -> dict
# {schema_version: 'voxdub.quick-media-evidence.v1', project_sha256,
#  assets: {id: {sha256, kind, width, height, usable_frames_30,
#                audio_samples, sample_rate, probe}}, tool_versions}
# Images: usable_frames_30 absent; video: decoded CFR30 count, no invented duration.
# WAV: samples/rate mandatory. Private copy/hash under budget; no caller metadata trust.

# autodub/quick_template.py
compile_quick_project(project, *, asset_root, media_evidence) -> dict
# strict quick schemas + on-disk SHA check + evidence matches input hashes;
# profile must be checked-in/pinned. Returns voxdub.template-plan.v2.
validate_quick_plan(plan, project, *, asset_root, media_evidence) -> dict
# independent recompile and canonical equality; execution QT1b RE-PROBES assets,
# so forged caller evidence can never authorize render/export.
```

Project shape (closed, not a v1 project): `schema_version`, `revision` nonnegative int,
`profile {id,version,sha256}`, `media` ordered unique IDs (1..8), `assets` map ≤10,
`text` object with absent `headline`/`cta` allowed (normalize blank → absent), `brand`
using existing IDs/defaults, `edits` map by media ID, `audio {mode:'none'|'wav',asset?}`.
Each edit: optional `duration_frames` int 1..1800, `trim_in_frames` nonnegative int,
`fit:'contain'|'cover'`, `focal_x/focal_y` normalized finite [0,1] for cover only.
No raw FFmpeg filters, executable URLs, absolute paths, random assignment or auto-claims.
Declarations keep v1 required source/owner/license/consent/ai_origin; user-supplied,
not fabricated. Rights false, AI-origin, or missing declaration blocks ready-to-render.
Snapshot/review fields belong to later render/snapshot contract, not compile approval.

Plan: project/profile/compiler/evidence hashes, revision, fixed canvas 1080×1920@30,
ordered scenes `{media_asset,start_frame,duration_frames,source_in_frame,
source_frames,overlap_out_frames,fit,focal_x?,focal_y?,motion,text}`, `total_frames`,
assets, brand, audio policy, required capabilities, `media_evidence` hash;
no absolute paths/secrets and no reviewed/exported boolean supplied by caller.
Use integer-frame overlap algebra already specified above; explicit durations require
source handles, otherwise reduce overlap before refusing duration, never loop/freeze.
Auto durations use decoded available frames minus trim-in. No zero-frame scenes.
WAV longer than T blocks; shorter pad is declared in plan, actual AAC proof is QT1b.
NFC/glyph/wrap check via existing font helper for nonblank text only; no fake blank text.

**Boundaries:** only the seven code/schema/profile/test paths in QT1a row; no change to
`template_studio.py`, v1 schemas, original JSON, renderer, Qt, packaging or server.
Reuse audited helpers without changing their behavior. If helper semantics prevent
this boundary, stop at exact incompatibility and amend mini-spec, no silent v1 widening.

**Verification commands for implementation (not run by this planning pass):**

```bash
PYTHONDONTWRITEBYTECODE=1 pytest -q tests/test_quick_template.py tests/test_template_studio.py
```

New tests cover one/eight/nine media, mixed inputs with real inspect fixtures, one-frame
video/trim/VFR, blank/Unicode/overflow, explicit too-long duration, overlap handles,
WAV short/exact/long, unknown fields/version/effect, NaN/bool-as-int, path/symlink/hash
change, forged evidence at execution boundary, missing rights/AI-origin fail closed,
reordered IDs deterministically changing plan hash. Unit compile tests may use clearly
labeled synthetic evidence; media inspection tests use real FFmpeg decode, not fake probes.
Baseline original bytes hashed before/after. Exit: observed canonical equality on repeat,
input-dependent hashes, expected error paths, v1 suite pass; no “render/audio done” claim.
Rollback QT1a: remove unreferenced new modules/catalog/schema/test, preserve user drafts;
no runtime entry changed, no migration or original template rollback needed.

## Optional AI — text, order AND crop, real provider and consent boundary

AI is optional advice, not a prerequisite to compile, review or export. Keep all
manual controls. No image generation in first suggestion scope. Input by default is
user text, media IDs/durations/dimensions and selected evidence references. Crop
recommendation from pixels needs separately consented bounded thumbnails; without
images, return metadata-based suggestion labeled as such, never pretend visual analysis.

Local suggestion contract: `suggest_quick_changes(project, request, consent)` returns
`{base_revision,base_project_sha256,suggestions,usage_status,creditCharged?}` or typed
unavailable/cost_unknown/cancelled/error. Each suggestion has stable ID, kind, reason,
evidence_refs and closed patch:

- Text: only headline/CTA before/after, no new unsupported factual claim; keep review
  pending until evidence reviewed. Empty text stays empty until explicitly accepted.
- Order: before/after permutation of exact media IDs, no dropped/duplicated/replaced asset.
- Crop: before/after contain/cover + normalized focal point per media ID, show original
  alongside proposed crop with bounds; reject face/product clipping in human review.

Accept selected items only after user reviews diff; no auto-apply on generation.
`apply_quick_suggestions(..., accepted_ids, expected_revision)` is atomic, validates
patches and recompiles, marks preview/review stale. Reject-all leaves original bytes
unchanged. New edit during request makes response stale; accept disabled, retry opt-in.
Text changes do not alter asset provenance; crop/order do not imply rights/AI approval.
Reuse script-review hashes/evidence concepts, not v1 slot adapter with invented text.

QT4a proposed HTTP addition (not existing/active): authenticated
`POST /v1/ai/quick-suggestion-quotes` with `{kinds,input_sha256,media_count,image_count}`
returns `{quoteId,task,priceVox,maxChargeVox,expiresAt,input_sha256}` from server config.
Extend existing `/v1/ai/assist` closed task with `quick_template_suggestions`, exact
structured input/output schemas, quoteId + consent ID + idempotent jobId. Quote bound
to device/user/input/kinds/thumbnails; expiry/price change/cap violation requires a new
quote and consent before invoking provider. Server reserve/precheck must prevent charge
above accepted cap; no direct desktop key/provider integration. Reuse gateway provider
roles and fallback ONLY within accepted cap/data scope; disable task if cap enforcement
cannot be proven. Quote route never returns provider secrets/internal token costs.

Client uses `saas_client.is_configured()` and full `assist_day_du` response so actual
`creditCharged` is retained. UI before request states exact upload scope, Vox price/cap,
expiry, local workflow remains free of provider calls; no VND conversion without an
actual rate source. Unknown/missing price displays “Chưa có giá — chưa gửi yêu cầu”,
no request. Decline/cancel before send → zero calls. Cancellation after send may already
incur cost: report pending/actual status honestly, never promise refund. No silent paid
retry; timeout retry uses same job ID and billing replay, reconcile before new consent.
Actual successful cached response may charge zero; unknown is never displayed as zero.
Provider unavailable/quota/schema errors preserve draft; no dummy suggestion success.

This audit verifies source reuse only. Active providers, exact prices, balances and paid
quality are unknown. No configuration or pilot authorized here; future paid pilot needs
concrete quote/consent. Optional AI acceptance must record actual path/provider-service
version and charge receipt after a real consented run; offline tests prove boundaries,
not provider quality. New AI-origin media remains blocked until separately implemented
reviewed-media capability; text/order/crop alone must not weaken the existing block.

## Reference outputs, polish and output tests (QT1b/QT2)

All three profiles must have their own playable reference MP4, poster, matching
source project and source rights manifest. Product-clean: gentle image motion and
soft dissolve, uncluttered optional title/CTA. Service-rhythm: deliberate slide cadence,
readable title fade and timed self-created audio cues. Announcement-story: opening/end
fade and clear announcement hierarchy with short self-owned music/voice. Keep profile
amplitude/easing/timing pinned, not per-render random effects. Reference output is a
reviewable artifact, not a marketing screenshot or CSS animation.

Use locally generated asymmetric grids, labeled subject regions, video motion markers
and audible PCM WAV (multi-note motif or self-recorded speech with rights). Avoid uniform
color fixtures for motion proof. Motion tests compare tracked region positions at start,
middle/end and transition boundary frames; image difference alone cannot distinguish
intended motion from codec noise. Check no black flashes/repeated frozen tail/missing
last frame; sample profile-specific easing/crop bounds and text safe area. Decode every
MP4 and count exact T, H264/yuv420p/1080×1920/30fps; test contain portrait/landscape,
cover extreme ratios, mixed VFR, 1 and 8 media and explicit timing errors.

Audio tests decode AAC to PCM, verify finite nonzero RMS in intended audible windows,
matching motif/frequency or correlation to source, no clipping (peak below full scale),
no unintended extra track, start alignment within one video frame plus codec delay,
expected silent padded tail only, duration within .05s. Silence-only/DC fixture is not
proof of supported audio. Test short/exact/too-long WAV, malformed/unsupported codec,
missing file/hash tamper and none mode producing no stream. Test audio and transitions
in the same render, not isolated mux only. Human listen through native Qt and exported
MP4 is mandatory before audio-quality acceptance; waveform tests alone are insufficient.

Manifest pins output/source/profile/compiler/font/tool versions and hashes, frame
sample timestamps, audio analysis, generation command, rights and reference-review
status. Bit-exact MP4 comparisons across FFmpeg builds are not required; bind accepted
reference bytes per build and use structural/perceptual tolerances documented with
actual measured results. Human reviewer checks Vietnamese accents, title legibility,
visual rhythm, crop subject retention and audio comfort on all three profiles. Until
that review, call them candidates, not polished/approved outputs.

## UI resource navigator brief and handoff

Brief: Windows PySide6 desktop, novice marketing users; top tasks choose a reference,
import own media, review/edit/export. Vietnamese dark UI, balanced density, tokens from
`autodub_gui/tokens.py` (BG_APP/BG_PANEL/TEXT_PRIMARY/PRIMARY/BORDER_DEFAULT, existing
spacing/radius/font scale). Three internal references: Template Studio gallery for
navigation, guided-script diff for explicit review, existing native Qt player for actual
playback. No external resources fetched or licensing assumptions made this pass.
Reuse Qt widgets/icons/font assets; no web component libraries, new font or animation
runtime. UI animation only small focus/progress cues, not distraction from video.

Gallery cards show actual reference poster/duration/audio badge/play control; absent
demo explicitly unavailable. Media screen supports OS drop + accessible picker, ordered
cards and keyboard move up/down, optional text. Show actionable per-item error, actual
computed duration, source muted badge. Advanced edits duration/trim/contain/cover focal
point/WAV/declarations; preview selected scene still comes from same compiled output.
Edit returns to media with state retained; any change invalidates review/export until
new actual MP4. Save/reopen uses versioned quick snapshot with compiler/hash validation;
never restores “viewed” from user-authored JSON. Keyboard tab/focus/labels, 4.5:1 text
contrast, Vietnamese text at smallest size, 100–200% Windows DPI and narrow window
checks required. Web mockup 375/768/1280 checks are layout proposals, not a claim that
the desktop app supports a mobile platform. Reduced-motion preference affects UI;
video motion has explicit preview and template choice rather than silently changing
reviewed output. Error/partial/stale/no-rights/unconfigured/cost-unknown states must
include recovery. New wording remains `[ĐỀ XUẤT — chờ duyệt]` in copy module/docs until
business-owner review; coding core does not require fabricated BA acceptance.

Build prompt for QT0 UI docs: “Dựng bốn màn nhỏ theo gallery → media → preview + Advanced,
dùng token và nhịp 4px hiện có. Không folder-first, chữ tùy chọn, drop/picker + reorder
bằng bàn phím. Demo chưa render phải ghi đang thiếu; không giả play/render/export/AI.
Thiết kế đủ empty/loading/partial/error/stale/no-rights/cost-unknown, diff text/order/crop,
focus và DPI. Không lấy asset/framework ngoài; mọi wording mới là đề xuất chờ duyệt.”

## Human novice UAT protocol — acceptance by behavior (QT5)

Current status: **not run**; no participant count, timings or approval is claimed.
Recruit at least five real first-time/non-editor users (not implementers), with consent
for session notes/screen recording and anonymized IDs. Record candidate SHA, Windows,
DPI, hardware, codec/tools, template/version/output hashes. Give a one-sentence goal,
not a walkthrough. Facilitator records help, does not silently guide. Dry-run by an
engineer is setup validation, not novice UAT. Run core first with AI disabled.

Prepare rights-cleared kit: 4 photos including landscape subject near edge, 2 H264 MP4
(one shorter than profile default), audible PCM WAV shorter than timeline, long WAV
negative case; optional headline/CTA in Vietnamese. Predeclare fixtures as test-owned,
but participant must perform app rights confirmation. No customer data/provider spend.

| Script given to participant | Observe without coaching | Completion evidence |
|---|---|---|
| U1 “Xem các video mẫu, chọn kiểu phù hợp và tạo video từ ba ảnh; không cần chữ.” | Time to first actual demo play, selection, import/drop, required fields encountered, unnecessary Advanced opens | Reviewed and exported MP4, blank overlays absent, source unchanged. |
| U2 “Thay một ảnh bằng clip, đưa clip lên đầu; xem trước rồi sửa khung hình để giữ đủ sản phẩm.” | Discover reorder/crop; automatic short-video duration explanation; edit/backtracking; stale comprehension | Correct order + crop visible in rerender; review reset after edit; no video loop/freeze. |
| U3 “Thêm tiêu đề và tệp âm thanh này rồi xuất bản mới.” | Find optional fields/WAV, hear playback, interpret too-long WAV error and choose valid file | Audible reviewed/exported MP4; no trimming; user identifies source muted vs added WAV. |
| U4 “Đóng, mở lại bản nháp, đổi mẫu và hoàn tất video.” | Save/discard confusion, recoverability, gallery distinction | Draft media/text retained as designed; new plan re-rendered/reviewed, original sources unchanged. |
| U5 optional only when real AI ready: “Xin gợi ý chữ, thứ tự và khung hình; chỉ giữ phần bạn muốn.” | Read price/data notice, decline then request with consent, inspect all three diffs, reject at least one | No call on decline; receipt/actual charge; only accepted changes; stale suggestion blocked. Offline fixture demonstration is not live AI UAT. |

Measure per participant/task: start/end timestamps; UI actions (click/drop/keystroke
submission, not typed characters); steps to first valid preview/export; stalls ≥10s
without progress; backtracks; validation errors; help interventions; abandoned/completed;
active interaction time separate from copy/render wait. Record reason and screen at each
stall, expected vs actual output, post-task ease rating 1–5 and user explanation of what
was exported/cost incurred. Count OS destination selection separately so metrics compare
like-for-like. Raw evidence CSV columns: participant_id,candidate,task,start,end,
actions,active_seconds,wait_seconds,stalls,backtracks,errors,help,completed,output_sha,note.

Predeclared criteria (targets, not measured facts): at least 4/5 complete U1 unassisted
within 5 minutes active time, median ≤8 meaningful actions to first valid preview
(excluding typing and OS chooser actions); at least 4/5 complete U2/U3 unassisted within
8 minutes active time each; no participant unknowingly exports stale/unreviewed output,
loses source media or is charged without consent. Median ≤1 stall ≥10s per core task;
any recurring stall at same control for ≥2 participants triggers a UI fix and fresh
novice retest. At least 4/5 can explain audio choice and rights confirmation without
claiming legal safety. Every profile must appear in ≥2 participant sessions (rotate
U1–U3 assignments). Report per-profile failures instead of hiding them in aggregate.
U4 requires all drafts recover or explicit discard honored without source deletion.
AI U5 is separately pending if unavailable; if enabled, all participants must understand
quote vs actual charge and rejection before send must produce zero calls. Do not pass
AI with canned success or declare core failed solely because optional AI is disabled.

Retain anonymized observation sheet, consent reference, screenshots/recording references,
MP4/probe/hash and defect list in `docs/QUICK_TEMPLATE_UAT.md` (no private recordings in
git). Report actual numerator/denominator, medians/ranges and who signed acceptance.
If fewer than five novices available, record partial evidence and leave human gate open;
automated pass counts cannot substitute. Human release/BA acceptance is a record by the
actual responsible person, not generated by the implementation agent.

## Test execution, success and rollback gates

Planning pass: static source/contract audit and plan checks only; no app/test/renderer/
Windows/provider execution, installation or deployment. Existing suite descriptions in
this file are requirements to run during implementation, never results of this audit.

Implementation verification ladder:

1. QT1a command above + exact original template hashes, record failures/skips/tool versions.
2. QT1b/QT2: `pytest -q tests/test_quick_template.py tests/test_quick_renderer.py tests/test_quick_demos.py tests/test_template_studio.py tests/test_template_renderer.py`.
3. QT3: add `tests/test_quick_template_page.py tests/test_template_studio_page.py tests/test_template_studio_integration.py tests/test_template_packaging.py`; Qt offscreen proves logic only. Update `autodub.spec` datas for quick and hiddenimports, exercise existing packaged smoke for v1 and quick. No Node build needed for local-only phases.
4. QT4: Python suggestion tests + `cd control_server && npm test` with existing supported test environment (no install this task); quote/billing tests mock provider boundary only and exercise real route/state rules. If prerequisites unavailable, report blocked test, never fabricate pass.
5. Windows package clean/upgrade/negative paths using existing packaging scripts and candidate workflow when separately run; no publish/tag/deploy implied. Native Qt demo+preview+audible playback, full decode, DPI, Unicode paths, permissions, disk-full, cancellation/close/reopen and exact exported output hash.
6. Human UAT protocol above; update TEST_LOG with exact commands/results and defects; docs ARCH/FEATURES/API only for contracts actually implemented. No DB migration for core; QT4 quote storage/expiry indexes must be specified/tested before any server rollout, not run against production here.

Observable full outcome: three distinct real reference videos play in gallery; users
import 1..8 media and get deterministic scenes/duration without slot editing; optional
text can remain absent; timing/crop/WAV edits affect actual reviewed MP4; output samples
show planned motion, audible supported WAV and no visual/audio defects; exact reviewed
bytes export; all old templates/projects/rights/evidence gates behave as before. Local
workflow works with AI unconfigured. Optional AI, when enabled, covers text/order/crop
with diff, input binding and enforced price consent. Native novice criteria are met
with real records. None of these full outcomes is claimed achieved by this plan edit.

Rollback by phase: QT1a new files are unreferenced; QT1b disable v2 dispatch/catalog entry
while retaining v1 path and saved quick documents; QT2 disable demo card if hash/manifest
invalid; QT3 hide quick entry and retain saved draft recovery/read support (do not erase
media); QT4 disable only suggestion task/client action, keep manual workflow and billing
receipts. Never delete original media/volumes, rewrite v1 projects, relax review gates or
silently open v2 with v1. Rollback validation: v1 regression + open/export known v1,
quick drafts remain intact with explicit unsupported-version notice. Deployment rollback
is outside this planning task and requires the actual operating target/configuration.

### Quick snapshot/lifecycle contract (QT3 dependency)

`save_quick_snapshot(project, path, *, asset_root, media_evidence)` and
`load_quick_snapshot(path, *, asset_root)` in `autodub/quick_template.py` use
`voxdub.quick-snapshot.v1`: project, compiled plan, canonical hashes, compiler/profile
versions, stage=compiled. Load re-inspects media and recompiles; unsupported versions
return actionable error and preserve bytes. Render receipts are separate revision-bound
records with output hash/tool/font evidence, never persisted as human acceptance. Worker
Qt completion includes revision + project hash; stale completion discarded. Closing
while copy/render asks cancel/wait, honors bounded shutdown and only cleans app-owned
temp after worker exit; crash recovery offers restore/discard without source deletion.
