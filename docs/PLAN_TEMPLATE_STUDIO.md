# TS — Template Studio: mẫu nguyên bản theo công việc

- ID: TS; parent phase: desktop local-first, sau stabilization/I0-SB-FF.
- Ngày: 03/12/2026; tác giả: Codex, theo yêu cầu lập kế hoạch.
- Trạng thái: user chấp thuận baseline T0 và giao T1 ngày 03/12/2026; T1 code/focused tests đã có, full regression đang chạy. Chưa triển khai T2 renderer hoặc UI production.

## Context

- Đã đọc `CLAUDE.md`, phần định hướng hiện hành của `docs/PLAN.md`, Playbook v2 tại
  `/home/coder/workspace/projects/hoc-tap-marcom/MINI_SPEC_PLAYBOOK.md` và
  `/home/coder/.claude/skills/ui-ux-resource-navigator/SKILL.md`.
- Khuyến nghị xây mẫu theo công việc: người dùng thay ảnh/video, chữ, giọng và logo để
  tạo nội dung nhất quán. Không đầu tư trình biên tập tổng quát cạnh tranh CapCut.
- Giá trị cần kiểm chứng: giảm số quyết định thủ công và giúp tái dùng nhận diện;
  chưa có số liệu chứng minh tiết kiệm thời gian, tăng doanh thu hoặc ROI.
- Baseline được ghi trong `docs/TEST_LOG.md:29` và
  `docs/MINI-SPEC_I0_Storyboard_FFmpeg_Sandbox.md:4`: `a0923fb`, run `46857240040`,
  packaged Windows clean/upgrade/negative pass. Đây là evidence có sẵn, không phải
  kiểm thử lại trong phiên này; GUI Windows tương tác và cloud chưa được xác minh.
- Các file tài liệu đang sửa sẵn được giữ nguyên. Phiên này chỉ audit tĩnh và viết file này.

## Goal

Người dùng hoàn thành một video từ mẫu nguyên bản bằng cách thay nội dung có giới hạn,
xem trước đúng đầu ra và lưu dự án để mở lại mà không phải tự dựng timeline.

## Constraints

1. Local-first; không yêu cầu tài khoản, upload, paid AI, cloud hay mạng để hoàn thành MVP.
2. Compiler chỉ chuyển dữ liệu khai báo sang engine hiện có; không tạo render engine thứ hai.
3. Không clone UI, asset, wording, nhạc hay template CapCut; không nhập gói thực thi,
   script tùy ý, filter FFmpeg tùy ý, plugin hoặc marketplace.
4. Mọi capability chưa hỗ trợ phải chặn rõ trước render; không bỏ qua trường âm thầm.
5. Giữ gate nguồn tài sản, kiểm ảnh AI, nhãn và human review hiện có; không giả SAFE.
6. Không đổi schema/storyboard cũ ngầm; version không biết phải từ chối, migration tường minh.
7. Qt/PySide6, component và `autodub_gui/tokens.py` là nền UI; không thêm web stack.
8. Mockup phải được BA duyệt trước code UI/handoff; wording mới tập trung và chờ duyệt.
9. Không auto publish; xuất file local luôn cần người dùng xem và quyết định sử dụng.
10. Kế hoạch không cấp quyền implementation, chạy CI, deploy hoặc phát hành.

## Scope

### A. Domain model

- Ba layout nguyên bản, thiết kế nội bộ; MVP chỉ 9:16, 1080×1920, 30fps, cắt thẳng.

| ID đề xuất | Công việc/bố cục | Slot bắt buộc | Slot tùy chọn |
|---|---|---|---|
| product-focus | Giới thiệu sản phẩm; media giữa, tiêu đề trên, CTA dưới | 3 ảnh, tiêu đề, CTA | logo, voice |
| service-steps | Giải thích dịch vụ; số bước cố định, media phía trên, chữ phía dưới | 3 media ảnh/video, 3 mô tả ngắn | logo, voice |
| announcement | Thông báo; mở bằng tiêu đề, media chính, kết bằng CTA | 1 media ảnh/video, tiêu đề, CTA | logo, voice |

- Đây là template dùng ảnh/video đầu vào và xuất MP4; xuất ảnh tĩnh riêng để T5.
- `voxdub.template.v1`: `id`, `version`, `schema_version`, `layout_id`, canvas,
  `required_capabilities`, slots, scene bindings, timing policy, provenance.
- Slot có `id`, kind (image/video/text/logo/voice), required, số lượng, giới hạn;
  không cho người dùng tạo layer/scene hoặc tọa độ tùy ý trong MVP.
- Giới hạn đề xuất cần chốt T0: tối đa 8 scene, tổng 60s; tiêu đề 80 ký tự,
  CTA 120, mô tả 160; ảnh PNG/JPEG, logo PNG alpha, video MP4 H.264, voice WAV/PCM.
  Kiểm nội dung bằng probe/decode, không tin extension; tràn chữ phải báo sửa.
- Allowlist layout/font ID/transition/crop policy; màu chuẩn hóa; chỉ `contain` ở MVP.
  Crop theo điểm lấy nét, animation, font ngoài, URL và loại file khác bị chặn.
- Project `voxdub.template-project.v1`: template ID/version/hash, slot bindings,
  brand/voice snapshot, asset manifest, compiled board/hash, compiler/tool versions,
  stage status và output manifest; không dùng tham chiếu brand sống để render lại.
- Asset manifest: đường dẫn tương đối trong asset root, SHA256, loại, kích thước,
  duration/dimensions, nguồn/owner/license/consent do người dùng khai, nguồn AI và
  evidence kiểm duyệt nếu áp dụng. Khai quyền sử dụng không đồng nghĩa xác minh pháp lý.

### B. Service / Engine

- Validate → snapshot → compile → preflight → render preview → review → export local.
- Backend dùng chung cho GUI; không đặt validation chỉ ở widget.
- Tái dùng `render_storyboard`, timing validator, atomic JSON save; mở rộng engine này
  cho loop ảnh, vùng media cố định, text/logo và timing đúng hợp đồng sau T2.
- Tái dùng logic ảnh/chuyển cảnh của `product_video.py` khi phù hợp, giữ gate nguồn AI;
  không gọi nguyên nhánh SaaS như điều kiện để render local hoặc sao chép pipeline mới.
- Giọng MVP: file voice local đã có quyền sử dụng; voiceover text không tự biến thành TTS.
  Chọn giọng TTS local có sẵn chỉ mở sau audit adapter hiện hành tại T0, model đã cài và
  xác nhận consent; thiếu thì chặn lựa chọn đó, vẫn dùng file local hoặc không voice.
- Không tải model tự động, không chọn fallback paid/provider ngoài khi local lỗi.

### C. API contract

- Không thêm HTTP endpoint, DB hay migration server ở MVP.
- API Python đề xuất trong `autodub/template_studio.py`:
  `list_templates()`, `validate_project(project)`, `compile_project(project)`,
  `prepare_render(project, output)`; trả lỗi có code, slot ID, cách sửa; không chạy code từ JSON.
- Compiler trả storyboard schema được engine hỗ trợ cùng asset/snapshot manifest;
  field mới cần version tường minh và giữ reader v1. Unsupported phải lỗi trước tạo output.
- `resume` đọc snapshot đã lưu, kiểm lại hash tài sản/tool/capability, tái dùng stage
  hoàn tất khớp hash; đổi input làm stale stage phụ thuộc. Không lấy preview cũ làm kết quả mới.

### D. UI surfaces

- Brief: desktop Windows cho người làm marketing/shop; top 3 việc là chọn mẫu,
  thay nội dung, xem/xuất; tiếng Việt, theme/token hiện hành, mật độ cân bằng.
- Luồng: gallery → slot form → brand/voice → preview/review → export; có quay lại
  sửa và giữ draft; không thêm timeline nhiều track hoặc trình quản lý asset lớn.
- Gallery chỉ có 3 mẫu và thumbnail tự tạo; form hiển thị số slot thiếu, giới hạn chữ,
  crop contain và duration. Brand chọn local snapshot; logo/màu/font tách khỏi hồ sơ SaaS.
- Tham chiếu nội bộ: storyboard editor cho worker/lifecycle; brand profile cho form/token.
  Không tải nguồn UI/asset ngoài; giữ icon, font, khoảng cách/bo góc hiện có.
- Mỗi bước phải có empty/loading/error/missing/unsupported; quyền đọc file bị từ chối
  có hướng sửa. Preview cũ phải gắn stale; đang render khóa thay input và ngăn xuất.
- Empty: chọn mẫu/tài sản; missing: dẫn tới slot thiếu; unsupported: nêu capability bị chặn;
  error: nguyên nhân biết được + hành động thử lại; loading: stage thật, không phần trăm bịa.
- UI worker ngoài main thread, không terminate QThread; shutdown/cancel phải có hợp đồng
  hữu hạn trước khi thêm nút hủy. Kết quả preview luôn ghi cần người xem duyệt.
- Wording mới đặt `autodub_gui/template_studio_copy.py`, gắn `[ĐỀ XUẤT — chờ duyệt]`;
  BA duyệt nhãn/thông báo trong T0, không rải literal trong widget.
- Mockup đề xuất `docs/mockups/template-studio/` với từng màn và đầy đủ trạng thái;
  BA duyệt luồng, 3 layout, safe area, chữ tiếng Việt trước T3 và trước handoff.
- Kiểm bàn phím/focus/label, tương phản chữ 4.5:1, DPI Windows 100/150/200%, cửa sổ nhỏ;
  không áp checklist viewport web hay thêm browser runtime vào desktop.
- Prompt bàn giao UI: “Dựng luồng đã duyệt bằng Qt/components/tokens hiện có;
  đọc copy tập trung; thể hiện thiếu/không hỗ trợ/lỗi/tải; không timeline, không asset ngoài”.

### E. Tests

- Unit schema/compiler/provenance/resume; integration media thật; regression luồng cũ;
  packaged Windows clean/upgrade/negative và UAT tương tác. Chi tiết ở Test Plan.

## Audit Before Build

Phạm vi audit hẹp, dẫn chứng code hiện tại; không suy capability từ tên trường.

| File:line | Đã có | Gap và loại |
|---|---|---|
| `storyboard_renderer.py:20` | Resolve path, bắt asset ngoài root/thiếu | Data: voice có nhánh cho file ngoài root tại :113; cần manifest/root thống nhất cho Studio |
| `storyboard_renderer.py:50` | Timing hữu hạn, start/end hợp lệ | Timing: end được validate nhưng :100 chỉ dùng start + duration; chưa kiểm độ dài nguồn |
| `storyboard_renderer.py:98` | Scale contain + pad, encode từng scene, concat | Media: không loop ảnh, không crop fill/region layout; không bảo đảm ảnh giữ đủ duration |
| `storyboard_renderer.py:121` | Ghép voice file riêng | Timing: `-shortest` :127 có thể cắt hình; duration kết quả :135 chỉ cộng khai báo, không probe output |
| `autodub/script_storyboard.py:56` | Sinh scene có voiceover/on_screen_text | Vocabulary/capability: renderer không tiêu thụ chữ hay tự synthesize voice; chưa có slot/template compiler |
| `autodub/script_storyboard.py:29` | Script ngắn, cấu trúc cảnh | Nội dung hardcode Mắt Bão/domain ở :30/:68; không dùng làm nội dung mặc định cho mọi brand |
| `autodub/product_video.py:335` | Duration riêng mỗi ảnh, chuyển cảnh allowlist :363 | Có thể tái dùng; finite/probe và giới hạn input phải kiểm thêm cho contract mới |
| `autodub/product_video.py:437` | Loop ảnh 30fps; bù overlap :433 | Đã hỗ trợ slideshow; không kết luận cả hệ thống thiếu ảnh/timing |
| `autodub/product_video.py:454` | Contain/pad khung dọc | Không crop/region layout; drawtext :502 chỉ nhãn AI cố định, chưa text slot/logo |
| `autodub/product_video.py:187` | Kiểm hash/SAFE/nhãn trước xuất | Không bypass bằng user-image path :512; gate SaaS :121 không hợp làm prerequisite local Studio |
| `autodub/chi_dao_hinh_anh.py:25` | Chỉ transition được thực thi; :75 chặn chỉ đạo cũ | Không phải layout engine; :98 có fallback thương hiệu, không dùng fallback để giả hỗ trợ template |
| `autodub_gui/storyboard_editor.py:73` | Table JSON 7 cột, atomic save :142, worker :24 | UX: chưa gallery/slots/brand/logo; worker :34 không truyền voice_path dù có voiceover trong bảng |
| `autodub_gui/storyboard_editor.py:167` | Busy lock, chờ worker khi đóng :198 | Lifecycle: chưa cancel API, wait không có hạn; cần thiết kế hữu hạn cho Studio |
| `control_server/src/models/BrandProfile.js:22` | Hồ sơ nội dung, sanKhau :40, visualPreset :53 | Brand hiện có không phải bộ logo/màu/font local |
| `control_server/src/routes/brand-profiles.js:95` | Preset mã nhóm/catalog, soiPreset :126 | Không phải template render; giữ nguồn catalog duy nhất, không copy bảng mã |
| `control_server/src/routes/brand-scripts.js:891` | Nếp mặc định theo catalog hiện hành | Preset cũ bị bỏ; snapshot Studio cần chặn stale rõ thay vì suy tương thích |
| `autodub_gui/pages/brand_profile_page.py:10` | Hồ sơ server-only, form dùng tokens :84 | Local-first cần snapshot riêng; không tuyên bố hồ sơ SaaS đã offline |
| `autodub_gui/tokens.py:48` | Token chữ/trạng thái | Tái dùng; cần đo tương phản thật, chưa xác nhận AA |

Observability gap: chưa có manifest render/resume theo template trong các luồng đã audit;
không có evidence đo thời gian hoàn thành Template Studio. Không audit rộng cloud/control server.

## ONE Design Choice

Chọn **template JSON khai báo có version + compiler mỏng vào storyboard renderer hiện có**.
Layout được định nghĩa bằng primitive đóng (media rectangle, text box, logo box), engine
thực thi primitive; template không mang lệnh FFmpeg. `product_video.py` là nguồn tái dùng
logic ảnh và chuyển cảnh, không phải engine mới dành riêng cho từng mẫu.
Không chọn editor tổng quát vì vượt nhu cầu thay slot và làm tăng bề mặt cần kiểm chứng.

- Snapshot vào thư mục project local: `project.json`, `assets/`, `compiled/`, `renders/`;
  copy asset được chọn vào root, không quét thư mục ngoài; path traversal/symlink escape bị chặn.
- Layout cố định; chữ dùng font ID đóng và text file UTF-8 do engine tạo an toàn;
  escape dấu tiếng Việt, apostrophe, colon, newline; không nối input thành filter expression.
- Video start/end/duration kiểm bằng probe; cắt trong nguồn, không loop video ngầm.
  Ảnh loop đủ thời gian. Không voice thì dùng duration scene; có voice thì người dùng chọn
  fit-to-voice tường minh, phân bổ duration trước render; không speed/trim voice âm thầm.
- Text/logo có safe area, wrap và trần dòng theo từng box; không fit được thì chặn.
  Preview và export dùng cùng compiled hash/engine/font; preview giảm độ phân giải có nhãn.
- Persist atomic; ghi output tạm rồi probe trước promote thành output hoàn tất. Resume MVP
  theo stage compile/render, render dở chạy lại; không hứa resume từng frame.

## Rollout và dependencies

| Mốc | File dự kiến/reuse | Dependency và acceptance trước mốc sau |
|---|---|---|
| T0 — quyết định | `docs/mockups/template-studio/`, `schemas/template.v1.json`, 3 JSON trong `templates/original/` | BA duyệt mockup/layout/copy; chốt giới hạn schema, voice policy, provenance và capability matrix; schema mẫu không executable |
| T1 — compile | `autodub/template_studio.py`, schema/project reader, tests mới tương ứng | Sau T0; compile deterministic, snapshot/hash/reopen và reject unknown pass; capability chưa có vẫn blocked |
| T2 — media gaps | `storyboard_renderer.py`, reuse helper `autodub/product_video.py`; sửa adapter khi cần | Sau T1; loop ảnh, vùng media/text/logo, probe/timing/voice, timeout và tool provenance; cả 3 layout render thật đúng, không regression |
| T3 — UI | `autodub_gui/template_studio.py`, copy tập trung; reuse editor worker/components/tokens; điểm đăng ký trang xác định lúc build | Sau T0 được BA duyệt và T2; luồng gallery→slots→brand/voice→preview đầy đủ state, lưu/mở lại và export đúng hash |
| T4 — Windows + UAT | Tests packaged/GUI tương ứng, tài liệu evidence và hướng dẫn | Sau T3; clean/upgrade/negative dùng tool đóng gói; UAT tương tác thật, kiểm DPI/font/audio; BA ký acceptance trước bật mặc định |
| T5 — sau MVP | Mini-spec riêng cho variants/aspect ratio, batch, ảnh tĩnh | Chỉ sau evidence T4 và nhu cầu thật; mỗi variant cần capability/test/license riêng; không mặc định duyệt |

- Khi được giao implementation mới tách từng mốc thành mini-spec Playbook v2; không gộp
  thành một lần build lớn, không cam kết ngày/giờ chưa có estimate dựa trên phạm vi đã chốt.
- Pilot local opt-in, giữ storyboard editor cũ truy cập được; chỉ bật rộng sau T4.
- Đóng gói schema/template/font theo cơ chế tài nguyên hiện có được audit lúc triển khai;
  không giả rằng thêm file Python là bundle Windows tự có đủ dữ liệu.

## Test Plan

1. Unit: schema/version/unknown field; slot count/type/required; text overflow; NaN/Inf;
   allowlist; compiler deterministic; asset/brand/template đổi làm stale; atomic resume.
2. Negative: template chứa script/import/filter lạ; path traversal/symlink; extension giả;
   file thiếu/đổi bytes; logo lỗi/alpha; font thiếu; nguồn AI chưa duyệt; unknown capability.
   Tất cả phải fail closed, không output mang nhãn hoàn tất.
3. Integration local thật: ba mẫu với ảnh/video được sở hữu hoặc tự tạo; probe output,
   frame đầu/giữa/cuối kiểm text/logo/safe area và contain; chữ Việt có dấu/ký tự đặc biệt.
   Duration lệch tối đa 1 frame ở video track 30fps, audio không bị cắt; kiểm audio duration
   riêng với dung sai codec ghi rõ trong evidence, không dùng tổng khai báo thay probe.
4. Regression: storyboard v1 cũ, slideshow có/không transition, AI gate/hash/nhãn,
   chỉ đạo stale, local không tài khoản/mạng; không gọi dịch vụ trả phí.
5. Lifecycle: đóng app khi render, timeout/process lỗi, hết dung lượng, output trùng,
   resume sau crash; không orphan process, không xuất partial/stale như thành công.
6. Windows packaged: clean/upgrade/negative trên candidate mới; log hash FFmpeg/font,
   không tool host thay thế; mở project từ bản trước và giữ nguyên file người dùng.
7. UAT tương tác: BA dùng mỗi mẫu, thay toàn bộ slot, brand/voice, sửa lỗi, mở lại và xuất;
   keyboard/focus, DPI, tiếng Việt, trạng thái đầy đủ. Cloud không thuộc gate MVP.

## Success Criteria

- Cả 3 layout thay được mọi slot công bố, xem trước/xuất local đúng nội dung và snapshot;
  chưa implement capability nào thì mẫu phụ thuộc vẫn bị chặn, chưa tính đạt MVP.
- Không bản render sai chữ/logo, lệch thời lượng hay stale nào bị báo hoàn tất trong bộ ca T4.
- Đề xuất đo pilot: tỷ lệ hoàn thành có/không trợ giúp, số lỗi slot, thời gian từ chọn mẫu
  đến preview được chấp nhận, tỷ lệ reopen/resume đúng; ghi sample size/máy/media/median/p95.
  Chốt ngưỡng UX với BA ở T0, đo baseline thủ công cùng tác vụ; chưa có kết quả hay ROI.
- Evidence mỗi mốc ghi rõ pass/fail/chưa kiểm; baseline cũ không thay thế gate candidate mới.

## Rollback

- Nếu lỗi pilot: ngừng mở entry Studio theo cơ chế phát hành hiện có, quay về editor cũ;
  không thêm settings/flag trong phiên lập kế hoạch này. Giữ snapshot/assets/evidence nguyên vẹn.
- Renderer extension phải additive/versioned; rollback bản app không mở project version mới
  thì báo không tương thích, không tự downgrade hoặc ghi đè. Xuất bản sao v1 chỉ khi không mất dữ liệu.
- Không xóa output/template cache người dùng, không sửa hồ sơ brand server; phục hồi bản
  packaged đã kiểm chứng theo quy trình release riêng nếu sau này được phép phát hành.
