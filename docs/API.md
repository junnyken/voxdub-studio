# API.md — control_server (VoxDub Studio)

Base: Fastify 5. Mọi route dưới `/v1/*`. Auth thiết bị: header
`Authorization: Bearer <deviceToken>` (JWT do `/v1/device/register` cấp).
Auth admin: header `X-Admin-Token`. Không có tài khoản người dùng — định danh
duy nhất là `fingerprint` (SHA-256 machine fingerprint, 64 hex).

Tài liệu này sinh từ đọc trực tiếp `src/routes/*.js` (2026-08-10, sau khi dựng
lại `src/models/` — xem `docs/TEST_LOG.md` mục V0). Sai lệch với code thật thì
code luôn đúng — báo lại để cập nhật file này.

## Quick Template suggestions — nền tảng local code, chưa rollout (08/12/2026)

Hai route mới dùng `requireDevice`, giới hạn body 8 KiB/rate 20 mỗi phút, reject unknown
fields. Mặc định tắt qua `ai.quick_suggestions.enabled`; giá đọc config admin
`credit.cost.assist.quick_template_suggestions`, không có giá mặc định/env.

- `POST /v1/ai/quick-suggestion-quotes`: body đóng
  `{task,user_id,input_sha256,scope_sha256,kinds}`; task là
  `quick_template_suggestions`, user_id là fingerprint thiết bị đang xác thực,
  kinds là tập text/order/crop. Trả quote server lưu: quoteId, task, user_id,
  hai hash, kinds, priceVox, maxChargeVox, expiresAt (epoch seconds, 5 phút).
  Thiếu toggle/giá hợp lệ không tạo quote. Hash là cam kết của client, không phải
  bằng chứng server đã xem/kiểm nội dung.
- `POST /v1/ai/quick-suggestions`: cùng binding trên cộng quoteId và consent đóng
  `{consentId,jobId,accepted:true,quote_sha256}`. Digest là SHA256 JSON compact
  recursive sorted keys của toàn bộ public quote. Kiểm identity/expiry/giá/scope,
  atomic consume và retry cùng job/consent; job khác xung đột.
  **Hiện chỉ trả 503 QUICK_EXECUTION_UNAVAILABLE**, `usage_status:not_sent`,
  `creditCharged:0` do không hề gọi provider/billing; không có gợi ý thành công giả.

Trước rollout cần provision/verify indexes quoteId unique, fingerprint/jobId partial
unique và purgeAt TTL; production chưa được chạy migration/index/config. Model mới
chưa có trong danh sách explicit của scripts/create-indexes.js. TTL không thay kiểm
expiry. Real provider, cap reservation/charge/reconciliation và Python/UI quote wiring
chưa hoàn thiện; không bật chức năng trả phí chỉ vì route báo giá đã có.

## `/v1/config` (không cần token)

### `GET /v1/config/app`
App gọi lúc khởi động để biết trạng thái vận hành + đơn giá công khai.

Response 200:
```json
{
  "creditEnabled": true,
  "maintenanceMode": false,
  "maintenanceMessage": "",
  "minAppVersion": "3.0.0",
  "forceUpdateVersion": "",
  "maxSegmentsPerRequest": 120,
  "pricing": { "segmentBase": 10, "segmentAutoTranslate": 2, "metadata": 20 },
  "webUrl": "http://localhost:3001",
  "serverVersion": "3.16.1"
}
```

`serverVersion` lấy từ `control_server/package.json` qua `src/version.js` (C54)
— trước đây là chuỗi gõ tay đứng yên ở `3.0.0` trong khi máy chủ đã deploy 48
lượt. `minAppVersion` là chuyện KHÁC (ngưỡng buộc nâng cấp, nằm trong config
động), đừng lẫn hai con số này.

### `GET /v1/config/visual-direction-catalog` (mini-spec I2, thêm 2026-09-22)
Từ điển chỉ đạo hình ảnh — **chỉ đọc**, không cần token. Sinh ra để I3
(`scene_director`, CHƯA làm) có một danh sách hữu hạn để chọn, thay vì để mô
hình tự nghĩ ra thuật ngữ điện ảnh mà khâu ghép hình không dựng được.

Không cần token vì cùng loại với `GET /config/app`: vốn từ sản phẩm, không có
khoá, không có lời nhắc mô hình, không có dữ liệu thiết bị nào. **Không có
cửa ghi** — I2 chưa lưu lựa chọn nào; đó là việc của I3/I4.

Response 200 (rút gọn):
```json
{
  "catalog_version": 2,
  "groups": [
    { "id": "transition", "label_vi": "Chuyển cảnh", "description_vi": "…",
      "values": [
        { "id": "fade_nhe", "label_vi": "Mờ chồng nhẹ", "description_vi": "…",
          "recommended_for": ["proof"], "avoid_when": ["…"],
          "prompt_hint_vi": "…", "render_mode": "supported",
          "h4_mapping": { "implementation": "product_video.ghep_anh_nguoi_dung",
                          "parameters": { "kieu_chuyen": "mo_chong" } } }
      ] }
  ]
}
```

Sáu nhóm cố định: `shot` · `composition` · `motion` · `pacing` · `transition`
· `lighting_color`. Mỗi mục có đúng một trong hai trạng thái:

* `supported` — khâu ghép hình của H4 làm được THẬT, và `h4_mapping` trỏ vào
  hàm + tham số có thật (v2 có 7 mục: giữ hình tĩnh, và sáu kiểu chuyển cảnh
  cắt thẳng · mờ chồng · tan dần · trượt trái · trượt lên · mở vòng — cả sáu
  đã đo trên video 5 cảnh có giọng đọc thật, xem `docs/TEST_LOG.md`);
* `advisory_only` — **chỉ là gợi ý lúc chọn/chụp ảnh**, `h4_mapping` luôn
  `null`. Không bao giờ được gửi xuống như lệnh dựng.

Ràng buộc đã được ép ở tầng dữ liệu (`services/visual-catalog.service.js`,
soi lúc dựng máy chủ — dữ liệu sai thì máy chủ **không khởi động**): không
mục nào được mang tham số thời gian (thời lượng cảnh chỉ do giọng đọc thật
quyết định — D1), nhóm `pacing` chỉ được `advisory_only`, và các khả năng bị
cấm (drone, dolly zoom, rack focus, whip pan, sinh video bằng AI…) không lọt
vào được.

## `/v1/device`

### `POST /register` (không cần token — đây là bước lấy token)
Body: `{ fingerprint (64 hex, required), name?, appVersion? }`
Response: `{ token, isNew, device: {fingerprint,name,balance,status,firstSeenAt}, creditEnabled }`
Lỗi: `400 BAD_FINGERPRINT`, `403 DEVICE_BLOCKED`.

### `GET /me` (token)
Response: `{ device: {...publicView, balance}, creditEnabled }`

### `POST /refresh` (token)
Response: `{ token, device }`

### `POST /activate` (token)
Body: `{ code (8-40 ký tự, required) }`
Response: `{ vox, balanceAfter, keyCode, alreadyActivated }`
Lỗi: `400 BAD_KEY_FORMAT`, `403 DEVICE_BLOCKED`, `404 KEY_NOT_FOUND`,
`404 DEVICE_NOT_FOUND`, `409 KEY_REVOKED`, `409 KEY_ALREADY_USED`.

### `GET /balance` (token)
Response: `{ balance, creditEnabled }`

### `GET /history?page&limit` (token)
Response: `{ items: [{delta,balanceAfter,type,description,createdAt,metadata}], total, page, limit }`

### `POST /estimate` (token)
Body: `{ sentences (int, default 0), autoTranslate? (bool), metadata? (bool) }`
Response: `{ estimated, balance, sufficient, creditEnabled }`

## `/v1/holds` (mọi route cần token)

### `POST /` — tạo hold (idempotent theo `holdId`)
Body: `{ holdId (8-100 ký tự, required), sentences (1-20000, required), videoDurationS?, autoTranslate? (default true), metadata? (default true) }`
Response: `{ hold: {holdId,status,estimatedVox,usedVox,usage,expiresAt,autoCommitted,meta,encKeyHex}, balance, created }`
Lỗi: `402 INSUFFICIENT_CREDIT` (kèm `balance`,`required`), `403 HOLD_FORBIDDEN`,
`409 HOLD_FINISHED`, `409 HOLD_CONFLICT`, `409 HOLD_DISABLED`.

### `GET /:holdId`
Response: `{ hold (kèm encKeyHex nếu active/committed), balance }`
Lỗi: `404 HOLD_NOT_FOUND`.

### `POST /:holdId/commit` — chốt hold (idempotent)
Response: `{ committed, replayed, usedVox, chargedVox, balance, encKeyHex, autoCommitted }`
Lỗi: `404 HOLD_NOT_FOUND`, `409 HOLD_FINISHED`.

## `/v1/brand-profiles` (mọi route cần token — mini-spec H1, docs/PLAN.md)

Hồ sơ brand: nền tảng cho các tác vụ viết lại kịch bản/dựng video tự động
(chưa làm). MỘT thiết bị (không có khái niệm "tài khoản" tách rời — xem
`docs/ARCH.md` §3) có thể tạo NHIỀU hồ sơ, mỗi hồ sơ độc lập, cách ly theo
`ownerDeviceId` lấy TỪ token — không nhận từ client. Không có đường đọc/ghi
nào cho thiết bị khác thấy hồ sơ không phải của nó.

### `GET /` — danh sách hồ sơ của thiết bị đang gọi
Response: `{ data: [{id,tenBrand,moTaSanPham,doiTuongKhach,toneGiong,usp,rangBuocKhongDuocNoi,createdAt,updatedAt}] }`

### `POST /` — tạo hồ sơ mới
Body: `{ tenBrand (1-120 ký tự, required), moTaSanPham?, doiTuongKhach?, toneGiong?, usp?, rangBuocKhongDuocNoi (mảng chuỗi, BẮT BUỘC có mặt — có thể rỗng) }`.
`rangBuocKhongDuocNoi` bắt buộc CÓ MẶT (không bắt buộc có nội dung) — Constraint
2 của H1: người gọi phải đi qua bước hỏi ràng buộc, thiếu key này → `400`
(schema chặn trước cả handler).
Response: `201` kèm hồ sơ vừa tạo (cùng khuôn `GET /`, không có `ownerDeviceId`).

### `PUT /:id` — sửa hồ sơ (chỉ khi thuộc đúng thiết bị đang gọi)
Body: giống `POST /`. Response: hồ sơ sau khi sửa.
Lỗi: `404 KHONG_THAY_HO_SO` — dùng CHUNG một mã cho "không tồn tại" và
"tồn tại nhưng của thiết bị khác", cố ý không tiết lộ hồ sơ của thiết bị
khác có tồn tại hay không.

### `DELETE /:id` — xoá hồ sơ (chỉ khi thuộc đúng thiết bị đang gọi)
Response: `{ ok: true }`. Lỗi: `404 KHONG_THAY_HO_SO` (cùng lý do trên).

## `/v1/flow-blueprints` (mọi route cần token — mini-spec H2, docs/PLAN.md)

Phân tích cấu trúc một video tham khảo: đọc VAI TRÒ KỂ CHUYỆN từng đoạn
(hook/nêu vấn đề/bằng chứng/cao trào/kêu gọi hành động…), KHÔNG BAO GIỜ trả
về transcript/caption gốc nguyên văn (chặn bằng mã ở `parseFlowBlueprintResult`,
xem `docs/MINI-SPEC_H2_Viral_Flow_Blueprint.md`). Video download + ASR + OCR
chạy TRÊN MÁY NGƯỜI DÙNG (`autodub.flow_blueprint.trich_bang_chung`, dùng
`read_text_regions()` của H2a — KHÔNG dùng `detect_text_regions()`); route
này CHỈ nhận bằng chứng đã trích, gọi mô hình phân tích MỘT lượt tổng hợp
(không phải job nền — không có xử lý nặng ở server), rồi lưu kết quả. Cùng
quy ước cách ly theo `ownerDeviceId` như `/v1/brand-profiles`.

### `GET /` — danh sách Flow Blueprint của thiết bị đang gọi
Response: `{ data: [{id,sourceType,sourceReference,status,languageSourceDetected,analysisLanguage,evidenceSummary,samplingPolicyUsed,beats,userReviewNote,createdAt,updatedAt}] }`
— mỗi `beat`: `{startS,endS,beatType,narrativeFunctionVi,pacingNoteVi,overlayPatternAbstractVi,spokenPatternAbstractVi,evidenceStatus}`.
`beatType` ∈ vocabulary ĐÓNG (`hook,problem_context,tension,proof,demonstration,payoff,twist,objection,cta,transition,unknown`);
`evidenceStatus` ∈ `no_text,unconfirmed,unavailable,failed,ok`.

### `GET /:id` — một Flow Blueprint (chỉ khi thuộc đúng thiết bị đang gọi)
Response: cùng khuôn một phần tử của `GET /`. Lỗi: `404 KHONG_THAY_BLUEPRINT`.

### `DELETE /:id` — xoá (chỉ khi thuộc đúng thiết bị đang gọi)
Response: `{ ok: true }`. Lỗi: `404 KHONG_THAY_BLUEPRINT`.

### `POST /` — trích bằng chứng đã chạy ở client, gọi mô hình phân tích, lưu kết quả
Body: `{ jobId (idempotent, 8-100 ký tự), sourceType ("url"|"file"), sourceReference (≤2000 ký tự), languageSourceDetected?, samplingPolicyUsed?, evidenceSummary?, transcript? ([{start_s,end_s,text,status?}], ≤400 mục), ocrEvidence? (cùng khuôn, ≤400 mục), holdId? }`.
`transcript`/`ocrEvidence` CHỈ dùng tạm để gọi mô hình — KHÔNG lưu lại thô
(Constraint/Scope B của H2). Giá lấy từ `credit.cost.assist.viral_flow_blueprint`
(mặc định 8 Vox, giá khởi điểm — xem FEATURES.md §3.5), trừ SAU KHI phân
tích xong (cùng khuôn `precheck`/`charge` các tác vụ AI khác).
Response: `201` kèm Flow Blueprint vừa lưu + `creditCharged`/`balanceAfter`
(cùng khuôn `GET /:id`).
Lỗi: `402 INSUFFICIENT_CREDIT` (thiếu Vox, KHÔNG tạo bản ghi, KHÔNG trừ tiền);
`429 DAILY_LIMIT`; `503 AI_UNAVAILABLE` (mô hình lỗi/không sẵn sàng, KHÔNG tạo
bản ghi, KHÔNG trừ tiền); `503 MAINTENANCE`.

**Hạn mức ngày (thêm 10/09)**: `/v1/flow-blueprints` và `/v1/brand-scripts`
gọi thẳng cổng trợ lý chứ không đi qua `/v1/ai/assist`, nên trước đó **thiếu
hẳn lớp chặn chi phí thứ 3** — rate-limit theo phút chỉ chặn được người bấm
dồn dập, không chặn được một vòng lặp hỏng chạy cả ngày. Nay cả hai đều kiểm
`assist.daily.limit` (và `assist.daily.limit.<task>` nếu có), kiểm TRƯỚC khi
chạm tới ví tiền và trước khi gọi mô hình.

**Dấu vân tay bằng chứng (mini-spec H2c)**: bản ghi có thêm trường nội bộ
`evidenceFingerprint` — băm MỘT CHIỀU của transcript/OCR nguồn, dựng ngay lúc
tạo rồi bằng chứng thô vẫn bị bỏ như cũ (Scope B không đổi: máy chủ vẫn không
giữ câu chữ nguyên văn). Trường này **KHÔNG có trong bất kỳ response nào** —
đưa băm ra cho client là biến nó thành máy dò đoán câu nguồn. `GET /` cũng
loại nó khỏi truy vấn. H3 dùng nó để kiểm kịch bản brand mới có trùng câu chữ
video gốc không; nó chỉ ra được cụm trong kịch bản MỚI, **không** trưng ra
được cụm gốc bên nguồn.

**Ghi chú khoảng trống đã biết**: entity có trường `userReviewNote` (Scope E
của mini-spec nhắc tới việc cho người dùng ghi chú lên beat) nhưng bản đặc tả
KHÔNG liệt kê endpoint sửa trường này trong hợp đồng API (chỉ có 4 route
trên) — cố ý CHƯA thêm `PATCH`/`PUT` để tránh mở API ngoài phạm vi đã chốt;
trang **Phân tích cấu trúc video tham khảo** (`autodub_gui`) hiện chỉ HIỂN
THỊ, không có ô sửa `userReviewNote`. Xem `docs/MINI-SPEC_H2_Viral_Flow_Blueprint.md`.

## `/v1/brand-scripts` (mọi route cần token — mini-spec H3)

Viết kịch bản MỚI cho một thương hiệu, lấy nhịp kể chuyện từ một
`FlowBlueprint` (H2) và giọng điệu/USP/ràng buộc từ một `BrandProfile` (H1).
Cả hai tham chiếu phải thuộc ĐÚNG thiết bị đang gọi — máy chủ kiểm chéo cả
hai, không chỉ kiểm bản ghi mới.

**`status` CHỈ do engine tính, không có endpoint nào cho client đặt.** Sau khi
mô hình viết xong, máy chủ chạy hai lớp kiểm **thuần văn bản** (không gọi
thêm mô hình):
- **tuân thủ** — kịch bản có chứa cụm trong `rangBuocKhongDuocNoi` không;
- **nguyên gốc** — kịch bản có trùng câu chữ video nguồn không, đối chiếu qua
  `evidenceFingerprint` (băm một chiều, mini-spec H2c).

Bảng ưu tiên: có đoạn nào `flagged`/`violated` ⇒ **cả kịch bản** `blocked`;
không có nhưng có đoạn chưa kiểm được ⇒ `unconfirmed`; tất cả sạch ⇒ `ready`.

`flaggedExcerpt` chỉ chứa cụm **trong kịch bản mới**. Không có cụm gốc bên
nguồn: bằng chứng nguồn lưu dạng băm một chiều, không đọc ngược ra chữ được.
`complianceExcerpt`/`complianceRule` thì có đủ chữ cả hai phía vì ràng buộc do
chính người dùng nhập.

### `GET /` — danh sách kịch bản của thiết bị đang gọi
Response: `{ data: [{id,flowBlueprintId,brandProfileId,status,originalityCheckVersion,beats,createdAt,updatedAt}] }`
— mỗi `beat`: `{beatType,voiceoverTextVi,captionSuggestionVi,visualBriefVi,originalityFlag,flaggedExcerpt,lyDoChuaKiem,complianceFlag,complianceExcerpt,complianceRule}`.
`originalityFlag` ∈ `clear|flagged|unconfirmed`; `complianceFlag` ∈ `clear|violated`;
`lyDoChuaKiem` ∈ `khong_co_dau_van_tay|khac_phien_ban|day_tran|bang_chung_khong_du|""`.

Kịch bản `ready` được duyệt bằng **phiên bản bộ kiểm CŨ** hơn phiên bản hiện
tại sẽ trả về `unconfirmed` khi đọc lại (bản ghi trong DB giữ nguyên lịch sử).
Một script duyệt bằng luật cũ mà `ready` vĩnh viễn là nói dối người dùng.

### `GET /:id` — một kịch bản. Lỗi: `404 KHONG_THAY_KICH_BAN`
### `DELETE /:id` — xoá. Response `{ ok: true }`

### `POST /` — sinh kịch bản mới
Body: `{ jobId (idempotent, 8-100 ký tự), flowBlueprintId, brandProfileId, holdId? }`.
Giá `credit.cost.assist.brand_script_rewrite` (mặc định 12 Vox), trừ SAU KHI
viết xong.
Response `201` kèm kịch bản + `creditCharged`/`balanceAfter`.
Lỗi: `404 KHONG_THAY_BLUEPRINT` / `404 KHONG_THAY_HO_SO` (không tồn tại HOẶC
của thiết bị khác — dùng chung mã, cố ý không tiết lộ);
`400 HO_SO_BRAND_THIEU` kèm mảng `thieu` (hồ sơ brand chưa đủ `moTaSanPham`/
`doiTuongKhach`/`toneGiong`/`usp` — máy chủ **cố ý không tự bịa** phần thiếu,
và KHÔNG gọi mô hình khi thiếu); `400 BLUEPRINT_RONG`;
`402 INSUFFICIENT_CREDIT`; `429 DAILY_LIMIT`; `503 AI_UNAVAILABLE`;
`503 MAINTENANCE`.

### `POST /:id/regenerate-beat` — viết lại MỘT đoạn
Body: `{ jobId, beatIndex (≥0), holdId? }`.
Chỉ thay đúng đoạn được yêu cầu, nhưng **chạy lại cả hai lớp kiểm cho TOÀN BỘ
kịch bản** — đoạn mới có thể vô tình trùng với bằng chứng mà một đoạn khác (đã
từng sạch) không hề đụng tới; chỉ kiểm đoạn vừa sửa sẽ tạo ra trạng thái "nửa
vá" trông sạch nhưng chưa từng được xác nhận lại toàn bộ. Vì vậy trạng thái
trả về có thể đổi ở đoạn khác.
Lỗi: `400 DOAN_KHONG_TON_TAI`; `409 NGUON_DA_MAT` (Flow Blueprint hoặc hồ sơ
brand gốc đã bị xoá — kịch bản bị hạ về `unconfirmed`, KHÔNG được giữ `ready`
vì không còn gì để kiểm lại).

### `POST /:id/visual-direction` — bản chỉ đạo hình ảnh (mini-spec I3, thêm 2026-09-22)
Sinh chỉ đạo hình ảnh cho **CẢ kịch bản bằng MỘT lượt gọi mô hình** (kịch bản
tới 40 đoạn; gọi từng đoạn là nhân giá lên 40 lần cho cùng một việc).

Body: `{ jobId, holdId? }` — không nhận gì khác. Vốn từ (danh sách mã hợp lệ)
do **máy chủ** đọc từ từ điển chỉ đạo hình ảnh rồi đưa vào lời nhắc; máy khách
không gửi và không được mở rộng nó.

Response 201: `{ id, catalogVersion, taoLuc, soGoiY, soMayDungDuoc, laCu,
kichBanDaDoi, catalogDaDoi, catalogVersionHienTai, doan: [{ thuTu, lyDo,
chon: [{ nhom, ma, nhan, laGoiY }] }], jobId, creditCharged, balanceAfter }`.

`laGoiY` **do máy chủ tính từ từ điển**, không phải do mô hình khai: `true` =
gợi ý cho người khi chọn/chụp ảnh (máy không tự làm được), `false` = khâu ghép
hình dựng được. Máy khách chỉ hiển thị, không được tự suy.

Billing: `credit.cost.assist.scene_director` (mặc định **5 Vox**, giá khởi
điểm). Cùng bốn lớp chặn chi phí của cổng trợ lý.

Lỗi:
| Mã | HTTP | Nghĩa |
|---|---:|---|
| `KHONG_THAY_KICH_BAN` | 404 | không có, hoặc thuộc thiết bị khác |
| `KICH_BAN_CHUA_SAN_SANG` | 409 | kịch bản chưa `ready` — chặn **trước** khi gọi mô hình, **không trừ Vox** |
| `NGUON_DA_MAT` | 409 | hồ sơ brand gốc đã bị xoá |
| `CHI_DAO_SAI_TU_DIEN` | 502 | mô hình trả mã không có trong từ điển / hai mã cùng nhóm / mang tham số thời gian ⇒ **huỷ cả lượt, KHÔNG trừ Vox**, kèm `chiTiet` (tối đa 5 dòng). Máy chủ cố ý **không** "sửa cho gần đúng" |
| `CHUA_CO_NOI_GOI_TRO_LY` | 503 | chưa cắm nhà cung cấp vai `assist` (xem `POST /assist`) |

### `GET /:id/visual-direction`
Bản đã lưu. `404 CHUA_CO_CHI_DAO` nếu kịch bản chưa có bản nào — đây là trạng
thái bình thường, không phải lỗi.

`laCu: true` khi kịch bản đã đổi lời (`kichBanDaDoi`) hoặc từ điển đã lên đời
(`catalogDaDoi`) kể từ lúc tạo. Máy chủ **không tự xoá và không tự chạy lại** —
chạy lại là tiêu tiền của người dùng cho việc họ chưa yêu cầu.

## `/v1/ai` (mọi route cần token, chặn khi `maintenance.mode`)

Nguyên tắc chung 4 route dưới: idempotent theo `jobId` (retry an toàn, không
tính phí lại) → kiểm trần cứng → kiểm số dư/hold → gọi model → trừ credit
(chỉ khi model trả về thành công) → lưu `JobResult` + ghi `UsageLog`. Response
KHÔNG BAO GIỜ chứa tên provider/model/token/chi phí nội bộ.

**`targetLang` (mini-spec V15, thêm 2026-08-11)** — `/translate`, `/analyze`,
`/review` giờ nhận `targetLang` (2-3 ký tự thường, vd `"vi"`/`"en"`, mặc định
`"vi"` — **0 regression** cho client cũ không gửi field này). BUG THẬT đã
sửa: trước đây KHÔNG có field này, prompt hardcode dịch sang tiếng Việt bất
kể client đang lồng tiếng ngôn ngữ nào — lồng tiếng tiếng Anh (mini-spec
V8/V11) qua SaaS thực chất vẫn nhận về tiếng Việt (field `text_vi` thay vì
`text_en` client đang tìm). Field response đổi theo: `text_<targetLang>`,
không còn cố định `text_vi`. Xem `docs/TEST_LOG.md` mục V15.

### `POST /translate`
Body: `{ jobId, holdId?, sourceLang? (default zh-CN), targetLang? (default vi), cpsBudget? (4-40, default 12.5), segments: [{id,text,duration?,max_chars?}], prevContext?, context?: {videoTitle,domain,context,pronouns,glossary,styleNotes} }`
Response: `{ jobId, segments: [{id,text_<targetLang>}], creditCharged, balanceAfter }`
Lỗi: `400 BATCH_TOO_LARGE`, `400 SEGMENT_TOO_LONG`, `402 INSUFFICIENT_CREDIT`,
`503 AI_UNAVAILABLE`/khác (kèm `retryAfter`).

### `POST /analyze`
Body: `{ jobId, holdId?, sourceLang?, targetLang?, videoTitle?, lines: string[] (max 400) }`
Response: `{ jobId, analysis: object|null, creditCharged, balanceAfter }` — lỗi
model KHÔNG throw ra ngoài, trả `analysis: null, creditCharged: 0` (bước phụ
trợ, không được chặn luồng dịch chính).

### `POST /review`
Body: `{ jobId, holdId?, sourceLang?, targetLang?, cpsBudget?, context?, items: [{id,reason(enum cjk|over_budget|too_short),text,current,duration?,max_chars?,neighbors?}] (max 60) }`
Response: `{ jobId, segments: [{id,text_<targetLang>}] (chỉ câu sửa được), creditCharged, balanceAfter }`

### `POST /generate-post`
Body: `{ jobId, holdId?, scriptOriginal (max 20000), scriptVi (max 20000), videoTitle? }`
Response: `{ jobId, metadata: object, creditCharged, balanceAfter }`
Lỗi: `402 INSUFFICIENT_CREDIT`, `503 AI_UNAVAILABLE`.

### `POST /translate-subtitle` (mini-spec V14, thêm 2026-08-11)
Dịch phụ đề rời (`.srt`/`.vtt` độc lập, không gắn video nào đang lồng tiếng) —
TÁCH KHỎI `/translate` ở trên (payload đó gắn `duration`/`max_chars`/
`cpsBudget` cho ràng buộc tốc độ đọc TTS, không áp dụng cho phụ đề thuần).
Ngôn ngữ là mã **FLORES-200** (vd `"vie_Latn"`), KHÔNG phải khoá ngắn "vi"/"en"
như `/translate` — xem `autodub/text/flores200.py`.
Body: `{ jobId, holdId?, sourceFlores, targetFlores, sourceName?, targetName?, items: [{id,text}] }`
Response: `{ jobId, segments: [{id,text}], creditCharged, balanceAfter }`
Billing: mỗi dòng tính giá `credit.cost.segment.autotranslate` — KHÔNG cộng
`credit.cost.segment.base` (phần đó gắn xử lý ASR/dub segment, không áp dụng
ở đây).
Lỗi: `400 BATCH_TOO_LARGE`, `400 SEGMENT_TOO_LONG`, `402 INSUFFICIENT_CREDIT`,
`503 AI_UNAVAILABLE`/khác (kèm `retryAfter`).

### `POST /assist` (mini-spec V89, thêm 2026-08-19)
Cổng trợ lý đa tác vụ — MỘT cửa cho mọi việc cần mô hình ngôn ngữ. App gửi
**tên tác vụ**, KHÔNG gửi prompt: toàn bộ câu chữ hướng dẫn mô hình nằm ở
`control_server/src/prompts/assist.js`, nên sửa chúng hay đổi mô hình không
cần phát hành lại bản `.exe`.

Body: `{ jobId, task, holdId?, input: object }`
`task` ∈ `music_suggest` | `explain_error` | `video_summary` |
`character_name` | `series_glossary` | `tighten_line` | `packaging_check` —
sai tên bị chặn ngay ở tầng schema (`400 FST_ERR_VALIDATION`), trước cả xác
thực và ví tiền.

`input` theo từng tác vụ:
| task | input | trần ký tự |
|---|---|---|
| `music_suggest` | `{transcript, videoTitle?}` | 4000 |
| `explain_error` | `{message, step?}` | 2000 |
| `video_summary` | `{transcript, videoTitle?}` | 8000 |
| `character_name` | `{lines, lineCount}` | 3000 |
| `series_glossary` | `{transcript, seriesName?}` | 8000 |
| `tighten_line` | `{line, needSeconds, roomSeconds, trimPercent}` | 1200 |
| `packaging_check` | `{note?}` + **2 ảnh** (gốc, mới) | 300 |
| `scene_continuity` | `{note?}` + **tối đa 6 ảnh** cảnh | 400 |
| `scene_script` | `{product?, scenes[]}` | 600 |
| `doc_chu_khung_hinh` | `{soAnh}` + **tối đa 6 khung hình** | 200 |

`doc_chu_khung_hinh` (mini-spec H2b) là tác vụ DUY NHẤT trả khuôn khác:
`results: [{anh, dong[]}]` — mỗi mục là một khung hình, `dong` là các dòng chữ
đọc được theo thứ tự trên→dưới, `dong: []` nghĩa là **khung đó không có chữ**
(câu trả lời hợp lệ, không phải lỗi). LUÔN trả đủ `soAnh` mục theo đúng thứ tự
`1..soAnh`, kể cả khung mô hình bỏ sót — khuyết một mục là lệch ánh xạ
khung↔chữ của mọi khung phía sau mà không có tín hiệu nào để phát hiện.
Giá tính theo **lượt gọi**, không nhân theo số khung.

`images: [{mimeType, data}]` (base64, tối đa 6 ảnh ở tầng schema, trần riêng
từng tác vụ do cổng trợ lý ép; **tổng mọi ảnh ≤ 3,2 MB** — vượt trả
`413 ANH_QUA_NANG`, đặt dưới `bodyLimit` 4 MB để lỗi còn nói được lý do) chỉ
nhận ở tác vụ khai `nhanAnh`. Gửi ảnh vào tác vụ chỉ-chữ trả `400
TASK_KHONG_NHAN_ANH` — im lặng bỏ ảnh đi thì người gọi tưởng mô hình đã nhìn.
Khoá nhớ đệm băm CẢ dữ liệu ảnh: đổi ảnh mà dùng lại phán quyết cũ là lỗ
hổng, không phải tối ưu.

**Phép thử nhìn ảnh (mini-spec C4).** Tác vụ có gửi ảnh chỉ chạy sau khi mô
hình của vai `assist` chứng minh được là nhìn được ảnh: máy chủ tự vẽ một PNG
chứa số bốn chữ số ngẫu nhiên và bảo mô hình đọc. Đọc sai trả
`503 MO_HINH_KHONG_NHIN_DUOC_ANH`; thử không được (lỗi mạng) trả
`503 KHONG_THU_DUOC_NHIN`. Kết quả ghi ở `AiProvider.visionOkAt`, hạn 7 ngày. Chấm **từng nơi gọi một**
(gọi thẳng, không qua fallback — fallback trả về nơi nào đáp được nên sẽ ghi
nhầm bản ghi), và lượt gọi thật chỉ chọn trong danh sách đã sàng.
Lý do: một phán quyết "đạt" từ mô hình chưa nhìn thấy ảnh là hỏng im lặng, và
hậu quả rơi xuống tài khoản bán hàng của người dùng.

Response: `{ jobId, task, results: [{value, reason}], creditCharged, balanceAfter, fromCache? }`
**`reason` là bắt buộc trong khuôn JSON** — giao diện hiện lý do cho người
dùng; kết quả thiếu `reason` bị loại và tính là `502 BAD_AI_RESPONSE`.

Billing: `credit.cost.assist.<task>` (mặc định: 2 Vox tác vụ ngắn, 5 Vox tác
vụ đọc cả transcript, `explain_error` = 0 và chạy cả khi hết Vox).
Chặn chi phí: danh sách tác vụ đóng → trần ký tự cắt trước khi gọi → hạn mức
NGÀY mỗi máy (`assist.daily.limit`, riêng từng tác vụ qua
`assist.daily.limit.<task>`) → giá theo tác vụ. Thêm nhớ đệm theo NỘI DUNG
(băm tác vụ + phiên bản prompt + input): bấm lại cùng câu hỏi trả
`fromCache: true`, `creditCharged: 0`.
Vai trò mô hình: **`assist`, và CHỈ `assist`** (mini-spec I1 bước 3,
22/09/2026). Trước đó, chưa cấu hình vai này thì lượt gọi âm thầm mượn mô
hình của vai `translate` — vẫn trả lời, vẫn trừ đúng giá tác vụ trợ lý, nhưng
phí mô hình phía máy chủ đắt hơn hàng chục lần và không có triệu chứng nào.
Đường rơi đó **đã bị đóng**.

Lỗi: `400` tên tác vụ sai · `401` thiếu/sai token thiết bị ·
`402 INSUFFICIENT_CREDIT` · `429 DAILY_LIMIT` · `502 BAD_AI_RESPONSE` ·
`503 AI_UNAVAILABLE` · `503 CHUA_CO_NOI_GOI_TRO_LY`.

**Hai mã 503 là HAI ca khác nhau, đừng gộp khi xử lý:**

| Mã | Nghĩa | `retryAfter` | Máy khách nên làm gì |
|---|---|---|---|
| `AI_UNAVAILABLE` | nhà cung cấp lỗi/timeout/hết hạn mức | `30` | rơi về đường lui trên máy, thử lại sau |
| `CHUA_CO_NOI_GOI_TRO_LY` | **chưa ai cắm nhà cung cấp cho vai `assist`** | *(không có)* | KHÔNG thử lại — báo người dùng liên hệ quản trị viên. Thử lại chắc chắn ra đúng lỗi này cho tới khi có người thêm nơi gọi ở trang «Nơi gọi mô hình» |

Ba cửa trợ lý còn lại (`POST /v1/flow-blueprints`, `POST /v1/brand-scripts`,
`POST /v1/brand-scripts/:id/regenerate-beat`) trả **cùng mã và cùng câu** cho
ca thiếu nhà cung cấp.

Mọi nơi gọi phía app đều có đường lui chạy trên máy — hỏng ở đây không chặn
người dùng làm việc.

### `POST /product-scene` (mini-spec C1, thêm 2026-08-21)
Dựng lại ảnh sản phẩm trong một bối cảnh khác. Sinh ra để chống đúng án phạt
"quảng bá sản phẩm không nhất quán" của TikTok Shop, nên **chế độ mặc định là
giữ nguyên sản phẩm**, không phải chế độ sáng tạo.

Body: `{ jobId, image: {mimeType, data}, scene, mode?, note?, holdId? }`
`scene` ∈ `ban_go` | `bep_gia_dinh` | `nen_studio` | `gio_qua` | `ngoai_troi`
| `tay_cam` (xem `control_server/src/prompts/product_scene.js`; app có test
đối chiếu hai danh sách).
`mode` ∈ `SAFE` (mặc định) | `CONCEPT`. `SAFE` cấm mô hình đổi chữ trên nhãn,
màu, kiểu dáng, chất liệu, khối lượng, và cấm thêm huy hiệu/giải thưởng.
`CONCEPT` cho vẽ lại bao bì — ảnh ý tưởng, KHÔNG dùng đăng kèm hàng đang bán.

Response: `{ jobId, scene, mode, image: {mimeType, data}, creditCharged, balanceAfter }`

Billing: `credit.cost.image.scene` (30 Vox). Hạn mức: `image.daily.limit`
(60/máy/ngày) và `image.daily.limit.concept` (10) — **hạn mức CONCEPT kiểm
TRƯỚC** hạn mức chung, vì kiểm sau thì người dùng nhận thông báo sai lý do.
Vai trò mô hình: `image`, **không có vai dự phòng** — rơi về `translate` chỉ
sinh ra chữ, và một cửa "sinh ảnh" trả về chữ là hỏng âm thầm.

**Ba giao thức sinh ảnh (mini-spec C3).** "Chuẩn OpenAI" thống nhất ở phần
chữ nhưng KHÔNG thống nhất ở phần ảnh, nên `provider.type` chọn hẳn cách gọi:

| `type` | Cửa gọi | Ảnh gốc đi vào | Ảnh ra |
|---|---|---|---|
| `google` | `POST {base}/models/{model}:generateContent` | `contents[].parts[].inlineData` | `candidates[0].content.parts[].inlineData` |
| `openrouter_images` | `POST {base}/images` | `input_references[].image_url.url` (data URI) | `data[0].b64_json` |
| `openai_images` | `POST {base}/images/edits` (thân JSON) | `image` (data URI) | `data[0].b64_json` |
| `custom_images` | tự khai `imagePath` | tự khai trong `imageBodyTemplate` | tự khai `imageResponsePath` |

`custom_images` (mini-spec C4) để cắm nền tảng chưa có sẵn — Grok dùng được
ngay bằng `openai_images` với `baseUrl = https://api.x.ai/v1`. Chỗ điền trong
mẫu: `{{model}}`, `{{prompt}}`, `{{image_data_uri}}`, `{{image_base64}}`,
`{{image_mime}}`, `{{api_key}}`. **Mẫu bắt buộc chứa một trong hai chỗ điền
ảnh** — thiếu thì bị từ chối lúc lưu (`400 MAU_TU_KHAI_SAI`), vì mô hình sẽ
vẽ sản phẩm từ đầu thay vì dựng lại ảnh có sẵn.

`openai_compat` (`/chat/completions`) **không** sinh được ảnh; khai cặp
vai↔giao thức sai bị chặn ngay lúc LƯU nhà cung cấp
(`400 VAI_KHONG_HOP_GIAO_THUC`), không đợi tới lượt gọi đầu tiên.

Dùng `/images/edits` chứ không phải `/images/generations`: cửa sau không nhận
ảnh vào, nên sản phẩm trong ảnh ra sẽ do mô hình bịa hoàn toàn — đúng thứ
tính năng này sinh ra để chống. Mô hình trả về *đường dẫn* ảnh thay vì
base64 cũng được nói rõ thành một lý do riêng.
Lỗi: `400` bối cảnh lạ, `402 INSUFFICIENT_CREDIT`, `429 DAILY_LIMIT`,
`502 KHONG_SINH_DUOC_ANH` (mô hình trả chữ thay vì ảnh), `503 AI_UNAVAILABLE`,
`409 IMAGE_STAGE_OFF` / `409 IMAGE_STAGE_CALIBRATION` (mini-spec C2).

**Chốt chuyển pha (C2):** `image.scene.stage` ∈ `off` (mặc định) |
`calibration` (chỉ các máy trong `image.scene.calibration.devices`) |
`production`. Chốt kiểm TRƯỚC cả `replay` — cửa đóng thì không phục vụ nốt
kết quả cũ. Nấc lạ rơi về đóng. `runMode` ghi vào `UsageLog` do máy chủ đặt
theo nấc này, client không đặt được; bảng phán quyết xem ở
`GET /v1/admin/analytics/assist` (`phanQuyet`, `nacHienTai`, `xetDuyet`).

**Ghép video ngắn (mini-spec C6)** chạy HOÀN TOÀN trên máy người dùng
(`autodub/product_video.py`, ffmpeg tiến trình con) — không có cửa API nào,
vì máy chủ cố ý không giữ ảnh. Máy chủ chỉ trả nấc hiện tại qua
`GET /v1/config/app` (`imageSceneStage`); khâu ghép chỉ mở ở `production`.

**Cửa này KHÔNG tự kiểm tuân thủ.** Bên gọi phải gọi tiếp `POST /assist` với
`packaging_check` kèm cả ảnh gốc lẫn ảnh mới, và phán quyết đó đè lên `mode`
đã xin. `autodub/product_scene.py` làm đúng chuỗi này; ai gọi thẳng API mà bỏ
bước kiểm thì tự chịu rủi ro sàn.

### `POST /story-image` (mini-spec H4d, thêm 2026-09-10)
Vẽ ảnh **minh hoạ** cho một đoạn kịch bản, CHỈ TỪ CHỮ — không có ảnh gốc.

Cửa riêng, không phải một chế độ của `/product-scene`, vì cả hình dạng lượt
gọi lẫn luật tuân thủ đều khác. Ở đó có ảnh sản phẩm thật làm neo nên luật là
*"đừng đổi gì cả"*; ở đây không có neo nào nên luật là điều ngược lại:
**"đừng vẽ sản phẩm nào hết"** — không hộp/chai/lọ/túi/gói có nhãn, không
logo hay thương hiệu, không chữ hay số đọc được.

Body: `{ jobId, brief, holdId?, provider? }` — `brief` ≤ 400 ký tự, là
`visualBriefVi` của một đoạn kịch bản (prompt H3 đã cấm nó tả nhận dạng người).

Response: `{ jobId, image: {mimeType, data}, daKiem: false, creditCharged, balanceAfter }`

**`daKiem` LUÔN là `false`.** Cửa này cố ý không tự gọi bước kiểm: kiểm là một
lượt gọi mô hình riêng, gộp vào đây thì một lần hỏng mạng ở bước kiểm kéo mất
cả tấm ảnh đã trả tiền. Bên gọi phải gọi tiếp `POST /assist` với
`kiem_anh_minh_hoa` (1 ảnh, 3 Vox) — trả `DAT` | `CO_SAN_PHAM` — rồi đóng nhãn
AI-generated. `autodub/story_image.py` làm đúng chuỗi này.

Billing: `credit.cost.image.scene` (30 Vox, dùng chung với C1). Hạn mức
`image.daily.limit` đếm **GỘP** `product_scene` + `story_image`: đếm tách thì
hết trần ở đường này còn nguyên trần ở đường kia, tức trần 60 thành 120 mà
không ai quyết định điều đó.

**Cùng chốt chuyển pha C2** với `/product-scene` (`image.scene.stage`), kiểm
TRƯỚC cả `replay`. Không có cửa thứ hai lỏng hơn cho cùng một loại rủi ro.

Vận chuyển — khác `/product-scene` ở đúng chỗ nhận ảnh:

| `type` | Cửa gọi | Ảnh vào |
|---|---|---|
| `google` | `POST {base}/models/{model}:generateContent` | không có `inlineData` |
| `openrouter_images` | `POST {base}/images` | không có `input_references` |
| `openai_images` | `POST {base}/images/**generations**` | không |
| `custom_images` | tự khai `imagePath` | mẫu **không được** chứa `{{image_*}}` |

Với `custom_images`, phép kiểm mẫu **ngược hẳn** `/product-scene`: ở đó mẫu
BẮT BUỘC mang ảnh gốc, ở đây mẫu KHÔNG được đòi ảnh — không có ảnh nào để
điền, và thân yêu cầu sẽ mang nguyên chuỗi `{{image_data_uri}}` làm dữ liệu
ảnh. Một bản khai chỉ phục vụ được một trong hai việc; cần cả hai thì thêm hai
bản khai. Nơi gọi không dùng được bị loại kèm **lý do thật**, không phải câu
"chọn giao thức sinh được ảnh" chỉ sai đường.

Lỗi: `400` brief rỗng/quá dài, `402 INSUFFICIENT_CREDIT`, `429 DAILY_LIMIT`,
`502 KHONG_SINH_DUOC_ANH`, `503 AI_UNAVAILABLE` / `PROVIDER_MISCONFIGURED`,
`409 IMAGE_STAGE_OFF` / `409 IMAGE_STAGE_CALIBRATION`.

### `POST /v1/admin/providers/:id/test-now` (admin, mini-spec C5)
Gọi THẬT một lượt nhỏ nhất tới đúng nơi gọi đó, bằng ảnh máy chủ tự vẽ.
Vai `image` trả `{goiDuoc, coAnh, kieuAnh, kichThuocAnh}`; vai chữ trả
`{goiDuoc, nhinDuocAnh, docDuoc, soThat}`. **Không** tính hạn mức ngày,
**không** ghi vào sổ hiệu chỉnh, **không** dùng lại kết quả phép thử nhìn cũ,
và ghim đúng nơi đang thử (không rơi sang nơi khác qua fallback).

### `POST /v1/admin/devices/bulk` (admin, mini-spec C21)
Khoá / mở khoá / xoá NHIỀU máy một lượt.
Body: `{ fingerprints: string[], action: 'block'|'unblock'|'delete', reason?, xemTruoc? }`

`xemTruoc: true` trả về đúng những gì SẼ xảy ra mà **không đụng gì**:
`{ viec, soMay, conTien[], tongVox, khongThay[] }` — giao diện dùng nó để kể
tên từng máy còn số dư trước khi hỏi lần cuối.

Ba chốt: trần **200 máy** mỗi lượt (chống cú bấm "chọn tất cả" rộng hơn người
bấm tưởng) · chỉ nhận **danh sách vân tay tường minh**, không nhận bộ lọc để
tự quét (không có đường "xoá tất cả") · máy chọn mà không tìm thấy được **báo
ra** trong `khongThay`, không im lặng bỏ qua. Khoá kèm `tokenVersion += 1` nên
token cũ chết ngay. Một dòng nhật ký cho cả lượt, kèm danh sách vân tay.

### `GET /v1/admin/calibration/runs` · `POST /v1/admin/calibration/runs/:id/review` (admin, C5)
Liệt kê lượt hiệu chỉnh chờ soi (kèm `verdict` và `reason` bằng lời), và đánh
dấu đã soi: `{agree: boolean, note?}`. Số lượt **đã soi** — không phải số lượt
đã chạy — là điều kiện bật nấc `production`: `PUT /v1/admin/config/image.scene.stage`
trả `409 CHUA_DU_LUOT_SOI_TAY` khi chưa đủ 20 lượt đã soi.

### `GET /v1/admin/analytics/assist?days=7` (admin)
Bảng theo dõi cổng trợ lý: `{ days, tomTat, tacVu[], moHinh[], vaiTro[],
dungChungVaiDich, maLoi[], hanMucNgay }`. Gộp theo `assistTask` (không phải
`action` — mọi lượt trợ lý đều mang `action: "assist"`), theo mô hình và theo
mã lỗi. `dungChungVaiDich: true` nghĩa là còn lượt chạy bằng vai `translate`.

## `/v1/jobs` (mọi route cần token) — mini-spec V9 → V12, CHỈ stage Demucs

Không thay thế luồng local — TUỲ CHỌN thêm (`autodub.cloud_render`, GUI: ô
"Xử lý tách nhạc trên cloud" ở bước Nghe và chép lời). Chính sách dữ liệu:
file input/output XOÁ NGAY sau khi tải xong CẢ HAI stem (hoặc theo TTL
`cloud.render.ttl.hours`, mặc định 2 giờ, làm lưới an toàn dự phòng).

V12 BREAKING CHANGE so với V9: job xử lý BẤT ĐỒNG BỘ thật (trước đây `POST
/jobs/demucs` giữ HTTP mở tới khi Demucs chạy xong — không chịu được video
dài, timeout HTTP). Xem docs/PLAN.md mục V12 "Audit Before Build" cho lý do
an toàn để đổi contract ngay bây giờ.

### `POST /jobs/demucs` — nộp job, TRẢ VỀ NGAY (không đợi xử lý)
Multipart, field `file` (audio, tối đa 200 MB).
Response: `{ jobId, status: "queued", async: true, balanceAfter }` — client
PHẢI tự poll `GET /jobs/:jobId` tới khi `status` là `"done"`/`"failed"`.
Lỗi: `400 NO_FILE`/`EMPTY_FILE`, `402 INSUFFICIENT_CREDIT`, `409 CLOUD_RENDER_DISABLED`,
`413 UPLOAD_TOO_LARGE` (V44 — vượt 200 MB).
Trừ Vox theo `credit.cost.cloud.demucs` (mặc định 50) NGAY LÚC NỘP — job đã
được máy xử lý nhận rồi mới hỏng thì KHÔNG hoàn (đã tốn tài nguyên thật).
**V50 thu hẹp chính sách này**: job nằm `queued` quá
`cloud.render.queue.stale.minutes` (mặc định 15) mà KHÔNG máy xử lý nào nhận
→ tự chuyển `failed` **và hoàn lại đủ số Vox**. Trước V50 không sweeper nào
đụng tới trạng thái `queued`: khách trả tiền, job nằm im vĩnh viễn, không cả
một dòng lỗi. Ranh giới: trừ tiền cho việc đã làm là hợp lý, trừ tiền cho
việc chưa từng bắt đầu thì không.

> ⚠️ **Hiện chưa có máy xử lý render nào được triển khai** (2026-08-17) — mọi
> job gửi vào đây sẽ đi đúng đường hoàn phí ở trên sau 15 phút. Chủ dự án cần
> quyết: triển khai worker, hoặc tắt `cloud.render.enabled`.
**V44 đổi THỨ TỰ bên trong** (không đổi contract): file được ghi xuống đĩa
theo dòng TRƯỚC, trừ Vox SAU. Trước đây trừ tiền trước rồi mới ghi file —
an toàn chỉ vì route đã chặn file quá cỡ từ đầu bằng `toBuffer()`; khi nhận
theo dòng thì lỗi 413 chỉ lộ ra giữa chừng, nên thứ tự cũ sẽ thành bẫy trừ
tiền cho upload không bao giờ thành job. Upload hỏng nay KHÔNG trừ Vox.

### `GET /jobs/:jobId`
Response: `{ jobId, stage, status, error?, creditCharged, expiresAt }`.
`status`: `queued` → `running` (worker đã nhận, xem `/internal/jobs/claim`)
→ `done`/`failed`. `running` quá lâu không thấy heartbeat (mặc định 5 phút,
`cloud.render.heartbeat.stale.minutes`) tự chuyển `failed` — worker chết
giữa chừng không treo job mãi.

### `GET /jobs/:jobId/result/:stem` (`stem` = `vocals` | `no_vocals`)
Trả file `.wav` (`Content-Disposition: attachment`). Sau khi CẢ HAI stem đã
được tải, server tự xoá thư mục job.
Lỗi: `400 BAD_STEM`, `404 NOT_FOUND`/`RESULT_NOT_FOUND`, `409 NOT_READY`,
`410 RESULT_EXPIRED` (đã bị dọn — tải trước đó hoặc quá TTL).

## `/internal/jobs` (header `X-Worker-Token`, KHÔNG dưới `/v1`) — mini-spec V12

API nội bộ cho `control_server/worker/render_worker.py` (container Python
riêng, torch+demucs) — poll job, báo tiến độ, trả kết quả. KHÔNG bao giờ gọi
từ client thiết bị/website; secret riêng (`WORKER_INTERNAL_TOKEN`) tách hẳn
khỏi token thiết bị và `ADMIN_TOKEN`.

### `POST /internal/jobs/claim` — `{ workerId }`
Nhận 1 job `queued` cũ nhất (FIFO, atomic). Response:
`{ job: { jobId, stage, inputPath, vocalsPath, noVocalsPath } | null }`.

### `POST /internal/jobs/:jobId/heartbeat` — `{ workerId }`
Báo còn sống trong lúc xử lý dài. `409 JOB_NOT_OWNED` nếu sweeper đã coi job
là chết (heartbeat quá trễ) và chuyển `failed` rồi — worker dừng xử lý.

### `POST /internal/jobs/:jobId/complete` — `{ workerId, resultPaths: {vocals, no_vocals} }`
### `POST /internal/jobs/:jobId/fail` — `{ workerId, error }`
Cả hai `409 JOB_NOT_OWNED` nếu `workerId` không khớp worker đang giữ job.

## `/v1/config` — bổ sung mini-spec V12
`GET /config/app` giờ có thêm `cloudRenderEnabled: bool` và
`pricing.cloudRenderDemucs: number` — GUI đọc TRƯỚC khi cho bật ô "Xử lý
trên cloud" để hiện đúng giá (guardrail 4 của V12, không trừ Vox rồi mới báo).

## `/v1/telemetry` (mọi route cần token) — mini-spec V13

Trạng thái tiến trình lồng tiếng — CHỈ gửi khi client ở chế độ SaaS
(`saas_client.is_configured()==True`, guardrail 5, xem
`autodub/telemetry.py`). Banner minh bạch (`autodub_gui/first_run.py`,
`help_page.py`) đã cập nhật nói rõ việc này TRƯỚC KHI tính năng gửi bất kỳ
dữ liệu thật nào (guardrail 1).

### `POST /telemetry/pipeline-event`
Body: `{ runId, status: "started"|"completed"|"failed", stage, errorStage? }`.
`stage` phải là 1 trong `autodub.progress.STEPS` (acquire/extract/separate/
asr/translate/tts/merge_audio/merge_video/content/done). `fingerprint` lấy
từ token đã xác thực, KHÔNG đọc từ body. Upsert theo `(fingerprint, runId)`
— gọi nhiều lần với `status:"started"` chỉ cập nhật `stage`/`updatedAt`
(điểm dừng mới nhất), KHÔNG tạo document mới.

**Guardrail 2 — chặn nội dung THẬT, không chỉ quy ước**: field nào ngoài
`runId`/`status`/`stage`/`errorStage` đều bị từ chối `400 FORBIDDEN_FIELD`
— server validate nghiêm, không âm thầm bỏ qua field lạ. Event KHÔNG BAO
GIỜ được chứa nội dung video/transcript/audio/đường dẫn file.

Lỗi: `400 BAD_RUN_ID`/`BAD_STATUS`/`BAD_STAGE`/`FORBIDDEN_FIELD`.

## `/v1/billing` (không cần token thiết bị — public storefront)

### `GET /packages`
Response: `{ packages: [{id,label,vnd,vox,bonus,totalVox,popular}], custom: {enabled,voxPerVnd,vndPerVox,minVnd,maxVnd,stepVnd}, creditEnabled }`

### `POST /orders`
Body: `{ packageId? | amountVnd?, email? }`
Response: `{ orderCode, amountVnd, vox, packageId, packageLabel, status, keyCode:'', createdAt, expiresAt, paidAt, accessToken, payment: {checkoutUrl,qrCode,amount,description} }`
`accessToken` chỉ trả về **đúng một lần** ở đây — trình duyệt phải tự lưu.
Lỗi: `404 PACKAGE_NOT_FOUND`, `400 AMOUNT_TOO_LOW`/`AMOUNT_TOO_HIGH`,
`409 CREDIT_DISABLED`, `503 PAYMENT_GATEWAY_ERROR`.

### `GET /orders/:orderCode?token=`
Response: `orderView` — `keyCode` chỉ khớp khi `token` đúng VÀ `status=paid`.

### `POST /orders/:orderCode/resend`
Body: `{ token (required), email? }` → gửi lại email chứa key.
Lỗi: `404 ORDER_NOT_FOUND`, `409 NOT_PAID`, `400 NO_EMAIL`, `503 MAIL_FAILED`.

### `POST /webhook/payos`
PayOS gọi, chữ ký HMAC-SHA256 verify bằng `PAYOS_CHECKSUM_KEY`. Luôn trả 2xx
trừ khi sai chữ ký (`401`) hoặc chưa cấu hình (`503`) — kể cả xử lý lỗi nội
bộ vẫn trả `{success:true}` (giao dịch đã ghi ở PayOS, đối chiếu tay sau).

## `/v1/admin` (header `X-Admin-Token`)

| Route | Việc |
|---|---|
| `GET /whoami` | Kiểm token đúng/sai (rate-limit chặt, đây là điểm dò token) |
| `GET /devices?search&status&page&limit` | Danh sách thiết bị |
| `GET /devices/:fingerprint` | Chi tiết + 50 dòng ledger/usage gần nhất + key đã dùng |
| `PATCH /devices/:fingerprint/status` | `{status:active\|blocked, reason?}` — khóa tăng `tokenVersion` (thu hồi token ngay) |
| `POST /devices/:fingerprint/credit` | `{delta (int), reason}` — cộng/trừ tay, ghi AuditLog |
| `POST /devices/:fingerprint/transfer` | `{toFingerprint, reason}` — chuyển toàn bộ số dư, khóa máy nguồn |
| `GET /keys?status&code&note&page&limit` | Danh sách key (`note` lọc theo ghi chú, không phân biệt hoa/thường — tìm lại cả lô key phát cho 1 khách) |
| `POST /keys` | `{vox, count? (default 1, max 100), note?}` — phát key tay |
| `DELETE /keys/:code` | Thu hồi key (`409` nếu đã `used`) |
| `GET /orders?status&orderCode&page&limit` | Danh sách đơn (ẩn `accessToken`) |
| `POST /orders/:orderCode/approve` | Duyệt tay đơn khi webhook lỗi |
| `GET /holds?status&page&limit` | Danh sách hold (ẩn `encKeyHex`) |
| `GET /reconcile` | Đối soát ví ↔ sổ cái, chỉ đọc + báo |
| `GET /config` / `PUT /config/:key` | Đọc/sửa `AppConfig`, ghi AuditLog kèm before/after |
| `GET /providers` | Danh sách AI provider (ẩn `apiKeyEnc`, chỉ báo `hasApiKey`) |
| `POST /providers` | Tạo provider — `409 DUPLICATE_NAME` nếu trùng `name` |
| `PATCH /providers/:id` | Sửa — `apiKey` rỗng = giữ nguyên key cũ |
| `DELETE /providers/:id` | Xoá |
| `GET /analytics/overview?days` | Revenue/orders/devices/credit/ai/keys tổng hợp |
| `GET /analytics/usage?days` | Usage theo ngày × action |
| `GET /analytics/retention?weeks` | Cohort retention theo tuần đăng ký (V10, xem docs/PLAN.md) — `{weeks, cohorts: [{cohortWeek, cohortSize, retention:[{offsetWeeks,active,pct}]}]}`, dùng lại `Device.firstSeenAt`/`lastSeenAt`, không thu thập gì mới |
| `GET /analytics/pipeline-funnel?days&staleHours` | Phễu hoàn thành/bỏ dở (V13, xem docs/PLAN.md) — `{days, staleHours, funnel:[{stage,count}], started, completed, failed, abandoned}`. `funnel` là 6 chặng `acquire→separate→asr→translate→tts→merge_video`, đếm số run PHÂN BIỆT đã từng đạt tới mỗi chặng. `abandoned` = ước lượng (`started` không cập nhật quá `staleHours` giờ, mặc định 6) — KHÔNG phải sự thật tuyệt đối, không có sự kiện "abandoned" tường minh. Nguồn: `PipelineEvent`, chỉ ghi từ client ở chế độ SaaS. |
| `GET /audit-log?action&target&page&limit` | Nhật ký hành động |
| `GET /api-keys?status&page&limit` | Danh sách API key developer bên thứ 3 (V31 — ẩn `keyHash`) |
| `POST /api-keys` | `{orgName, contactEmail?, quota? (default 1000)}` — tạo key mới, trả `apiKey` PLAINTEXT đúng 1 LẦN (không đọc lại được sau) |
| `DELETE /api-keys/:id` | Thu hồi key (`404` nếu không tồn tại) |

## `/api/v1` — API dịch thuật công khai cho developer bên thứ 3 (mini-spec V31, docs/PLAN.md Phase G)

Auth: header `Authorization: Bearer <apiKey>` (`vx_live_...`, cấp qua
`POST /v1/admin/api-keys` — hiện chưa có self-service portal). Đây là lớp
identity THỨ 2, SONG SONG với device-fingerprint của app desktop — hoàn
toàn tách biệt, không đụng `/v1/ai/*`.

**Phạm vi ban đầu (V31) CHỦ ĐÍCH hẹp: CHỈ dịch văn bản** (tái dùng đúng luồng
dịch phụ đề V14, không gắn "video context"). **Mở rộng ở V34a→V34b**: thêm
`/dub*` — ASR+dịch+TTS+mux đầy đủ, chạy trên `control_server/worker-dub/`
(Docker, CPU-only) — KHÔNG còn đúng câu "KHÔNG có ASR/TTS/video qua API
này" của bản audit V31 gốc nữa, xem "Audit Before Build" của V34a trong
docs/PLAN.md để biết bối cảnh mở rộng.

Billing: mỗi API key có `quota`/`usageCount` riêng cho `/translate` (KHÔNG
dùng chung ví Vox với app desktop). `/dub*` dùng CẶP FIELD RIÊNG
`dubMinutesQuota`/`dubMinutesUsed` (đơn vị PHÚT video, khác "lượt gọi") —
2 hệ billing độc lập trên cùng 1 `ApiKey`, xem Constraint 2 của V34b.

### `GET /me`
Xem thông tin + quota của CHÍNH API key đang xác thực (không lộ key khác).

Response 200: `{orgName, status, quota, usageCount, remaining, dubMinutesQuota,
dubMinutesUsed, dubMinutesReserved, dubMinutesRemaining, lastUsedAt}`
— `dubMinutesReserved` (V43) là phút đang giữ chỗ cho job `queued`/`running`
của chính key này; `dubMinutesRemaining` đã trừ luôn phần này.

### `POST /translate`
Body: `{sourceFlores, targetFlores (mã FLORES-200, vd "vie_Latn"), sourceName?, targetName?, items: [{id, text}]}`

Response 200: `{segments: [{id, text}], quota, usageCount}`

Lỗi:
- `401 NO_API_KEY` / `401 BAD_API_KEY` — thiếu/sai API key
- `403 API_KEY_REVOKED` — key đã bị admin thu hồi
- `400 BATCH_TOO_LARGE` / `400 SEGMENT_TOO_LONG` — vượt trần cấu hình (dùng
  chung `ai.max.segments.per.request`/`ai.max.chars.per.segment` với
  `/v1/ai/translate-subtitle`)
- `429 QUOTA_EXCEEDED` — hết quota, kèm `{quota, usageCount}`
- `503 AI_UNAVAILABLE` — mô hình dịch tạm thời không phản hồi

### `POST /dub?sourceLang&targetLang&voice?&bgMode?&estimatedMinutes?` (mini-spec V34a→V34b→V43)
Upload video (`multipart/form-data`, field bất kỳ có `filename`, giới hạn
`cloud.dub.max.upload.mb`). `bgMode` = `none` | `demucs`. `estimatedMinutes`
(V43, tuỳ chọn) — caller tự khai thời lượng ước tính (phút) để giữ chỗ
quota chính xác hơn; không khai thì dùng mặc định cấu hình
`cloud.dub.reservation.default.minutes` (kẹp trần
`cloud.dub.reservation.max.minutes`). Đây CHỈ là ngưỡng chặn submit tràn
lan — **Vox/phút trừ thật luôn tính lại SAU** theo `durationS` worker đo
được (`chargeDubUsage`), không phụ thuộc số đã khai.

TRẢ VỀ NGAY (không đợi xử lý xong — dub mất nhiều phút):
Response 200: `{jobId, status:"queued", async:true, bgMode, estimatedCostVoxPerMinute, reservedMinutes}`

**Định dạng 2 tham số ngôn ngữ KHÁC NHAU** (dễ nhầm vì đứng cạnh nhau):
`sourceLang` nhận khoá ngắn HOẶC BCP-47 (`vi` và `vi-VN` đều hợp lệ);
`targetLang` CHỈ nhận khoá ngắn (`vi`, không phải `vi-VN`). Danh sách hợp
lệ nằm ở `control_server/src/utils/dub-langs.js` — bản sao TAY của
`autodub/languages.py`, có `tests/dub-langs.test.js` đọc thẳng file Python
để chặn trôi lệch.

Lỗi:
- `409 CLOUD_DUB_DISABLED` — tính năng đang tắt
- `402 DUB_QUOTA_EXCEEDED` — không đủ quota phút còn trống (đã dùng + đang
  giữ chỗ cho job khác + job này ước tính > hạn mức)
- `400 MISSING_LANG` / `400 BAD_BG_MODE` / `400 NO_FILE` / `400 EMPTY_FILE`
- `400 BAD_SOURCE_LANG` / `400 BAD_TARGET_LANG` (2026-08-17) — mã ngôn ngữ
  không hỗ trợ, response kèm luôn danh sách hợp lệ. Chặn NGAY tại cửa vào:
  trước đây chuỗi bất kỳ cũng lọt, job chạy hết bước ASR (tốn quota + vài
  phút CPU worker) mới hỏng với lỗi mơ hồ không chỉ ra được sai ở đâu
- `413 UPLOAD_TOO_LARGE` (mini-spec V44) — file vượt
  `cloud.dub.max.upload.mb`. Server nhận theo dòng nên chỉ biết khi đã đọc
  quá hạn mức: bản cụt trên đĩa bị xoá, quota giữ chỗ được trả lại, KHÔNG
  job nào được tạo. Cùng mã lỗi này áp dụng cho `POST /v1/jobs/demucs`
  (hạn mức 200 MB) — cũng chuyển sang nhận theo dòng ở V44, và ở đó thứ tự
  đã đảo thành "ghi file xong mới trừ Vox" để upload hỏng không mất tiền

### `POST /dub/:jobId/cancel` (mini-spec V55)
Huỷ job đang `queued` hoặc `running` của CHÍNH API key đang xác thực.
Response 200: `{jobId, status:"cancelled", releasedMinutes}` — quota giữ chỗ
được trả lại ngay, file input bị dọn, và job **không bao giờ bị tính tiền**
(`completeJob` đòi `status:'running'` nên worker báo xong muộn cũng bị từ
chối). Trạng thái mới `cancelled` tách khỏi `failed`: "người dùng đổi ý" khác
"hỏng".

`409 CANNOT_CANCEL` gộp chung 3 ca — không tồn tại, không thuộc về bạn, hoặc
đã kết thúc. Cố ý không phân biệt: trả lời khác nhau sẽ để lộ jobId của người
khác có tồn tại hay không.

Worker cũng dừng THẬT: heartbeat bị từ chối → worker giết tiến trình dub đang
chạy thay vì cày hết rồi mới biết kết quả bị vứt.

### `GET /dub/:jobId`
Response 200: `{jobId, status, error?, metrics? (khi done), costVox? (khi done), expiresAt}`

### `GET /dub/:jobId/result`
Tải video kết quả — **xoá file NGAY sau khi trả** (chính sách dữ liệu V9).
`409 NOT_READY` nếu chưa `done`; `410 RESULT_EXPIRED` nếu đã tải/quá TTL.

**`410 RESULT_LOST_REFUNDED` + tự hoàn phí (2026-08-17)** — nền tảng đang
chạy (Vibe Host) KHÔNG có volume bền vững: redeploy là mất sạch file kết
quả trong khi bản ghi Mongo vẫn `done` và quota phút ĐÃ bị trừ. Đã chứng
minh bằng thực nghiệm trên prod (job done → tải được → redeploy → cùng job
đó mất file). Vì vậy khi job `done` mà file biến mất **trước khi khách kịp
tải**, server tự hoàn số phút đã trừ và trả:

```json
{"code":"RESULT_LOST_REFUNDED","minutesRefunded":1,"message":"..."}
```

Phân biệt với 2 ca mất file CHÍNH ĐÁNG (không hoàn): đã tải xong rồi
`cleanupJob` dọn (nhận biết bằng field mới `deliveredAt`, đặt lúc stream
đóng) và hết TTL (`now >= expiresAt`) — 2 ca này vẫn trả `410
RESULT_EXPIRED` như cũ. Quyền hoàn nằm trong điều kiện `findOneAndUpdate`
nên poll nhiều lần chỉ hoàn ĐÚNG 1 lần; dòng hoàn ghi số ÂM vào
`DubUsageLedger` để sổ cái giữ nguyên tính append-only.

### `POST /internal/dub-jobs/*` — API nội bộ cho `worker-dub` (không public)
Xác thực `X-Worker-Token` (`WORKER_INTERNAL_TOKEN`), tách hẳn API key
developer và device token. `claim` (nhận job) / `heartbeat` / `complete` /
`fail` như `/internal/jobs/*` của V12, **cộng 2 đường truyền file thêm
2026-08-17** khi bỏ phụ thuộc volume dùng chung:

- `GET /internal/dub-jobs/:id/input` — stream video nguồn xuống worker
- `POST /internal/dub-jobs/:id/output` — worker gửi video kết quả lên

Cả hai gác bằng `getRunningJobForWorker()` (cùng điều kiện
`{_id, workerId, status:'running'}` mà heartbeat/complete đã dùng), bẫy
`CastError` → `409` để jobId sai định dạng không thành `500`. Stream 2
chiều, KHÔNG `toBuffer()` (video hàng trăm MB); upload bị cắt do vượt hạn
mức thì xoá file cụt + trả `413` thay vì báo "xong" với video hỏng. Đây là
đường DUY NHẤT, không rẽ nhánh theo môi trường — chạy đúng cả trong
`docker-compose` lẫn khi 2 service ở 2 máy khác nhau.

## `GET /v1/admin/storage` — dung lượng kho file job (mini-spec V50)

Header `X-Admin-Token`. Từ V45 video nằm TRONG database (GridFS) nên DB phình
theo lượng job; không có chỗ nhìn thì chỉ biết khi hết dung lượng.

Response: `{files, totalBytes, totalMb, oldestUploadedAt, orphanFiles,
orphanBytes, orphanChunks, warnMb, overWarnThreshold}`.

2 con số đáng theo dõi hơn cả tổng dung lượng:
- `orphanFiles` — file không còn job nào trỏ tới → sweeper sót việc.
- `orphanChunks` — chunk không thuộc bản ghi file nào. Đây là rác VÔ HÌNH với
  mọi cách dọn theo tên file; đã rò rỉ thật một lần khi upload đứt giữa chừng
  (rà chéo 2026-08-17, đã sửa bằng `abort()` + xoá theo `files_id`).

## `GET /v1/admin/backup` — sao lưu toàn bộ dữ liệu (mini-spec V48)

Header `X-Admin-Token`. Trả về **NDJSON nén gzip** dạng tải file
(`voxdub-backup-<ISO>.ndjson.gz`), stream thẳng từ Mongo qua gzip ra HTTP —
không dựng file tạm (nền tảng không có volume bền vững) và không giữ cả DB
trong RAM. Rate limit 3 lượt/phút.

Cấu trúc: dòng đầu là siêu dữ liệu
`{"__meta":{version,createdAt,database,collections}}`, các dòng sau là
`{"__collection":"devices","doc":{...}}`. Tuần tự bằng **EJSON** để giữ
nguyên `ObjectId`/`Date` — JSON thường biến chúng thành chuỗi và khôi phục
xong là hỏng mọi quan hệ.

Khôi phục: `node scripts/restore-backup.js <file.ndjson.gz> [--wipe]`
(mặc định `upsert` — ghi đè theo `_id`, giữ bản ghi tạo sau lúc sao lưu;
`--wipe` xoá sạch collection trước khi nhập). Kéo định kỳ:
`VOXDUB_ADMIN_TOKEN=... scripts/backup-pull.sh ~/voxdub-backups 14`.

**KHÔNG nằm trong bản sao lưu (1)**: kho file job GridFS (`dubfiles.files`/
`dubfiles.chunks`, xem V45). Rà chéo 2026-08-17 phát hiện V48 vốn duyệt MỌI
collection nên sau V45 nó nuốt luôn byte video đang xử lý dở — bản sao lưu
phình theo lượng job đang chạy. Loại ra là đúng: file job là tạm (xoá ngay
khi khách tải, TTL 2 giờ), còn bản ghi job trong `dubapijobs` vẫn được sao
lưu bình thường.

**KHÔNG nằm trong bản sao lưu (2)**: `APP_ENCRYPTION_KEY`. Khoá nhà cung cấp AI
trong DB đã mã hoá bằng khoá đó và khoá đó chỉ sống ở biến môi trường — mất
file dump KHÔNG đồng nghĩa lộ khoá nhà cung cấp, nhưng khôi phục sang máy
chủ có `APP_ENCRYPTION_KEY` khác thì các khoá đó thành rác và phải nhập lại.

## Model (`src/models/`) — dựng lại 2026-08-10, xem `docs/TEST_LOG.md` V0

`Device`, `ActivationKey`, `Order`, `CreditLedger`, `CreditHold`, `AiProvider`,
`AppConfig`, `UsageLog`, `AuditLog`, `JobResult` — field/enum/index chi tiết
nằm trực tiếp trong từng file (comment giải thích lý do mỗi ràng buộc).
`RenderJob` (V9→V12) và `PipelineEvent` (V13) thêm sau, cùng quy ước.
`ApiKey`/`ApiUsageLedger` (V31, docs/PLAN.md Phase G) — API key developer
bên thứ 3 + sổ cái lượt gọi, TÁCH HẲN khỏi `Device`/`CreditLedger`.
