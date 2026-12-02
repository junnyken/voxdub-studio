# STAB-2026-12-02 — Ổn định desktop storyboard và chuỗi bằng chứng

- **Parent phase:** Stabilization; kế thừa H4 và I0, không mở rộng phát hành.
- **Author:** native Codex plan worker (CODER_USER=trieunt).
- **Date:** 2026-12-02.
- **Status:** Hoàn tất phần implementation và nghiệm thu local; Windows/cloud blocked có bằng chứng, chưa release-ready.
- **Grammar:** `/home/coder/workspace/projects/hoc-tap-marcom/MINI_SPEC_PLAYBOOK.md` v2.

## Context

Đã đọc `CLAUDE.md`, roadmap `docs/PLAN.md`, H4, I0 release gate, code editor/renderer/CLI, worker pattern, packaging và workflow hiện hành. Khi triển khai phải đối chiếu thêm `docs/PRD.md`, `docs/ARCH.md`, `docs/API.md`, `docs/TEST_LOG.md` và I0 packaged Windows verification trước khi thay contract.

Baseline **do main cung cấp ngày 02/12, không phải worker chạy lại**: backend 852 pass/1 skip; website 79 pass và build thành công; Python full suite bị chặn bởi thiếu libEGL và ffmpeg; 7 targeted pure tests pass. Release preparation script pass chỉ là kiểm tra chuẩn bị, chưa phải bằng chứng exe. Main đang xử lý cài môi trường local.

Bằng chứng remote **do main cung cấp**: app `/health` trả version 3.17.22, commit `d08aeb0fb4f3`, DB connected; HTTPS certificate của worker được tài liệu chỉ tới đã hết hạn; public GitHub release gần nhất v3.17.22 ngày 28/09, local `da35df0` ngày 14/11. Đây là chênh lệch cần xác minh target/provenance, không chứng minh worker process đã chết hoặc local đã được deploy. Lượt audit native Sol trước lỗi `codex_turn_failed`, không có independent findings để viện dẫn.

Giữ engine AI nặng trong venv con, cổng local/SaaS duy nhất `saas_client.is_configured()`, renderer dùng asset local được duyệt và kết quả `ready_for_review` cần người xem.

## Goal

Đảm bảo preview desktop phản ánh đúng chỉnh sửa hiện tại mà không treo GUI, với bằng chứng local tái lập được và các giới hạn Windows/cloud được báo đúng thực tế.

## Constraints

1. Worker này chỉ viết file kế hoạch và link ở đầu roadmap; không source implementation, test, install, network, deploy, commit, push hoặc worker con.
2. Main đã được giao implement sau plan; tiếp tục phần rõ phạm vi mà không xin duyệt lặp lại.
3. Không beta mới, không paid AI, không marketing/public release, không ghi production; main giữ mọi thao tác remote thay đổi và phải nằm trong quyền vận hành riêng.
4. Remote trong kế hoạch chỉ read-only, giới hạn health/TLS/metadata không secret; không dump env/config hoặc dữ liệu nghiệp vụ.
5. Không tắt TLS verification để gọi API hay biến certificate failure thành healthy; thiếu evidence ghi blocked/unverified.
6. Không thay schema/API/billing/state machine nếu không có gap đã xác nhận; không bypass asset-root hay human review.
7. Không gọi heavy AI engine trong GUI; không dựa vào console command có sẵn trên máy dev để tuyên bố packaged support.
8. Không sửa test để xanh, không giấu skip; giữ nguyên công việc đồng thời của main và lịch sử roadmap.
9. Local pass không đồng nghĩa Windows pass hoặc cloud healthy; không tag/publish release trong task này.

## Scope

### A. Domain model

Giữ `storyboard.v1` và wrapper `storyboard` hiện có; audit serialize/edit round-trip, tổng duration, trường clip rỗng và dữ liệu không hiển thị. Chỉ sửa mất/stale dữ liệu được chứng minh. Dùng snapshot đã validate của bảng cho một render; giữ lỗi lưu là lỗi chặn render. Không DB/migration mới.

### B. Service / Engine

Tái sử dụng `storyboard_renderer.render_storyboard()` trong QThread theo pattern hiện có, không gọi CLI `voxdub` từ GUI. Chụp/lưu dữ liệu trên GUI thread trước khi worker chạy; không đọc Qt widgets trong worker. Save trả kết quả rõ ràng: cancel/invalid/write failure không render file cũ. Worker chỉ phát success sau renderer thành công; chuyển ngoại lệ có log thành failure; giải phóng trạng thái busy ở mọi nhánh. Giữ reference tới worker đến khi finished, chặn render trùng và quản lý đóng trang/app an toàn. Nếu cần timeout/stop subprocess, audit cơ chế hiện có trước; không gọi terminate thread đang chạy.

### C. API contract

Không endpoint/payload mới. Main xác minh read-only target app/worker thực tế từ metadata triển khai không secret, đối chiếu URL workflow với target hiện hành, TLS chain/hostname/expiry và health/provenance. Health app có DB connected không chứng minh worker hoặc job path. Không sửa certificate, route, config, restart hoặc tạo job production trong bước này; trả findings và `needs_main_action` nếu cần quyền vận hành tiếp.

### D. UI surfaces

Chỉ editor hiện có: render luôn dùng chỉnh sửa vừa lưu; cancel/validation/save error dừng đúng; đang chạy hiển thị busy và khóa hành động có thể gây race, event loop vẫn đáp ứng. Done/error chỉ qua Qt signals; thông báo có output/lý do thật. Không dashboard mới.

### E. Tests

Regression local Python đầy đủ (kể cả GUI offscreen), backend, website test/build; targeted editor/renderer và render ffmpeg thật dùng asset tổng hợp local. Packaging audit và Windows artifact smoke tách riêng; read-only remote evidence là gate độc lập.

## Audit Before Build

| Evidence từ code hiện tại | Đánh giá / gap | Hành động giới hạn |
|---|---|---|
| `autodub_gui/storyboard_editor.py:102`–116 chỉ save khi `_path` trống | State: file đã mở render bản cũ | Save/validate mọi lần trước dispatch; lỗi phải chặn |
| `autodub_gui/storyboard_editor.py:114` gọi `subprocess.run` ngay slot clicked | GUI bị chặn đến khi lệnh kết thúc | QThread + signals; busy/lifecycle regression |
| `pyproject.toml:34` khai console script; `autodub.spec:136` Analysis entry là GUI | Packaging: console script source install không bảo đảm có trong onedir | Gọi renderer trực tiếp trong worker, audit inclusion module |
| `autodub_gui/storyboard_editor.py:63`–78 mutate payload; clip_end rỗng không xóa giá trị cũ ở 73–74 | Data: stale clip-end; cần test round-trip trước sửa | Test giá trị clear/invalid và giữ unknown fields; không invent semantics |
| `storyboard_renderer.py:19`, `:45`, `:72`, `:81`, `:93` | Đã có asset boundary, engine ffmpeg và human-review result; subprocess errors cần chuyển về GUI | Reuse engine; test thật duration/frames/output và failure |
| `autodub_gui/workers.py:129`, `:1391` | Đã có QThread/signals và giữ worker sống | Theo convention, audit shutdown owner trước wire |
| `scripts/cai_moi_truong_test.sh:18`, `tests/conftest.py:35`, `:49` | Đã có gói Qt/ffmpeg, offscreen, chặn env SaaS vô tình | Main hoàn tất baseline; không bỏ các rào test |
| `tests/test_storyboard_renderer.py:19` | Đã gọi ffmpeg thật nhưng chủ yếu assert status | Bổ sung probe/decoded frame và edited-input evidence |
| `scripts/verify_windows_release.sh:5`–11 | Compile/import/spec check, warning chưa làm fail | Audit warning; pass không phải artifact proof |
| `.github/workflows/release.yml:9`, `:39`, `:51` | Workflow có publish quyền ghi; build nhúng app URL; source dub không chứng minh exe | Không trigger release workflow trong task; chuẩn bị artifact-only verification |
| `.github/workflows/test.yml:325`, `:342`, `:447` | Có app/worker health URLs để đối chiếu; tài liệu có host lịch sử khác | Main xác nhận mapping thực tế read-only trước quyết định remote |

## Design Choice — một hướng được chọn

**Lưu snapshot hợp lệ trước, chạy cùng Python renderer bằng QThread, thu evidence theo từng gate.** Editor serialize bản đang nhìn thấy, lưu thành công rồi truyền đường dẫn và tham số bất biến cho worker; worker gọi renderer hiện có và phát Qt signals. Khóa thao tác đổi input khi chạy để file không bị sửa giữa lúc renderer đọc. Cách này tái dùng schema/asset guard/ffmpeg/human review, bỏ dependency console PATH và tránh mở thêm engine hoặc subprocess CLI có dispatch frozen phức tạp. Không gọi renderer đồng bộ vì vẫn treo GUI. Audit packaging cho import renderer vẫn bắt buộc.

## Test Plan

### Unit / GUI

- File đã tồn tại → sửa duration/asset/voiceover → Render nhận đúng dữ liệu mới; payload wrapper và unknown fields còn nguyên.
- Save cancel, invalid numeric, lỗi permission/write → không dispatch; clear clip-end không giữ số cũ; validate không phá payload khi thất bại.
- Worker success/failure → nút được phục hồi, message đúng, không báo done trên failure; render trùng bị chặn.
- Controlled blocking fake renderer chứng minh Qt timer/event vẫn chạy; GUI chỉ được cập nhật ở thread chính; navigation/close không hủy QThread đang chạy.
- PATH không có `voxdub` vẫn gọi đúng engine; đây là source regression, không thay Windows smoke.

### Integration / real local render

- Dùng ffmpeg lavfi tạo 2 clip màu khác nhau trong thư mục asset local được duyệt; không tải media, không TTS/AI/API.
- Sửa bảng thành duration đã biết, render thật qua worker; ffprobe kiểm stream video, kích thước, fps, duration gần tổng duration (sai số ≤ 2 frame ở 30fps); decode frame ở giữa mỗi scene để chứng minh thứ tự/asset đúng, không chỉ file tồn tại hay status.
- Thử đường dẫn có khoảng trắng/Unicode, asset ngoài root, thiếu asset, duration sai và subprocess lỗi. Assert lỗi surfaced, GUI responsive và không success giả. Chỉ mở rộng sửa renderer nếu test chứng minh gap trong phạm vi.
- Không API/DB contract đổi nên không migration hoặc live HTTP+DB mới. Chạy regression backend hiện có bằng harness của repo, không tạo thêm stack/beta.

### Full regression (main thực hiện sau môi trường sẵn sàng)

- Xác nhận Qt import, ffmpeg/ffprobe và fonts; `QT_QPA_PLATFORM=offscreen python -m pytest` theo interpreter project.
- `npm test` trong `control_server`; `npm test -- --run` và `npm run build` trong `website` theo scripts hiện tại.
- Targeted editor/renderer tests trước full suite; chạy `bash scripts/verify_windows_release.sh` như preparation check và ghi warning riêng.
- Ghi command, interpreter, SHA/worktree diff, exit code, passed/failed/skipped và lý do skip. Baseline main cung cấp chỉ để so sánh, không tái dùng làm kết quả sau sửa.

### Windows / remote gates

- Audit `autodub.spec`, `scripts/build_exe.py`, workflow, module renderer và ffmpeg lookup; kiểm file hiện diện trong artifact chính xác từ candidate SHA.
- Trên Windows thật: clean install và upgrade theo I0, chạy **exe đã đóng gói** khi PATH không có voxdub/dev checkout; mở/sửa/lưu/render fixture local; GUI đáp ứng; video đúng. Ghi OS, artifact SHA256/source SHA, logs/output/probe và hành vi quan sát. Startup smoke/source test/compile không đủ.
- Nếu chưa có Windows runner/artifact: gate **blocked: thiếu môi trường/bằng chứng Windows**, không báo release-ready. Không trigger workflow có publish side effect; main chọn đường build artifact-only khi có quyền và tài nguyên.
- Main read-only kiểm TLS/health target đã xác nhận, thời gian UTC, cert notAfter/hostname và SHA/version. Certificate hết hạn chỉ chặn xác minh HTTPS tin cậy; không kết luận process chết. Chưa resolve target ghi unverified; không gọi paid/job endpoint.

## Success Criteria

1. Render từ file đã mở sử dụng sửa đổi chưa bấm Save riêng; cancel/lỗi lưu không render bản cũ.
2. Qt timer tiếp tục chạy trong render; không duplicate job/crash khi đóng; busy hồi phục sau success/failure.
3. Source GUI không cần `voxdub` trên PATH; asset-root và trạng thái cần human review giữ nguyên.
4. Full regression local không failure; mọi skip có lý do; MP4 thật được probe và kiểm frame/duration, kèm evidence input đã chỉnh.
5. Packaging preparation được ghi đúng cấp độ; chỉ đánh Windows verified khi có evidence exe thật. Thiếu Windows vẫn cho phép hoàn tất phần local, không cho phép tuyên bố gate Windows pass.
6. Remote có bảng URL/target/TLS/health/SHA hoặc blocked/unverified có lý do; không suy khỏe worker từ app health và không thay production.

## Execution checklist / status

| Bước | Owner | Trạng thái hiện tại / đầu ra cần có |
|---|---|---|
| Đọc code và viết mini-spec, thêm link roadmap | Plan worker / Main | Hoàn tất; main đã rà và triển khai theo kế hoạch, xem các dòng nghiệm thu bên dưới |
| Cài baseline local, xác nhận Qt/ffmpeg | Main | Hoàn tất: Qt/ffmpeg/ffprobe 6.1.1; các crash baseline đã sửa, full suite cuối exit 0. Giữ log baseline đỏ để truy vết, không còn trạng thái đang sửa |
| Thêm regression chứng minh gap, sửa save/worker/lifecycle, audit package | Main | Đã thực hiện; main review partial output khi worker Sol lỗi; nhóm 65 test đạt, gồm render ffmpeg thật và lifecycle |
| Targeted + render thật + full regression + website build | Main | **Đạt local:** full Python 3350 pass/4 skip/2 warnings, exit 0 (606.14s). Skip: 3 Windows, 1 thiếu pyflakes; cài pyflakes rồi chạy module liên quan 2 pass/1 warning. Backend 852 pass/1 skip; website 79 pass/build pass; source dub smoke exit 0; sidebar 20 pass |
| Cập nhật ARCH/API khi contract đổi, FEATURES khi capability đổi | Main | Đã cập nhật ARCH và remaining-release/test-log; không đổi HTTP/DB nên không thay API contract |
| Windows package audit và exe clean/upgrade smoke | Main / Windows operator | Preparation/hiddenimports pass; đã thêm frozen-Windows storyboard diagnostic vào clean/upgrade artifact gates, main chạy nhóm liên quan 117 pass. Windows thật vẫn blocked: chưa có candidate SHA/artifact mới đã chạy trên runner; source bị từ chối, không tính là Windows proof |
| Xác minh target cloud + TLS + health read-only | Main | App public health 200, version 3.17.22 SHA d08aeb0fb4f3. Host worker ghi trong CI có chứng chỉ notAfter 2026-11-15 23:59:59 GMT; HTTPS không xác minh được. Vibe Host MCP list_projects(q=voxdub) rỗng, list_stacks chỉ có SEO: chưa xác nhận mapping/quyền quản lý worker hiện hành, không đổi endpoint hoặc dựng stack |
| Sửa remote / publish / production writes | Main | Ngoài kế hoạch thực thi này; findings cần main xử lý riêng |

Main có thể tiếp tục implementation local ngay sau khi rà plan, không cần vòng xin duyệt mới. Kết thúc báo riêng **local verified**, **Windows verified/blocked**, **remote verified/blocked**; không dùng một chữ done cho cả ba khi thiếu bằng chứng.

### Baseline regression finding — mở rộng cô lập cùng lỗi, không mở tính năng

Full Python sau targeted pass đi đến khoảng 40% rồi abort (exit 134), còn catalog
worker ở DNS/HTTP; trước abort đã có một failure. Rà constructor tìm thêm test
H4/H6/RS4 khởi tạo `BrandScriptPage` mà không cô lập catalog. Bước sửa bổ sung chỉ
quản lý fixture/I/O và lifetime widget trong đúng các module này, giữ nguyên
assertion nghiệp vụ; không che lỗi bằng skip hoặc dữ liệu thành công giả.
Main dùng `pytest -x -vv` lấy failure đầu trước khi quyết định sửa tiếp.
Lượt đó đến 63% rồi abort tại fixture RS4 cũ; sau khi sửa và khởi động pytest mới,
8 module liên quan chạy gộp **93 pass**, assertion gốc H4/H6/RS4 giữ nguyên
(5/16/17 assertion). Source smoke offline đã **đạt exit 0**: 8 câu,
en-US 97%, dịch tay, tạo giọng và xuất video AAC 614 KB, -19.9 dB,
52.8s khớp nguồn. Full regression cuối đã đạt (xem mục Sidebar bên dưới);
không suy full pass từ kết quả nhóm hoặc smoke, không coi dịch tay là đo
chất lượng dịch AI.

## Sidebar finding sau full regression

Full suite mới đã chạy hết không crash: **3347 passed, 4 skipped, 1 failed**,
exit 1 trong 523.61s. Failure duy nhất là sidebar ở chiều cao 1000px có scroll
maximum=2 thay vì 0. Đây là gap responsive đã đo, không đổi tiêu chí test;
phần sửa bổ sung đo footer bằng Qt layout thật, ẩn wrapper khi cả hai thẻ ẩn
để bỏ margin vô hình, giữ mọi mục menu và khả năng cuộn ở chiều cao thấp.
Main chạy **20 test sidebar pass**, gồm resize lặp và hai chế độ account;
full suite sau sửa **3350 passed, 4 skipped, 2 warnings**, exit 0 trong 606.14s.
Skip là 3 case chỉ dành Windows và 1 thiếu pyflakes. Main cài pyflakes, chạy riêng
module undefined-name: **2 passed, 1 SyntaxWarning**. Không cộng hai lượt thành
một kết quả full mới; các kết quả đỏ trước vẫn giữ làm evidence.

## Tiếp tục Windows evidence preparation

Đã thêm diagnostic frozen-Windows vào artifact clean/upgrade gates; main targeted
117 pass. Full regression hậu thay đổi gate đang chạy riêng; không áp dụng lại
kết quả full trước cho source mới. Chưa launch CI hoặc publish. Những mục còn
chưa làm thật: (1) Windows candidate build/clean/upgrade/storyboard chạy trên exe,
(2) GUI responsiveness trên Windows, (3) xác minh/sửa TLS đúng tài nguyên worker,
(4) cloud job E2E sau khi có đích kiểm thử đúng cấu hình, (5) số liệu A/B platform
thật nếu đánh giá hiệu quả marketing. Không tạo observation A/B giả để đóng gate.

## Rollback

Trước sửa, main ghi baseline diff và giữ bản sao JSON fixture/người dùng; không reset worktree hoặc ghi đè việc đang làm. Nếu regression, hoàn tác đúng hunk mới của editor/worker/packaging, giữ test và log lỗi có giá trị; khôi phục JSON từ bản sao nếu luồng save gây thay đổi ngoài ý muốn. Xóa chỉ output/temp do bài test tạo trong thư mục test. Không đổi schema nên không DB rollback; không remote mutation nên không có deploy rollback. Với artifact Windows lỗi: giữ artifact/log để điều tra, không publish hoặc thay bản cài đang dùng; thiếu last-known-good không tự nhận rollback thành công.
