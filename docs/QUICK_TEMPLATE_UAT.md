# Quick Template Studio — Phiếu nghiệm thu người dùng mới

## Trạng thái

**Chưa chạy UAT.** Đây là biểu mẫu thu thập bằng chứng, không phải kết quả nghiệm thu.
Kế hoạch và tiêu chí gốc: [PLAN_QUICK_TEMPLATE_STUDIO.md](PLAN_QUICK_TEMPLATE_STUDIO.md), QT5.

## Điều kiện bắt đầu

- Candidate mới nhất: commit **9aebdad**, [Windows run 48273515397](https://github.com/junnyken/voxdub-studio/actions/runs/48273515397), artifact **16269455828** (7 ngày lưu).
- Native source automation DPI **100%/150%/200% đã đạt**: mỗi mức60frame/2000ms,
  keyboard/control visibility, export, stale rejection, save/reopen và close-worker
  source preservation; screenshot/hash có bằng chứng. Đây không phải UAT người thật.
- Ba video tham chiếu đã tạo và kiểm kỹ thuật; **thẩm mỹ/nghe bởi người thật chưa nghiệm thu**.
- Source Windows **150 passed / 1 skipped**, build exe và frozen smoke đủ ba profile
  đã đạt; main đã đọc result.json. Native Qt source playback test đạt, nhưng GUI
  tương tác, DPI, thiết bị audio và nâng cấp thủ công **chưa nghiệm thu**.
  Kết quả tự động Windows không được đổi thành human UAT đạt.
- Trước Windows UAT: kiểm bản clean + upgrade, mở đủ ba demo và media nhập riêng;
  DPI 100/150/200%, đường dẫn tiếng Việt, phát/nghe WAV thật, save/reopen, sửa crop/
  thời lượng rồi xác nhận export cũ bị chặn, đóng khi worker chạy, giữ nguyên nguồn.
  Ghi build/SHA, phiên bản tool/font, ảnh chụp và output hash cho từng ca.
- Ít nhất 5 người dùng lần đầu, không phải người xây dựng; đồng ý ghi chú/ghi hình trước khi thu thập.
- Bộ media có quyền sử dụng: ảnh ngang/dọc, chủ thể gần mép, clip ngắn, WAV nghe được và WAV quá dài.
- Tắt AI khi kiểm luồng chính; không gửi dữ liệu hoặc phát sinh phí để chuẩn bị UAT.
- Media matrix kỹ thuật đang bổ sung: ngang/dọc/tỷ lệ cực đoan, chủ thể sát mép,
  nguồn nhỏ, MP4 ngắn/VFR/SAR/rotation và WAV ngắn/đúng/dài/mức âm khác nhau.
  Fixture được tự tạo và gắn nhãn; kết quả matrix không thay thế quan sát người thật
  hoặc chứng minh xử lý mọi media khách hàng. Lỗi phải có frame/probe/hash đối chứng.

## Bộ chạy kiểm Windows đã chuẩn bị

Entry: [verify_quick_studio_windows.ps1](../scripts/verify_quick_studio_windows.ps1).
Cách chạy/giới hạn: [QUICK_WINDOWS_VERIFY.md](QUICK_WINDOWS_VERIFY.md).
Đây là source gate offline có log/JSON và timeout; **chưa chạy Windows**. Executable
được cung cấp chỉ ghi hash, không launch vì chưa có quick-specific packaged smoke
contract được kiểm. Không dùng smoke v1 thay cho quick mode. Static test chưa được
main chạy ở thời điểm nhận handoff; sẽ chạy sau media matrix để tránh pytest trùng.

## Thông tin mỗi phiên

| Trường | Giá trị thực tế |
|---|---|
| Mã người tham gia ẩn danh | Chưa ghi |
| Candidate SHA / bản đóng gói | Chưa ghi |
| Windows / DPI / CPU / RAM | Chưa ghi |
| Phiên bản template / FFmpeg / Qt | Chưa ghi |
| Tham chiếu đồng ý ghi nhận | Chưa ghi |
| Người quan sát / thời điểm | Chưa ghi |

Không đưa tên riêng, video ghi màn hình riêng tư hoặc dữ liệu khách hàng vào git.

## Nhiệm vụ — không hướng dẫn từng bước

| ID | Câu giao cho người thử | Bằng chứng cần thu |
|---|---|---|
| U1 | Xem video mẫu, chọn kiểu phù hợp và tạo video từ ba ảnh; không cần chữ. | Thời gian tìm/phát mẫu, số thao tác, trường bắt buộc, MP4 đã xem/xuất và SHA. |
| U2 | Thay một ảnh bằng clip, đưa clip lên đầu; xem trước rồi sửa khung để giữ đủ sản phẩm. | Thứ tự/crop thật trong video mới, hiểu thời lượng clip ngắn và preview cũ hết hiệu lực. |
| U3 | Thêm tiêu đề và tệp âm thanh rồi xuất bản mới. | Nghe được WAV, hiểu nguồn bị tắt tiếng, xử lý WAV quá dài, MP4 đầu ra. |
| U4 | Đóng, mở lại bản nháp, đổi mẫu và hoàn tất video. | Bản nháp phục hồi đúng; xác nhận bỏ bản nháp nếu có; tệp nguồn nguyên vẹn. |
| U5 | Xin gợi ý chữ, thứ tự và khung hình; chỉ giữ phần bạn muốn. | Chỉ chạy khi AI thật sẵn sàng: thông báo dữ liệu/giá, từ chối không gọi, diff và hóa đơn thật. |

Người quan sát không âm thầm chỉ chỗ bấm. Mọi trợ giúp phải được tính.

## Cách đo

- Thao tác: click/drop/gửi bằng bàn phím; không đếm từng ký tự nhập.
- Tính riêng thao tác chọn tệp/thư mục của hệ điều hành.
- Thời gian chủ động tách khỏi thời gian copy/render.
- Kẹt: ít nhất 10 giây không tiến triển; ghi màn hình, lý do, mong đợi và hành vi thực tế.
- Ghi số quay lại, lỗi kiểm dữ liệu, trợ giúp, bỏ cuộc/hoàn thành và đánh giá dễ dùng 1–5.
- Hỏi người thử giải thích video đã xuất, âm thanh đã chọn và chi phí phát sinh.

Mẫu CSV, **chưa có dòng quan sát**:

```csv
participant_id,candidate,profile,task,start,end,actions,os_chooser_actions,active_seconds,wait_seconds,stalls,backtracks,errors,help,completed,output_sha,ease_rating,note
```

## Ngưỡng đạt đã định trước — không phải số đo

- Ít nhất 4/5 hoàn thành U1 không trợ giúp trong 5 phút thao tác; trung vị không quá 8 thao tác đến preview hợp lệ đầu tiên, không tính gõ chữ/chọn tệp hệ điều hành.
- Ít nhất 4/5 hoàn thành U2 và U3 không trợ giúp trong 8 phút thao tác mỗi nhiệm vụ.
- Trung vị không quá 1 lần kẹt mỗi nhiệm vụ chính. Cùng một điểm kẹt ở ít nhất 2 người: sửa UI rồi thử lại với người mới.
- Không ai xuất nhầm preview cũ/chưa review, mất media nguồn hoặc bị tính phí không đồng ý.
- Ít nhất 4/5 giải thích đúng lựa chọn audio và khai quyền; không gọi khai quyền là xác minh pháp lý.
- Mỗi profile được dùng trong ít nhất 2 phiên; báo riêng lỗi từng profile.
- U4: tất cả bản nháp phục hồi hoặc được bỏ theo xác nhận; không xóa nguồn.
- U5 tách riêng. AI chưa sẵn sàng thì ghi chưa kiểm, không dùng kết quả giả; luồng local vẫn phải dùng được.

## Kết quả thực tế

**Chưa có người tham gia, số đo, MP4 UAT hay chữ ký nghiệm thu.**

| Nhiệm vụ | Hoàn thành / tổng | Trung vị thao tác | Thời gian chủ động / chờ | Kẹt lặp lại | Kết luận |
|---|---|---|---|---|---|
| U1 | Chưa đo | Chưa đo | Chưa đo | Chưa ghi | Chưa kiểm |
| U2 | Chưa đo | Chưa đo | Chưa đo | Chưa ghi | Chưa kiểm |
| U3 | Chưa đo | Chưa đo | Chưa đo | Chưa ghi | Chưa kiểm |
| U4 | Chưa đo | Chưa đo | Chưa đo | Chưa ghi | Chưa kiểm |
| U5 | Chưa đo | Chưa đo | Chưa đo | Chưa ghi | Chưa kiểm |

## Lỗi và xác nhận

Ghi từng lỗi kèm participant/task, expected/actual, candidate, screenshot tham chiếu,
output/probe/hash và trạng thái sửa/thử lại. Chưa có lỗi quan sát không đồng nghĩa không có lỗi.

Người chịu trách nhiệm nghiệp vụ/nghiệm thu: **chưa xác nhận**.
Chưa đủ 5 người hoặc chưa kiểm Windows: giữ gate mở; test tự động không thay thế UAT.
