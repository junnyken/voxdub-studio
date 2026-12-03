# Template Studio T0 · decision package

**T0 — phạm vi đề xuất được user chấp thuận để tiến hành T1 ngày 03/12/2026.**
Nguồn quyết định: user yêu cầu duyệt luồng, ba bố cục, giới hạn chữ/tài sản và
voice trong T0 rồi chốt T1 schema/snapshot/compiler trước renderer/UI production.
Giữ đúng ba layout, số slot, Unicode code-point limits, contain 9:16 và voice-file
optional/no auto-TTS bên dưới làm baseline. Đây không phải claim BA đã tự click đủ
mọi trạng thái hoặc nghiệm thu native Windows. Codec/alpha/font metrics/resource
budget vẫn cần kiểm kỹ thuật; 25 MB/file chỉ là mockup RAM limit, không tự thành
production limit. Chưa bật UI production hoặc tuyên bố renderer hỗ trợ capability mới.


Entry: [mockup shell](mockups/template-studio/index.html). See
[manual review route](mockups/template-studio/README.md) and
[design architecture](mockups/template-studio/DESIGN-ARCH.md).

## Baseline slot contract (user chấp thuận để làm T1)

| Template ID | Required media (exact count) | Required text | Fixed scene count |
|---|---|---|---|
| product-focus | 3 image slots, each PNG/JPEG only | title 1–80; CTA 1–120 | 3 |
| service-steps | 3 media slots, each PNG/JPEG or MP4 H.264 | step1/step2/step3 each 1–160 | 3 |
| announcement | 1 media slot, PNG/JPEG or MP4 H.264 | title 1–80; CTA 1–120 | 1 |

No extra slots/layers/scenes. Whitespace-only required text is missing. Limits count
Unicode code points, not bytes (grapheme policy needs BA confirmation). Proposed
text box limits: title 3 lines, CTA 4 lines, each step 5 lines, at fixed renderer
font/box width. Over character count or actual rendered line/width bounds must block,
never silently truncate/shrink. Mockup enforces character count; true font/line
measurement is planned. Input limits remain visible while overflow is entered.

All layouts: 9:16, proposed 1080×1920 at 30fps, straight cuts, **contain only**.
Global ceiling 8 scenes and finite total duration >0 and ≤60s. These three templates
use only the fixed counts above; mockup accepts whole seconds 1–60 and divides time
equally across scenes. Production must probe source durations; video cannot exceed
source/end bounds or silently loop. Images loop for declared duration. Proposed safe
area 8% on every edge; confirm per-layout text/logo boxes in BA review.

Optional slots, each max one per project: PNG alpha logo; local WAV/PCM voice file.
No voice is valid. **File voice only; no automatic TTS**, no model download, cloud
fallback or paid provider. Voice duration must be probed; fit-to-voice is not exposed
in T0 and requires an explicit future timing policy. Never trim/speed voice silently.
Closed font ID proposal `system-segoe-ui-v1`; closed color IDs `indigo`, `purple`
map to existing PRIMARY/ACCENT_PURPLE tokens. No arbitrary font, filter, transition,
URL, crop/focal-point or animation input. Runtime support cannot be inferred from
presence of a UI control.

File contract requires probe/decode, signature/MIME and actual content validation;
extension is insufficient. Mockup rejects unrecognized/browser-MIME types and reports
browser decode errors, but cannot attest H.264, PNG alpha, PCM or finite source timing.
No file-size ceiling is committed here; resource budget/probe timeout still need
implementation decisions before real imports. Optional logo/voice can be removed;
required media cannot be omitted to progress. A rejected new file leaves the previous
valid selection unchanged and shows an explicit unsupported state.

## Snapshot/version and capability proposals

Proposed identifiers: `voxdub.template.v1`, `voxdub.template-project.v1`; template
version 1 and `brand/voice snapshot_version: 1`. These are documentation proposals,
not executable schemas. Capture exact template ID/version/hash, slot values, brand
and voice snapshot, manifest, compiler/tool versions, compiled hash, stage status
and output manifest. No live SaaS brand reference on reopen/render.

Asset manifest proposal: root-relative path, SHA256, kind, size, dimensions/duration,
source, owner, license/consent, AI origin and review evidence if applicable. Reject
path traversal and symlink escape. User declaration is not legal verification or
AI SAFE. Root copying, hashes and provenance gates are not implemented by mockup.

Unknown schema/version/field/layout/font/transition/capability must fail closed;
never guess compatibility or auto-downgrade. Migration must be explicit. Changed
assets/template/brand/voice/tool capabilities invalidate dependent stages. Export
requires reviewed preview of the same compiled hash and engine/font, with an output
probe before atomic completion. T0 uses a memory revision counter to illustrate
stale/review invalidation only; no actual hash/save/resume or stage cache exists.

The following existing/planned distinction is based on the bounded audit recorded
in `PLAN_TEMPLATE_STUDIO.md`, not new runtime verification in this delivery:

| Capability | Existing evidence in plan audit | Studio status / gate |
|---|---|---|
| Storyboard scenes, contain/pad, concat, voice-file mux | `autodub/storyboard_renderer.py:98`, `:121` | Reuse planned; timing/probe/root gaps remain |
| Slideshow image looping and 30fps | `autodub/product_video.py:437` | Existing separate flow; reuse does not imply Studio support |
| Media path and finite timing checks | renderer `:20`, `:50` | Extend for manifests/source duration/tool evidence |
| Atomic storyboard JSON save and worker | `autodub_gui/storyboard_editor.py:24`, `:142` | Existing editor, not Studio snapshots/lifecycle |
| App tokens and SaaS brand form | tokens; `pages/brand_profile_page.py:10` | Colors reused in mockup; SaaS brand is not local snapshot |
| Gallery/slot validation/router/file browser | T0 static bundle | Mockup only; Qt UI not implemented |
| Template reader/compiler, snapshot/hash/resume | No existing Studio evidence | Planned T1; unknown capability blocked |
| Fixed media region + text/logo, exact timing/probe | Gaps in plan audit | Planned T2; real template render blocked |
| Local TTS adapter/consent for Studio | Not verified | Blocked; optional voice file only |
| Render/review/export MP4 for these templates | Not demonstrated | Planned T2–T4; T0 simulation never creates MP4 |
| Windows packaged, DPI, font, audio and UAT | No Studio candidate | Pending T4, no inherited approval from old baseline |

## Interaction/status contract

Four screens only: gallery → slots → brand/voice → preview/review. Navigation keeps
session drafts per template and one shared session brand. Required errors prevent
forward navigation; back remains available except while simulated loading. All
screens expose empty/missing/unsupported/loading/error/stale/ready via shell selector
and recovery/back actions. Scenarios illustrate states; selecting ready cannot make
missing inputs valid. Loading has explicit finish/stop, no fake percentage or worker.
Changes after preview clear review and mark stale; fresh simulation plus human review
is required before the simulated export interaction. Simulation export displays no
MP4/backend completion claim and makes no download. Actual local file pickers/data URLs
are session-memory only, no upload or network and no browser storage. Mockup-only
25 MB/file ceiling limits data-URL memory; this is not a production import limit.
Refresh/reset closes the draft; file reopening/persistence is not promised.

## Delivery checks and BA decisions

Executed: JS syntax/static checks; main Chromium headless click-through via file://
verified announcement selection, unsupported SVG rejection, local PNG, required fields,
brand navigation, simulated render/review/export, stale blocks export and selectable
empty/missing/unsupported/error states; zero pageerrors. Main fixed file-origin
object-URL sharing using in-memory data URLs after an actual failing browser run.
Screenshots inspected at 1366×900 and captured at 768×900; no claim of all layouts or
all media types tested. No Qt/FFmpeg/Windows DPI, measured contrast or real export
verification; this is not native application acceptance.

User đã chấp thuận baseline ba layout/slot/text-limit/contain/voice-file để làm T1.
Các kiểm nghiệm chưa thay thế bằng approval: text metrics thực, codec/alpha/timing,
resource budget, tương phản/DPI và trải nghiệm native cần hoàn tất ở T2–T4.
Không có claim ROI/speed. Các thay đổi vượt baseline phải báo rõ trước khi sửa;
không coi approval hợp đồng là nghiệm thu mọi trạng thái UI.
