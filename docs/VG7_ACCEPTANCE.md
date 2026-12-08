# VG7 — Chuẩn bị pilot và UAT của người vận hành

Tooling đã có; nghiệm thu thực tế vẫn **pending**. Validator chỉ kiểm tra cấu trúc,
khai báo và bytes được chỉ định. `ready` không xác nhận sự thật, quyền pháp lý,
độ chính xác hay phê duyệt release. Không có bước tự chạy inference hoặc tự ký UAT.

Đầu vào còn thiếu cần người phụ trách cung cấp:

- Full source commit SHA của candidate, ZIP chạy được đúng commit, SHA256 ZIP và
  file bằng chứng build có hash. Hiện chưa có binary GitHub Release được publish;
  workflow hiện chỉ có artifact evidence khoảng 2 MB, không phải ZIP phân phối.
  Cần cấp quyền truy cập bản build đúng candidate trước khi operator có thể chạy.
- Corpus có quyền dùng: ít nhất một record mỗi nhóm `clear`, `noisy`, `ocr`,
  `missing`; đường dẫn tương đối, SHA256, căn cứ/phạm vi license từng nguồn.
  Nhóm missing vẫn cần nguồn và reference độc lập để ghi nhận phần engine bỏ sót.
- Transcript tham chiếu cho nhóm clear/noisy/missing; ground truth chữ hình cho ocr,
  được lập độc lập với prediction. Partner inventory chỉ giúp lập danh mục nguồn;
  ground truth nhập từ output engine phải khai `independent: false`, giữ pending.
- Người khai quyền, ngày và phạm vi cho phép đọc **tất cả** asset liệt kê (ZIP,
  evidence, nguồn, reference); reviewer người thật, Windows version, input hash,
  ngày thao tác và screenshot/log cho mỗi case.
- Máy Windows, engine/model đã cài, CPU/RAM/GPU, thiết bị nghe và phiên DPI
  100/150/200. Ghi các thông tin phần cứng/engine vào file evidence UAT.
- Nếu cần nhánh cloud: URL cũ đã hết hạn; MCP chưa có app tương ứng. Cần URL mới
  và đích tích hợp thực do người phụ trách cung cấp; không dùng endpoint giả.
  Validator này không fetch URL hoặc kiểm chứng cloud E2E.

Bằng chứng lịch sử: Windows run `47792625002`, SHA rút gọn `627b1fa`, WER **21.1%**,
OCR CER **23.5%** là kết quả kỹ thuật trên fixture của lần chạy đó. Không phải
accuracy thị trường, human UAT hoặc artifact được tái sử dụng để chứng minh
candidate hiện tại/tương lai. Không lấy số unit test làm kết quả pilot.

## Operator thực hiện

1. Nhận ZIP và build evidence đúng full commit; đối chiếu hash với bên build.
   Giải nén vào thư mục thử riêng trên Windows; không thay cài đặt đang dùng.
2. Chuẩn bị nguồn đã được phép và reference độc lập trước khi xem prediction.
   Chạy từng nguồn bằng engine local có sẵn; lưu log/output nguyên gốc, cả lỗi,
   missing và blocked. Ghi candidate SHA trong từng record; không bỏ ca thất bại.
3. Thao tác theo [UAT Windows](UAT_VG7_WINDOWS.md), nghe/xem thật các đoạn
   đầu/giữa/cuối và đối chiếu frame OCR. Lưu screenshot/log có input hash,
   candidate/ZIP hash, expected và actual cụ thể. Không tự suy pass từ checklist.
4. Dùng các ID dưới đây theo đúng thứ tự 16 hàng của checklist UAT. Mỗi case
   thường có `dpi: null`; riêng `dpi_resize` có ba record DPI 100, 150, 200.
   Chưa chạy ghi `notrun`; lỗi ghi `fail`; thiếu điều kiện ghi `blocked`.
   Chỉ người thao tác thực tế khai `human: true` và danh tính/ngày của mình.
   Bot không tự ký, không điền tên người khác. Validator không xác thực danh tính;
   người phụ trách vẫn phải đọc bằng chứng và kiểm tra lời khai.

```text
rights engines correction playback ocr_frame quick_select switch_source tamper
asr_resume ocr_resume draft mapping preview_export codec_error dpi_resize close_app
```

## Manifest khởi đầu

Lưu JSON sau vào file do operator quản lý. Các giá trị chưa có giữ `null`;
không có danh tính, quyền hoặc kết quả giả. Mảng rỗng là pending hợp lệ.

```json
{
  "schema": "vg7.acceptance.v1",
  "candidate": {
    "sha": null,
    "zip": {"path": null, "sha256": null},
    "build_evidence": {"path": null, "sha256": null}
  },
  "rights": {"declared": null, "declarer": null, "date": null, "scope": null},
  "corpus": [],
  "uat": []
}
```

Thêm record corpus theo mẫu (đặt ID riêng, chọn group, không coi đây là kết quả).
`reference.kind` là `ocr` với nhóm ocr, `transcript` với ba nhóm còn lại.
`status`: `passed|failed|missing|blocked`; passed chỉ khai sau lần chạy thực có
bằng chứng, không phải mức accuracy được validator tính hay chấp thuận.

```json
{
  "id": "clear-01", "group": "clear",
  "source": {"path": null, "sha256": null}, "license": null,
  "reference": {"kind": null, "asset": {"path": null, "sha256": null}},
  "independent": null, "candidate_sha": null, "status": "missing",
  "evidence": {"path": null, "sha256": null}
}
```

Mẫu UAT; nhân bản theo danh sách ID trên, giữ notrun đến khi thao tác thật:

```json
{
  "case_id": "rights", "expected": null, "actual": null, "status": "notrun",
  "reviewer_id": null, "human": null, "date": null, "windows": null,
  "dpi": null, "input_sha256": null, "candidate_sha": null, "zip_sha256": null,
  "evidence": {"path": null, "sha256": null}
}
```

Evidence là file local khai báo path/hash, có thể chứa link truy vết build hoặc
screenshot; tool không mở link. Không đưa credential, cookie hay env vào evidence.
Source SHA phải có trong corpus; mọi case phải trùng candidate và ZIP hiện tại.
Ngày là chuỗi `YYYY-MM-DD`, không nhận timestamp, boolean hay ngày tương lai.
Full commit là 40 ký tự hex thường, SHA256 là 64; không dùng SHA rút gọn.

## Chạy validator

Chạy tại repo với Python 3.10+ (Windows có thể thay `python3` bằng `py -3`).
Output phải là **file mới** để không ghi đè manifest/asset hay bằng chứng trước.

```bash
python3 scripts/validate_vg7_acceptance.py --manifest acceptance.json --output intake-01.json
python3 scripts/validate_vg7_acceptance.py --manifest acceptance.json --output intake-02.json --asset-root /duong-dan/thu-muc-da-cho-phep --check-files
python3 -m unittest discover -s tests -p test_vg7_acceptance.py -v
```

Lần đầu chỉ đọc manifest, không hash corpus. `--check-files` cần root được người
vận hành cho phép và khai quyền đầy đủ trước **mọi** asset read. Chỉ hash file
đã kê, không scan thư mục, decode video, chạy engine, tải model hay gọi provider.
Path phải tương đối dưới root, không `..`, đường tuyệt đối, drive Windows,
backslash, symlink/junction. Dùng dấu `/` trong manifest trên cả Windows.
Giới hạn: manifest 2 MiB, mỗi mảng 256 record, text 4096 ký tự, path 240 ký tự,
asset 256 MiB, tổng bytes hash 1 GiB/60 giây. Giữ thư mục bất biến, không cho tiến
trình khác thay đường dẫn trong lúc kiểm; đây không phải sandbox chống filesystem
bị đối phương thay đổi đồng thời. Tool từ chối file đổi trong lúc hash.

Exit **2**: pending, xem `pending_inputs` để bổ sung đúng phần thiếu; **1**: invalid
(schema/hash/path/flag sai); **0**: đủ điều kiện intake đã khai, đủ case người thật
và hash bytes đã đối chiếu. Không có flag tự đánh UAT pass.
`pilot_counts` giữ total của từng nhóm gồm passed/failed/missing/blocked; nhóm chưa
có nguồn total=0 và pending. Không tính accuracy hoặc loại lỗi ra khỏi mẫu số.
Test đi kèm dùng bytes/danh tính tổng hợp, chỉ kiểm luật validator; không phải media
accuracy, kết quả pilot hay nghiệm thu thực tế.
