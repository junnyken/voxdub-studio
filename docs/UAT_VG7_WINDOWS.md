# VG7 — UAT Windows của người vận hành

Trạng thái: chưa chạy/chưa có người ký. Automated Windows native contracts và
packaged gates ở cca9d95 đã pass; không thay UAT này. Dùng candidate đúng source
SHA sau gate real-engine mới; không dùng release3.17.22 cũ để đánh wizard mới.

## Thông tin cần ghi

- Người kiểm/ngày/Windows version; sourceSHA/ZIP SHA256 và buildrun.
- CPU/RAM/GPU, DPI100/150/200, thiết bị audio/headphone; engine/modelversions.
- Media có quyền dùng, SHA256, phạm vi khai quyền; không gửi credential/env.
- Mỗi case: expected/actual, screenshot/log, lỗi và bước tái hiện. Chưa làm ghi
  NOT_RUN, không đánhPASS dựa vào checklist hoặc fixtureadapter.

## Checklist bắt buộc

| Case | Hành động | Điều kiện đạt |
|---|---|---|
| Nguồn/quyền | Chọn video, chưa khai quyền bấm trích/phát | Không đọc/phát, hướng dẫn bổ sung đúng |
| ASR/OCR thật | Engine đã cài, chạy local, xem original/time/type | Raw giữ nguyên, ASR/OCR riêng, không tự reviewed |
| Correction | Sửa/chọn/xác nhậnrecord, sửa tiếp, rerun | History giữ, sửa mới stale, rerun không ghi đè |
| Playback speech | Chọn ít nhất3đoạn đầu/giữa/cuối, play/seek | Đúngvideo/record, phát nghe được, dừng tại end hợp lệ; ASRboundary sai phải báo/correct không giả chínhxác |
| OCR frame | Tua khung sampled timestamp, đối chiếu chữ | Hiện đúng khungnguồn, không gọi1ms là thời gian chữ tồn tại |
| Chọn nhanh | ChọnA rồiB khi hash đangchạy, play | Không callback quay về A; UIselection và player thống nhất |
| Đổi source/session | Đang phátA, mởdraft/sessionB | A dừng, source/interval reset; chưa quyền B không phát |
| Tamper | Thayfileprivate cùngpath bằngbảnkhác trong testproject | Hashmismatch chặnplay/resume/export, không đổi dữliệuthật |
| ASRresume | Hủy sau1chunk, resume | Chunkhoàn tất reuse, chunkdở chạy lại, correction/OCRgiữ |
| OCRresume | Hủy sau1framehoàntất, resume | Dùngoriginalgrid, emptyframe evidence cũngreuse, partialframekhônghit |
| Draft | Nhậpbrief/script/claims/mapping, save/reopen | Text/history cònđủ, activeapproval/quyềnkhôngtựhồi sinh |
| Mapping | Scriptquádài/thiếudòng, reviewstale | Chặn và chỉcáchsửa, khôngtrim/tựthêmbằngchứng |
| Preview/export | Render và xemnghe rồireview | Khớpcurrenthash, outputkhôngpartial, khôngghiđèsource/fileđãcó |
| Codec/audioerror | Media không phát được | Báolỗi, khônggiảđãnghe, manualcorrection vẫn dùngđược |
| DPI/resize | DPI100/150/200, cửa sổ nhỏ1024×680 | ChữViệt/nhãn/focus/scroll không mất nút, warning/error đọcđược |
| Đóngapp | Extraction/render/hashđangchạy rồiđóng/hủy | KhôngQThreadcrash/orphan, trạngtháidở lưuđúng |

## Tách kết luận

- Technical gates PASS không đồng nghĩa ASR/OCR chínhxác nội dung.
- Người rà nguồn không tự xác minh claim/ngữ nghĩa/quyềnpháplý.
- Pipelinepreviewreview khônglà releaseapproval hoặc cloudE2E.
- Chỉ người thao tác thực tế ghi kết quả nghe/xem; thiếuhardware/licensedmedia
  giữBLOCKED/NOT_RUN. Không có bước gửi model/video ra provider trong checklist.
