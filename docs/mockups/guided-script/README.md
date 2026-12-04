# VG7.0 · MOCKUP — chờ BA

Mở `index.html` trực tiếp bằng `file://`. Không cần server, build, cài đặt hay mạng.
Chỉ tạo trong thư mục này; không phải UI production, không triển khai VG7.1–VG7.5.
Toàn bộ wording là **[ĐỀ XUẤT — chờ BA duyệt]** theo banner và thông báo từng màn.

## Luồng xem

1. Chọn MP4 tối đa **25 MiB (26.214.400 byte), giới hạn riêng mockup**. Ghi người khai,
   phạm vi và chủ động khai quyền; bấm đọc để phát cục bộ. Thay nguồn buộc khai lại.
   Không hash/probe native, không khẳng định codec qua phần mở rộng.
2. Bắt đầu lượt mô phỏng rồi tự bấm kết thúc. Không timer, tiến độ, ASR/OCR hay model thật.
   Hủy/thử lại giữ sửa tay, lượt mới đưa candidate vào đối chiếu, không tự gộp.
3. Hai tab ASR/OCR. Mốc 00:00/00:05 **chỉ minh họa**, không khớp nhận dạng video.
   Xem gốc, sửa, diff toàn đoạn, hoàn gốc; ghi tên/ghi chú rồi xác nhận riêng ID/revision.
   Không có checkbox đã chọn trước, không xác nhận thay các đoạn khác.
4. Điền brief và danh sách khẳng định (chủ động xác nhận kể cả danh sách rỗng).
   Tài liệu chỉ giữ metadata: tên/loại/kích thước, tối đa 20 tệp; khai người cung cấp,
   quyền và liên hệ từng tài liệu với dòng thông tin/phạm vi. Không đọc/mở/thực thi tệp.
5. Gợi ý bản nháp mô phỏng từ đầu vào, tự sửa từng dòng/vai trò/tham chiếu dropdown.
   JSON nâng cao chỉ xem, không import. Rà bản nháp sau khi các tham chiếu đã xác nhận.
6. Chọn một trong ba bố cục nghiên cứu gốc của Studio, map mỗi dòng đúng một lần.
   Hiện toàn văn, số ký tự Unicode và sức chứa; không cắt chữ. Đổi bố cục/ô hoặc về sửa
   nháp nếu tràn; nội dung đổi yêu cầu rà lại. Sơ đồ là chữ minh họa, không render/export.

Thanh tình huống dùng để xem thiếu/loading/partial/engine_missing/cancelled/timedout/
error/unsupported/no permission/stale. Thanh không cấp validity; dữ liệu thiếu vẫn chặn.
Chọn Bình thường sau khi thử trạng thái, làm lại thao tác được hướng dẫn. Không có fake analytics.

## Giới hạn và kiểm tra

RAM shell giữ data URL video và metadata; không upload, lưu trữ trình duyệt, provider,
network API hay asset ngoài. Đóng/tải lại shell hoặc Xóa phiên làm mất dữ liệu. Navigation
iframe giữ nháp; mở riêng screen có liên kết quay về shell. Chỉ nhúng các màn cùng bundle.
Không dùng nội dung tệp làm HTML/script; toàn bộ text động được escape hoặc textContent.

Phép so chữ mô phỏng tìm cụm 3 từ cảnh báo/8 từ chặn trên toàn bộ gốc và sửa có sẵn,
bao gồm đoạn chưa rà và nội dung nối qua đoạn. Không phải validator production, không
đo accuracy, không xác minh ngữ nghĩa/pháp lý, không khẳng định SAFE. Coverage thực chưa biết.
Xác nhận gắn revision trong RAM, **không có hash thực hay audit log bền vững**.
Mapping mới chỉ kiểm số ký tự/số ô; chưa kiểm duration, assets, font, media preflight.

Đã chạy: `node --check docs/mockups/guided-script/app.js`; kiểm tra tĩnh HTML/local links,
manifest, nhãn điều khiển và đúng 6 screen bằng Python stdlib (PASS).
Chưa chạy browser, keyboard/screen reader, playback/codec, file:// liên trình duyệt,
resize/contrast hoặc Windows DPI. Main thực hiện kiểm tra browser; BA duyệt mockup,
policy/copy trước production UI. Không coi kiểm tra tĩnh là nghiệm thu tương tác.
