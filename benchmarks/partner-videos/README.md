# Trạng thái benchmark video đối tác

## Provisional

10 video đã được phân tích local bằng `rea-video` và FFmpeg. Người dùng đã xác nhận
các mốc tự động dùng làm bản nháp. Kết quả so sánh bản nháp: precision 1.0, recall
0.9872, F1 0.9935.

Kết quả này **không phải benchmark độc lập**, vì ground truth được sinh từ cùng các
prediction rồi xác nhận. Không dùng nó để tuyên bố chất lượng production.

## Production gate

`shot_gate.json` bản provisional không được chấp nhận bởi `read_passed_gate()` nếu
thiếu `ground_truth_independent: true`. Auto-sync production vẫn khóa cho tới khi
có ground truth được xác nhận độc lập bởi người không xem prediction trước.

## Có thể làm ngay

`review_queue.json` có 68 mốc bất đồng giữa hai detector. Mỗi item có `decision: null`;
người review có thể đặt `accept` hoặc `reject`. Hàng đợi này giúp chỉ xem các điểm
không chắc, không phải toàn bộ 164 boundary.
