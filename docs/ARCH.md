# ARCH.md — VoxDub Studio (voidmix)

Status: Draft (sinh từ audit code 2026-08-10, cần chủ dự án review)

## Quick Template Studio core — 08/12/2026

Luồng additive local-only; native quick UI đã được nối vào Template Studio ngày
08/12, chưa nghiệm thu packaged Windows/human UAT:

`QuickTemplatePanel` nằm trong tab Tạo nhanh, giữ tab Studio truyền thống. QThread
chạy import/hash/probe/render/save/load/export; close/shutdown chờ thao tác đồng bộ
trước cleanup. Player dùng QtMultimedia/video sink; review chỉ được bật khi nhận
frame/position/end cho đúng output hiện tại, không có lỗi phát; người dùng vẫn phải
xác nhận. AI hiện disabled vì chưa có quote/cap/provider contract khả dụng.

- `autodub/quick_template.py` compile closed quick project → plan v2 với ba trusted
  profile đã pin hash; giữ nguyên compiler/schema/template v1.
- `autodub/quick_template_media.py` copy/hash/probe/decode media thật theo budget.
- `storyboard_renderer.render_template_plan(..., quick_project=...)` dispatch v2
  sang `quick_template_renderer`; private input được inspect/recompile độc lập,
  render motion/text/crop và WAV→AAC, kiểm decode/exact frames trước atomic publish.
- `autodub/quick_template_project.py::QuickTemplateProject` sở hữu draft tạm;
  `create/edit/save_as/load/render/mark_reviewed/export/cleanup`. Snapshot đóng
  `voxdub.quick-snapshot.v1` lưu project/plan/hash và assets tương đối, không lưu
  human approval. Reopen yêu cầu render/review lại; edit hợp lệ tăng revision và
  hủy receipt/review. Receipt session gắn project/plan/output/tool/font evidence.
- Export kiểm hash lại và xuất đúng bytes đã review, atomic no-clobber; không ghi đè
  nguồn/đích có sẵn. Publication dùng filesystem hard link; filesystem không hỗ trợ
  sẽ fail closed. API đồng bộ, chưa có Qt worker/cancel/shutdown integration.
- `scripts/render_quick_template_demos.py` generate/verify ba candidate MP4 7.2s,
  thumbnail, project/plan/source/rights/manifest dưới `templates/quick/demos/`.
  `demo_ready` chỉ là sẵn sàng kỹ thuật; human review/listening còn pending.

`mark_reviewed()` là ranh giới hành động xác nhận của caller/user, **không chứng minh**
đã xem/nghe qua player. Native gallery/player đã có và được kiểm Linux Qt offscreen;
packaged Windows và novice UAT chưa nghiệm thu. Không thêm HTTP endpoint, provider
call hay production service.

## Stabilization desktop storyboard — 02/12/2026

`StoryboardEditorPage` lưu snapshot đã validate bằng `save_json_atomic()` trước
mỗi render; snapshot giữ wrapper và các trường không hiển thị. Worker `QThread`
gọi trực tiếp `storyboard_renderer.render_storyboard()`, không phụ thuộc lệnh
`voxdub` trên PATH. Renderer nằm trong `hiddenimports` của PyInstaller.

Trong render, input bị khóa và progress là indeterminate (không giả phần trăm).
Kết quả/lỗi về GUI qua Qt signals; chỉ giải phóng worker sau `finished`.
`MainWindow.closeEvent()` hoãn đóng nếu trang render chưa kết thúc; đường
`aboutToQuit` chờ worker để không hủy QThread đang sống. Renderer hiện chưa có
cancellation/timeout, nên không hứa nút hủy hoặc đóng tức thì.

Catalog worker của trang kịch bản thương hiệu nay tham gia `is_running()` và
`shutdown()`; unit test hiển thị cô lập I/O nền và teardown widget xác định.
Giới hạn wait 3 giây của trang này vẫn chưa bảo đảm worker chậm đã dừng.

Sidebar `_sync_footer()` đo các phương án footer bằng Qt layout (gồm minimum,
margin và các thành phần cố định); khi hai thẻ đều ẩn, wrapper cũng ẩn để không
chiếm margin vô hình. Mục menu không bị ẩn; chiều cao thấp vẫn cuộn được.

Không đổi contract HTTP/DB/billing. Kết quả preview vẫn là `ready_for_review`,
không phải chấp thuận phát hành. Xem [kế hoạch và evidence gates](PLAN_STABILIZATION_2026-12-02.md).

## I0-SB-FF — công cụ media trong artifact sandbox

Installer FFmpeg hỗ trợ `--require-local`: không dùng cặp hệ thống thay cho bin
local; kiểm version, return code, subtitles/libass và libx264/AAC của cặp local.
Archive được giải vào staging và chỉ thay cặp sau khi validate; exception khi
publish sẽ rollback. Không cam kết crash/power-loss atomic cho hai file riêng.

Gate clean chạy installer từ candidate ngoài checkout; seed upgrade dùng installer
candidate để chuẩn bị bin bản cũ, không copy Chocolatey shim. Môi trường child của
gate Windows bỏ host media providers khỏi PATH, giữ OS/Python cần thiết. Runtime
bình thường không bị cấm dùng FFmpeg hệ thống. Upgrade khám phá sibling bin qua
`_frozen.init()` hiện có, không inject old/bin để giả kiểm reuse.

Diagnostic ghi path/hash/version của cùng cặp công cụ thực thi; renderer nhận
`ffmpeg_path`/`timeout_s` optional, default tương thích caller cũ. Diagnostic kiểm
cảnh màu, thời lượng, FPS và âm thanh không im lặng; stale output/result bị loại
trước mỗi lượt. Provenance roots không được mở rộng. Local tests không thay bằng
chứng clean/upgrade từ Windows executable thật.

## 1. Tổng quan hệ thống

VoxDub Studio là ứng dụng desktop Windows lồng tiếng Việt tự động cho video nước ngoài
(YouTube/TikTok/Douyin/Bilibili hoặc file local), chạy pipeline AI hoàn toàn trên máy
người dùng (offline-first), có thêm một lớp SaaS tuỳ chọn (`control_server` + `website`)
cho dịch tự động qua AI và hệ thống tín dụng "Vox".

```
                      ┌─────────────────────────────┐
                      │        autodub_gui           │  PySide6 desktop app (14 trang)
                      │  (entrypoint: autodub-gui)    │  duy nhất — không có CLI
                      └──────────────┬────────────────┘
                                     │ import
                      ┌──────────────▼────────────────┐
                      │           autodub/             │  core pipeline, thuần Python
                      │  (importable as a library)      │  ~16k LOC
                      │  DubPipeline.run() — pipeline.py │
                      └──────────────┬────────────────┘
     Download │ Audio split │ Demucs │ ASR │ Translate │ TTS │ Timing │ Subtitle │ Mux
                                     │
                                     │ optional (VOXDUB_API_URL set)
                      ┌──────────────▼────────────────┐
                      │        control_server           │  Node 20 + Fastify 5 + Mongoose 8
                      │  licensing / Vox credit / AI     │  ~4.7k LOC
                      │  gateway / billing (PayOS)        │  serves website/dist cùng process
                      └──────────────┬────────────────┘
                                     │
                      ┌──────────────▼────────────────┐
                      │            website               │  React 18 + Vite + Tailwind + Zustand
                      │  storefront + /admin panel        │  ~5.2k LOC
                      └─────────────────────────────────┘
```

## 2. Thành phần

### 2.1 `autodub/` — Core pipeline (thư viện Python, không phụ thuộc GUI)

Orchestrator: `pipeline.py` (`DubPipeline.run()`, ~1946 dòng).

| Giai đoạn | Module chính | Kỹ thuật |
|---|---|---|
| Download | `media/downloader.py`, `media/douyin.py` | yt-dlp; Douyin qua Playwright/Chromium custom (yt-dlp extractor gãy) |
| Audio extraction | `media/audio.py` | ffmpeg dual-extract (16kHz mono ASR + 44.1kHz stereo HQ mix), 1 lần decode |
| Tách nhạc nền | `media/vocal_separator.py`, `media/demucs_worker.py` | Demucs (`htdemucs`) qua subprocess `.venv-gpu` (CUDA) hoặc fallback CPU (Demucs Python API + `soundfile`) |
| ASR (nghe-chép) | `speech/transcriber.py`, `asr_whisper_worker.py`, `paraformer_transcriber.py` | faster-whisper (GPU fp16→int8→CPU int8 fallback chain, subprocess `.venv-whisper`); Paraformer (sherpa-onnx, CPU-only, tiếng Trung) làm engine thay thế, tự fallback về Whisper khi lỗi |
| Dịch | `text/translate_saas.py`, `translate_hint.py`, `translate_review.py` | (A) thủ công: ghi `TRANSLATE_PENDING.txt`, người dùng tự dịch bằng ChatGPT/Gemini; (B) tự động: gọi `control_server` `/v1/ai/*` (3-pass analyze→translate→review), gate bởi `saas_client.is_configured()`. **Không có MT engine local** — auto-translate chỉ chạy khi có server. |
| TTS | `speech/tts/vieneu_vi.py`, `vieneu_worker.py`, `capcut_vi.py` | VieNeu (ONNX, CPU, subprocess `.venv-vieneu`, hỗ trợ voice-cloning từ WAV 5-10s); CapCut (API không chính thức, network-based) — 2 engine độc lập, không fallback lẫn nhau |
| Timing/khớp thời gian | `speech/align.py`, `media/timing.py`, `media/retime.py` | Render 1:1 theo segment; "soft timing fit" đẩy đoạn tràn vào khoảng lặng trước, nén `atempo` là phương án cuối (có trần); karaoke chạy lại Whisper `base` trên chính audio TTS để lấy word-level timestamp |
| Phụ đề | `text/srt.py`, `text/ass_karaoke.py`, `media/subtitle.py` | SRT + ASS karaoke (word-pop/fade/highlight), 6 preset style |
| Mux video | `media/video.py` | ffmpeg, auto-detect hardware encoder (NVENC→QSV→AMF→libx264, test bằng encode thật 1 frame) |
| Đồng bộ khẩu hình (tuỳ chọn) | `media/lipsync.py`, `media/lipsync_worker.py` | MuseTalk qua subprocess `.venv-lipsync` — **NGOẠI LỆ kiến trúc: GPU-only, không có đường CPU fallback** (mọi engine khác trong bảng này đều GPU-optional). Mặc định TẮT (`DubRequest.lipsync`), phạm vi CỐ TÌNH hẹp (1 khuôn mặt, video ≤12s) — xem `docs/TEST_LOG.md` mục V32a/V32b, **CHƯA live-verify GPU thật trên đường code production, CHƯA có GUI**. |
| "Che chữ gốc" | `media/subtitle.py` (`blur_filter`) | **Chỉ là `boxblur` ffmpeg trên rectangle người dùng tự vẽ tay trong GUI (`style_dialog.py`) — không phải OCR/inpainting tự động.** |
| Đọc chữ trên hình (OCR) | `media/text_regions.py`, `media/text_regions_worker.py` (`.venv-ocr`), `media/doc_chu_may_chu.py` | **Hai đường tách bạch, đừng trộn.** `detect_text_regions()` chỉ tìm VÙNG chữ (cho tính năng làm mờ) — RapidOCR, offline. `read_text_regions()` đọc NỘI DUNG chữ (cho H2 Flow Blueprint) và có **bộ đọc thay được** (`bo_doc=`): mặc định đọc tại máy, hoặc đọc lại qua mô hình nhìn ảnh trên máy chủ vì **model OCR bundled không phát ra được dấu tiếng Việt** (giới hạn từ điển — xem `docs/MINI-SPEC_H2b_Doc_Chu_Co_Dau.md`). Bước dò vùng luôn chạy tại máy ở cả hai ca. |
| Editor | `editor.py` (~1200 dòng) | Sửa từng câu: split/merge/add/delete, re-synth từng đoạn, đổi giọng riêng đoạn, lịch sử export |
| Batch | `batch.py` | Xử lý nhiều URL, prefetch pipelining, resume an toàn (`batch_state.json`) |
| Content/metadata | `content/generator.py` | Sinh title/description/hashtag — **chỉ chạy khi có server** (server-side) |
| Licensing/credit (Vox) | `billing.py` (`HoldBillingAdapter`, tách khỏi `pipeline.py` ở mini-spec V2), `securestore.py`, `device_id.py`, `keystore.py` | Hold credit sau ASR, mã hoá AES-256-GCM artifact trung gian đến khi export/commit hold. `pipeline.py` chỉ còn gọi delegate sang `billing.py`. **Global `HOLD`/`USAGE` (`text/translate_common.py`) vẫn được đọc trực tiếp ở nhiều module khác (`translate_saas.py`, `translate_review.py`, `translate_hint.py`, `content/generator.py`, và ngay trong `DubPipeline.run()`) — chưa tách hoàn toàn khỏi core, xem `docs/TEST_LOG.md` mục V2 cho lý do và giới hạn.** |

Ngôn ngữ đích: tiếng Việt (mặc định) + tiếng Anh (mini-spec V8→V11, đánh dấu
"thử nghiệm" trong GUI — engine giọng đọc chỉ CapCut qua mạng, chưa có giọng
offline như VieNeu tiếng Việt). `languages.TARGETS` là registry duy nhất
(`autodub/languages.py`); `voices.catalog()`/GUI đều target-aware, xem
`docs/TEST_LOG.md` mục V11. Nguồn giới hạn ~8 lựa chọn trong GUI (zh-CN/
en-US/zh-HK/zh-TW/ko-KR/ja-JP/th-TH/id-ID, mini-spec V4) dù Whisper hỗ trợ
~100 ngôn ngữ.

**Dịch phụ đề rời (mini-spec V14, 2026-08-11):** tính năng ĐỘC LẬP với pipeline
dub ở trên — dịch 1 file `.srt`/`.vtt` rời, không cần dự án lồng tiếng nào.
`text/subtitle_parse.py` (đọc/ghi, bỏ qua khối hỏng) + `text/subtitle_translate.py`
(orchestrate: parse → dịch local (`translate_local.run_local_worker()`, dùng
lại từ pipeline dub) hoặc SaaS (`saas_client.translate_subtitle()`, endpoint
RIÊNG `/v1/ai/translate-subtitle`, KHÔNG dùng chung `/translate` vì payload đó
gắn `cpsBudget`/prosody cho TTS không áp dụng ở đây) → ghi file mới, KHÔNG bao
giờ ghi đè). Ngôn ngữ = mã FLORES-200 (`text/flores200.py`, ~200 mã, nguồn từ
`facebookresearch/flores` repo) — KHÔNG dùng `languages.TargetLang` (gắn chặt
dub, chỉ 2 giá trị). CLI: `scripts/translate_subtitle.py`. GUI: trang "Dịch
phụ đề" riêng (`autodub_gui/pages/subtitle_translate_page.py`,
`SubtitleTranslateWorker` trong `workers.py`). CHỈ `vie_Latn`/`eng_Latn` đã
live-verify chất lượng dịch — ~190 mã còn lại trong bảng chỉ là mã hợp lệ NLLB
nhận, CHƯA kiểm chứng chất lượng thật, xem `docs/TEST_LOG.md` mục V14.

### 2.2 `autodub_gui/` — Desktop GUI

PySide6, dark theme (`theme.py` QSS + `tokens.py` là nguồn màu duy nhất). Entry:
`app.py:main()`. 15 trang, tất cả wire đầy đủ tới `autodub/` (không có mock/orphan feature).
Có prewarm trang, preflight machine check, crash handler + file log, smoke-test mode
(`AUTODUB_SMOKE=1`), setup wizard lần đầu, update checker (GitHub releases).

**Ranh giới điều khiển của bản đóng gói (mini-spec I0-FDE, Route B).** Bản `.exe`
trước nay không có dòng lệnh nào: `__main__.py` gọi thẳng `app.main()`, mà `main()`
không đọc `sys.argv`; `autodub/cli.py` không được nhập ở đâu trong `autodub_gui/`
nên PyInstaller không gói nó. Nay có **đúng một** cửa điều khiển, dành cho CI:

```
VoxDub.exe --tu-kiem-goi [--chi-do-dac] --video … --thu-muc-ra … --bang-chung …
```

- Rẽ trong `autodub_gui/__main__.py` **trước** khi nhập `app` — không kéo Qt vào.
- Là **lớp vỏ mỏng** quanh `DubPipeline.run()` — đúng lớp mà `workers.DubWorker`
  (nút bấm trong GUI) và `autodub/cli.py` cùng gọi. Không có đường dub thứ hai.
- Tự khoá ngoại tuyến (`AUTODUB_SMOKE=1` + `TRANSLATE_MODE=manual`) nên lượt kiểm
  không chạm máy chủ và không tiêu Vox.
- Không có cờ thì mọi thứ chạy y như trước; người dùng đúp chuột không vào được đây.

### 2.3 `control_server/` — SaaS backend (tuỳ chọn)

Node 20 + Fastify 5 + MongoDB/Mongoose 8. Giữ toàn bộ API key nhà cung cấp AI (desktop
app không bao giờ thấy provider/key). Định danh thiết bị = SHA-256 machine fingerprint
(không có tài khoản người dùng). Luồng: device tự đăng ký → nhận Vox trial → mua gói qua
PayOS → webhook cấp activation key → dán key vào app → cộng Vox → mỗi lần dub trừ Vox
theo segment (+ phụ phí auto-translate + phí metadata). Debit dùng `findOneAndUpdate`
atomic (không có Mongo transaction — single-node). API key nhà cung cấp AI mã hoá
AES-256-GCM tại rest.

**Cloud rendering (mini-spec V9 → V12, production-ready 2026-08-11):** tách nhạc nền
(Demucs) trên cloud thay máy người dùng, xử lý BẤT ĐỒNG BỘ thật — 2 image Docker RIÊNG:
`control_server` (Node) và `control_server/worker/render_worker.py` (Python, container
riêng, torch+demucs — build/deploy không phụ thuộc lẫn nhau). `POST /v1/jobs/demucs`
trả `{status:"queued"}` ngay, worker poll job qua API nội bộ `/internal/jobs/*`
(`X-Worker-Token`, tách hẳn token thiết bị/admin), spawn nguyên văn
`autodub/media/demucs_worker.py` qua subprocess — KHÔNG rebuild logic tách nhạc. Mongo
(`RenderJob`, có `workerId`/`heartbeatAt`) vẫn là nguồn sự thật duy nhất, không thêm
Redis/broker; worker chết giữa chừng (heartbeat quá hạn) tự động chuyển job `failed`,
không treo mãi. File input/output xoá ngay sau khi trả kết quả (chính sách dữ liệu đã
chủ dự án duyệt từ V9). GUI: ô "Xử lý tách nhạc trên cloud" ở bước Nghe và chép lời
(`autodub/cloud_render.py`), hiện giá TRƯỚC khi chạy, lỗi cloud tự fallback Demucs máy.
Live-verify thật qua worker chạy trực tiếp + `control_server` thật trong Docker — build
`docker compose` full 3-service CHƯA tự xác nhận được (mạng build torch quá chậm trong
môi trường audit, không phải lỗi thiết kế) — xem `docs/TEST_LOG.md` mục V12.

**Telemetry tiến trình (mini-spec V13, 2026-08-11):** `PipelineEvent` (1 document/run,
upsert theo fingerprint+runId) ghi trạng thái `started`/`completed`/`failed` + giai đoạn
mới nhất — CHỈ khi client ở chế độ SaaS (`autodub/telemetry.py`, cổng
`saas_client.is_configured()`, không bao giờ ở local-only). `POST /v1/telemetry/
pipeline-event` chặn NGHIÊM field ngoài runId/status/stage/errorStage (400, không âm
thầm bỏ qua) — không bao giờ nội dung video/transcript/audio. Banner minh bạch
(`autodub_gui/first_run.py`, `help_page.py`) đã cập nhật TRƯỚC khi tính năng gửi dữ
liệu. Dashboard admin có phễu 6 chặng (tải video→tách nhạc→nghe-chép→dịch→đọc giọng→
ghép video) + số bỏ dở (ước lượng theo `updatedAt` quá cũ, không phải sự thật tuyệt
đối). Xem `docs/TEST_LOG.md` mục V13.

**Dịch phụ đề rời (mini-spec V14, 2026-08-11):** `POST /v1/ai/translate-subtitle` —
endpoint RIÊNG khỏi `/v1/ai/translate` (payload/prompt của `/translate` gắn
`cpsBudget`/prosody cho TTS dub, không áp dụng phụ đề thuần). Billing: mỗi dòng
tính giá `credit.cost.segment.autotranslate` (KHÔNG cộng `segment.base`). Prompt
riêng `prompts/subtitle-translate.js` (không có bảng `LANGUAGE_RULES` theo tên
như `translate.js` — nhận `sourceName`/`targetName` hiển thị từ client, vì
không khả thi soạn luật riêng cho ~200 ngôn ngữ FLORES-200). Xem
`docs/API.md`/`docs/TEST_LOG.md` mục V14.

**Hosted dub API (mini-spec V31 → V34a → V34b → V43, hoàn thiện 2026-08-17):** lớp
identity THỨ 2 song song device-fingerprint — API key developer (`Authorization: Bearer
vx_live_…`, prefix `/api/v1/*`, middleware `requireApiKey` tách hẳn `requireDevice` của
`/v1/ai/*`). V31 chỉ mở dịch văn bản; **V34b mở ASR+dịch+TTS+mux đầy đủ chạy hoàn toàn
trên hạ tầng máy chủ** qua image Docker RIÊNG thứ 3: `control_server/worker-dub/
dub_worker.py` (Python, CPU-only, poll `/internal/dub-jobs/*` bằng `X-Worker-Token`, spawn
lại chính `autodub/` — KHÔNG rebuild pipeline). `POST /api/v1/dub` trả `{status:"queued"}`
ngay; `DubApiJob` trong Mongo là nguồn sự thật duy nhất (không Redis/broker), heartbeat
quá hạn thì `sweepStaleRunning` tự fail job. Billing dùng CẶP FIELD RIÊNG
`dubMinutesQuota`/`dubMinutesUsed` (đơn vị PHÚT) trên cùng `ApiKey` — độc lập hoàn toàn
với `quota`/`usageCount` của `/translate` và với ví Vox của desktop app. V43 thêm lớp giữ
chỗ `dubMinutesReserved` để job `queued`/`running` không cho submit tràn hạn mức, nhưng
tiền trừ THẬT vẫn tính lại sau theo `durationS` worker đo được.

**Truyền file worker ⇄ server qua HTTP, KHÔNG volume dùng chung (2026-08-17):** bản V34b
gốc giả định 2 container thấy chung 1 thư mục — sai ngay khi rời `docker-compose` (nền
tảng hiện tại là Vibe Host, mỗi service 1 container độc lập). Đã thay bằng
`GET /internal/dub-jobs/:id/input` + `POST /internal/dub-jobs/:id/output`, stream 2 chiều,
không `toBuffer()`. Đây là đường DUY NHẤT — không rẽ nhánh theo môi trường, nên
`docker-compose` local và deploy tách máy chạy CÙNG mã. Bẫy đã tránh: bản cũ tắt heartbeat
TRƯỚC khi ghi kết quả, upload trăm MB mất vài phút nên sweeper sẽ fail job giữa chừng →
upload phải nằm TRONG lúc heartbeat còn sống.

**Kết quả job không bền vững + tự hoàn phí (2026-08-17):** Vibe Host không có volume bền
vững (đã xác nhận dứt điểm qua dashboard + MCP), redeploy là mất file kết quả trong khi
Mongo vẫn `done` và quota đã trừ — tức khách trả tiền mà không nhận được hàng. Giảm đau
bằng `refundLostResult()` (`dub-job.service.js`): job `done` + file mất + CHƯA giao
(`deliveredAt` rỗng) + chưa hết TTL → hoàn phút đã trừ, ghi dòng ÂM vào `DubUsageLedger`,
trả `410 RESULT_LOST_REFUNDED`. Đây là lưới an toàn, KHÔNG phải cách chữa — chữa thật cần
object storage (xem `docs/PLAN.md` Remaining Limits).

### 2.4 `website/` — Storefront + Admin

React 18 + Vite + Tailwind + Zustand + react-router. Build ra static asset, được
`control_server` serve trực tiếp cùng origin (không cần CORS). Trang: Landing, Pricing,
Buy, Checkout, MyOrders (localStorage, không có tài khoản server-side), Download, Docs,
Faq, Contact + `/admin` SPA (Dashboard, Devices, Orders, Keys, Providers, Config, AuditLog).

## 3. Data model chính

**Không có SQL/Postgres.** MongoDB (control_server, qua Mongoose) là kho dữ liệu duy nhất
phía server: Device, ActivationKey, Order/Billing, AuditLog, ProviderConfig (đọc code
`control_server/src/models/` để lấy schema chi tiết — chưa liệt kê đủ trong audit này,
cần bổ sung khi làm mini-spec S1 "Docs & Foundation").

**Không có khái niệm "tài khoản" tách khỏi thiết bị.** `Device` (định danh bằng machine
fingerprint SHA-256) là đơn vị danh tính DUY NHẤT trong toàn hệ thống — Vox, cổng trợ lý
AI, `BrandProfile` (mini-spec H1) và `FlowBlueprint` (mini-spec H2) đều cách ly dữ liệu
theo `Device._id`. Một mini-spec
viết "tài khoản VoxDub" chỉ có nghĩa là "thiết bị đã đăng ký" — không có login/email/mật
khẩu nào ở đây; cài lại app trên máy khác sinh fingerprint mới, mất quyền truy cập dữ
liệu (Vox lẫn hồ sơ) của thiết bị cũ. Đọc kỹ trước khi viết spec nhắc tới "tài khoản".

Phía client: không có DB — toàn bộ state là file trên đĩa dưới `output/VN/<timestamp>_vi/`
(bao gồm `data/` chứa mọi artifact trung gian để resume/cache), `.env` cho settings,
`securestore` (AES-256-GCM) cho artifact bị "hold" bởi credit system.

## 4. Ảnh sản phẩm chạy Ở ĐÂU (đọc trước khi viết mini-spec cho luồng này)

Mục này tồn tại vì một lý do cụ thể: trong ngày 21/8/2026, **ba bản đề bài
liên tiếp** đều giả định luồng ảnh sản phẩm có thực thể phía máy chủ
(`image_id`, `ProductSceneVideoJob`, `POST /video-job/{id}/export`). Không
cái nào tồn tại, và không phải vì chưa làm kịp — mà vì đã cố ý không làm.
Tài liệu không nói ra thì lần thứ tư sẽ lặp lại.

**Đã lặp lại thật — hai lần nữa.** Lần thứ tư: spec H3 mô tả H4 là "nối
BrandScript vào `ProductSceneVideoJob`" (10/9/2026). Lần thứ năm: spec H4 mô
tả H4d là "sinh ảnh từ `visualBriefVi`", trong khi cửa sinh ảnh lúc đó **bắt
buộc một ảnh sản phẩm thật** và chỉ nhận 6 tên bối cảnh dựng sẵn — H4d phải
dựng hẳn một đường vận chuyển mới (`POST /v1/ai/story-image`) mới làm được.

Bài học cụ thể cho người viết spec tiếp theo: **đọc `routes/ai.js` và
`image-transport.service.js` trước khi viết một câu nào về ảnh.** Cái bẫy
không nằm ở chỗ tính năng thiếu, mà ở chỗ nó tồn tại với hình dạng khác hẳn
hình dạng người ta tưởng.

### Ranh giới máy chủ / máy người dùng

**Máy chủ chỉ có những lượt gọi LẺ, KHÔNG trạng thái — không có thực thể job
ảnh nào:**

| Cửa | Việc |
|---|---|
| `POST /v1/ai/product-scene` | Vẽ ảnh mới theo bối cảnh — **nhận ảnh gốc**, trả ảnh ra. `scene` phải thuộc 6 bối cảnh dựng sẵn |
| `POST /v1/ai/story-image` | Vẽ ảnh **minh hoạ CHỈ TỪ CHỮ** (H4d) — không có ảnh gốc, nên luật ngược lại: cấm vẽ sản phẩm/nhãn/chữ |
| `POST /v1/ai/assist` (`packaging_check`) | Chấm: ảnh mới còn là sản phẩm thật không — **cần cả hai ảnh** |
| `POST /v1/ai/assist` (`kiem_anh_minh_hoa`) | Chấm ảnh minh hoạ: có lỡ vẽ ra sản phẩm/nhãn/chữ không — câu hỏi NGƯỢC, vì không có ảnh gốc để so |
| `POST /v1/ai/assist` (`scene_continuity`, `scene_script`) | Nhận xét độ liền mạch, gợi ý câu dẫn — **cảnh báo, không phải cổng chặn** |

Hai đường vẽ ảnh dùng CHUNG chốt chuyển pha `image.scene.stage` và CHUNG trần
ngày `image.daily.limit` (đếm gộp cả hai `action`). Đếm tách thì hết trần ở
đường này còn nguyên trần ở đường kia — trần 60 thành 120 mà không ai quyết
định điều đó.

**Mọi thứ còn lại chạy trên máy người dùng** (`autodub/product_scene.py`,
`autodub/product_video.py`, `autodub_gui/pages/product_scene_page.py`): chọn
ảnh, đóng nhãn, giữ sổ, sắp thứ tự, ghép video bằng ffmpeg.

### Máy chủ KHÔNG có những thứ này — và đó là quyết định, không phải thiếu sót

- **Không lưu ảnh** (gốc lẫn ảnh dựng). Ảnh đi qua như một lượt gọi rồi thôi.
- **Không có `image_id`** — không có thực thể ảnh thì không có mã ảnh. Bất kỳ
  bản đề bài nào nhận `image_id` làm đầu vào đều đang mô tả một hệ thống khác.
- **Không có thực thể job ghép video**, không có `/video-job`, không có trạng
  thái `draft/ready/exporting`.

Vì sao không dựng cổng chặn phía máy chủ cho khâu ghép: video được ghép **trên
máy người bán, bằng ffmpeg của họ**. Ai cố tình muốn ghép ảnh lệch nhãn thì mở
phần mềm dựng phim bất kỳ là xong — không cần lách qua app. Cổng chặn phía
máy chủ vì thế không thêm được sự an toàn nào thật, chỉ thêm chi phí và buộc
phải đẩy ảnh lên. Thứ nó *sẽ* thêm được là **bằng chứng khi sàn phạt oan** —
nếu cần cái đó thì đáng dựng, nhưng đó là một mini-spec riêng với lý do khác
hẳn, không phải "làm nốt cho đủ kiến trúc".

### Sổ phán quyết nằm ở đâu

`nhat_ky_dung_anh.json` (hằng số `NHAT_KY`), nằm cạnh ảnh trong thư mục kết
quả **trên máy người dùng**. Mỗi mục ghi: tên tệp · bối cảnh · kết luận
(`SAFE`/`CONCEPT`) · lý do bằng lời · đã kiểm được chưa · đã đóng được nhãn
chưa · **băm nội dung tệp lúc kiểm**.

Băm là thứ dễ tưởng thừa nhất và là thứ đóng đường lách thật duy nhất: sổ chỉ
ghi *tên* tệp thì thay ruột tệp sau khi kiểm xong là tên vẫn thế, phán quyết
vẫn "đạt", mà ảnh đã là ảnh khác. Không cần ác ý — sửa ảnh cho đẹp rồi lưu đè
là đủ.

### Ba điều kiện để một ảnh vào được video

Kiểm **hai lần**, và lần hai nằm trong chính hàm tạo ra tệp video
(`dung_video()` tự gọi `kiem_lai_truoc_khi_xuat()`, không tin bên gọi đã
kiểm):

1. Phán quyết là `SAFE` **và** đã kiểm được thật (không kiểm được ≠ đạt).
2. Đã đóng được nhãn "AI-generated" lên ảnh.
3. Nội dung tệp còn khớp băm lúc kiểm.

Thiếu một điều là **chặn cả lượt xuất**, kèm tên ảnh và lý do — không lặng lẽ
xuất thiếu ảnh đó. Nhãn "AI-generated" còn được đóng thêm một lần nữa ở tầng
video (cảnh đầu), phủ được cả ảnh đến từ nguồn ngoài đường dựng của app.

### Cổng ba nấc

`image.scene.stage` (`off` → `calibration` → `production`) nằm **trên máy
chủ**; app hỏi qua `app_config()` trước khi mở khâu ghép video. Hỏi không được
thì **đóng** — mặc định phải nghiêng về phía an toàn. Chuyển nấc là thao tác
của người quản trị, và máy chủ tự chặn nếu chưa đủ số lượt soi tay.

## 4b. Từ điển chỉ đạo hình ảnh — một nguồn, hai người đọc (mini-spec I2)

Vốn từ chỉ đạo hình ảnh nằm ở **đúng một tệp**:
`control_server/src/data/visual-direction-catalog.json` (số phiên bản nằm
TRONG dữ liệu, không nằm ở tên tệp — lên đời không phải đổi tên và mất lịch sử
git của tệp).

Vì sao đặt trong `control_server/` chứ không ở `autodub/`: nhánh deploy chỉ
mang `control_server/` + `website/` (xem `scripts/gen_vays_control_server_branch.sh`),
nên tệp phải nằm trong đó thì máy chủ mới phát được. Phía Python **không chép
lại** — `tests/test_i2_catalog_khop_renderer.py` đọc thẳng tệp JSON ấy rồi đối
chiếu với chính `autodub/product_video.py`. Đây là bài học của `dub-langs`
(V49) và ngân sách từ của H6: hai bản chép tay thì sớm muộn cũng trôi lệch, và
lệch ở đường nối là chỗ không bộ test nào của từng phía nhìn thấy.

Ranh giới:

* **Soi dữ liệu** — `src/services/visual-catalog.service.js`, chạy lúc dựng
  máy chủ. Dữ liệu sai (mục `supported` không có hàm dựng thật, mang tham số
  thời gian, chạm khả năng bị cấm…) thì máy chủ **không khởi động** — không có
  đường nào để một lời hứa sai đi tới người dùng.
* **Phát ra** — `GET /v1/config/visual-direction-catalog`, chỉ đọc, không
  token (cùng loại với `/config/app`: vốn từ sản phẩm, không khoá, không lời
  nhắc, không dữ liệu thiết bị). Không có cửa ghi.
* **Cổng kiểm cho bước sau** — `kiemChon()` trong cùng service: I3/I4 phải đi
  qua đây; mã lạ, phiên bản lạ, hoặc một mục `advisory_only` bị mang đi dựng
  hình đều bị chặn tại chỗ đó.

**Bên tiêu thụ đầu tiên (I3).** Tác vụ trợ lý `scene_director` sinh một *bản
chỉ đạo hình ảnh* cho cả kịch bản trong MỘT lượt gọi; bản ấy gắn thẳng vào
`BrandScript.visualDirection` (1-1, dùng lại quyền sở hữu sẵn có thay vì mở
một collection phải tự kiểm quyền). Mọi mã mô hình trả về đi qua `kiemChon()`
của chính service này — mã lạ thì huỷ cả lượt, và vì máy chủ chỉ `charge()`
SAU khi soi xong nên lượt hỏng không tốn đồng nào, không cần đường hoàn.

Luật không được phá: **catalog không bao giờ quyết định thời lượng.** Thời
lượng từng cảnh chỉ có một nguồn là `du_an_tu_kich_ban._moc_that` (D1, suy từ
giọng đọc thật), và cảnh cuối phải phủ hết tệp tiếng.

## 5. Điểm cần lưu ý khi maintain/nâng cấp

- Đóng gói GUI (`autodub_gui`, PyInstaller onedir) **vẫn chỉ Windows**. `control_server`
  đã Docker hoá (mini-spec V7, `docker-compose.yml` ở root) — `docker compose up` chạy
  control_server+website+mongo, verify live 2026-08-10.
- **Nền tảng chạy thật đã đổi Coolify → Vibe Host (2026-08-17).** 2 service:
  `voxdub-app` (1 container = control_server + `website/dist` cùng port) và
  `voxdub-dub-worker`; MongoDB do nền tảng tự provision. Vibe Host build theo model
  "1 subdir = build context" và subdir CHỈ nhận thư mục con ở NGAY GỐC repo — cả 2
  service đều cần context rộng hơn subdir của mình, nên deploy qua 2 nhánh phẳng SINH
  TỰ ĐỘNG: `scripts/gen_vays_dub_worker_branch.sh` → `deploy/vays-dub-worker`,
  `scripts/gen_vays_control_server_branch.sh` → `deploy/vays-control-server`. **Đổi code
  trên `main` xong PHẢI chạy lại script tương ứng rồi mới redeploy** — không sửa tay file
  sinh ra. 3 bug portability đã lộ ra và sửa trong lần chuyển này (worker không mở HTTP
  nên bị health-check giết; `HOST=127.0.0.1` mặc định trong container; `APP_ENCRYPTION_KEY`
  nền tảng tự sinh không đúng 64 hex).
- **Vibe Host không có volume bền vững** — mọi thứ ghi ra đĩa (file job, kết quả dub, cache)
  mất sau mỗi lần redeploy. Đừng thiết kế tính năng mới dựa trên giả định file sống lâu.
- Audit Linux cho `autodub/` core (V7): **614/617 test pass trên Ubuntu Linux thuần**,
  không cần patch code. Chỉ 2 điểm khoá Windows thật sự (`ctypes.windll`/`nvidia-smi` cho
  GPU trong `speech/transcriber.py`) — không phải rào cản kiến trúc lớn để chạy Linux, chỉ
  chưa ai live-verify 3 venv con nặng (Demucs GPU/VieNeu/Paraformer, cần tải model lớn).
  Xem `docs/TEST_LOG.md` mục V7 cho chi tiết.
- README định vị sản phẩm là "free/offline" nhưng bản `.exe` chính thức (build qua
  `scripts/build_exe.py`, bake sẵn `VOXDUB_API_URL`) mặc định chạy trên hệ Vox trả phí —
  chưa được README làm rõ.
- Logic thương mại (hold/credit) nằm xen trong `pipeline.py` chứ chưa tách lớp rõ ràng
  khỏi core OSS.
- Test (2026-08-11, sau Phase D V11-V13): `autodub/` (pytest) **690 test pass**;
  `control_server` **132 test pass** (integration thật, MongoDB in-memory); `website/`
  **31 test** (Vitest, chỉ logic thuần — utils/store, CHƯA test render/tương tác UI React).
  Tổng **853 test, 0 fail** — xem `docs/TEST_LOG.md` cho log live-verify chi tiết từng
  mini-spec.
- Sau V14/V15 (2026-08-11, cùng ngày): +59 test `autodub/` (749 — cộng dồn theo số test
  MỚI thêm, không tự đếm lại toàn repo trong sandbox viết mini-spec này vì thiếu
  `PySide6`/`numpy`/`ctranslate2`, xem `docs/TEST_LOG.md` mục V14), +25 test
  `control_server` (**157 pass, 1 skip, xác nhận chạy thật** `node --test tests/*.test.js`
  trong sandbox này).
