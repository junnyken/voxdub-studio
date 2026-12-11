# Quality review — đề xuất UI cục bộ

**[ĐỀ XUẤT — chờ duyệt]** áp dụng toàn bộ wording tiếng Việt trong proposal và mockup. Chưa có mockup quality/editor được duyệt; tài liệu này không xác nhận approval hoặc mức sẵn sàng phát hành.

Artifact: [HTML tĩnh](mockups/quality-review/index.html), mở bằng tệp cục bộ. Dữ liệu được ghi rõ là **synthetic design fixture**, không phải báo cáo thực. Không server, publish, mạng, thư viện, asset ngoài, model, âm thanh hoặc lệnh xử lý. Nút chỉ đổi trạng thái trình diễn trong bộ nhớ.

## Brief và hướng tham chiếu

Ứng dụng PySide6 desktop Windows; người mới dùng cần biết xem gì trước, mở đúng câu nào và nghe lại đoạn nào. Dark theme hiện có, mật độ cân bằng; không xây dashboard thống kê, biểu đồ hoặc điểm chất lượng giả. Ba việc chính: xem ngoại lệ → mở đúng câu → replay có giới hạn. Dữ liệu chính là danh sách ngoại lệ và bằng chứng; ngôn ngữ Việt. HTML chỉ mô phỏng bố cục native, không thay thế widget Qt.

Ba tham chiếu nội bộ:

- `autodub_gui/pages/quality_page.py`: giữ tiêu đề, chọn dự án, vùng cuộn và Card; hiện chỉ mở dự án, chưa có hợp đồng điều hướng chính xác từ ngoại lệ. Các fallback số mặc định không được dùng để biểu diễn dữ liệu chưa biết trong UI mới.
- `autodub_gui/pages/editor_page.py`: tái sử dụng hướng tương tác `_jump_to_issue`, chọn phụ đề/timeline và `_play_selection`; không xây player khác.
- `autodub_gui/ui/cards.py`: tái sử dụng `Card`, khoảng đệm và header; không lấy `StatCard` làm trung tâm luồng review.

Áp dụng ui-ux-resource-navigator và tham vấn ui-ux-pro-max: hệ thống trước màn, trạng thái trung thực, focus rõ, điều khiển native dùng được bàn phím. Không lấy mẫu hoặc tải tài nguyên ngoài.

## Token và thành phần

Nguồn chính xác: `autodub_gui/tokens.py`. CSS mockup sao giá trị phục vụ tài liệu cục bộ; implementation Qt phải import token, không sao mã màu vào application source.

| Token hiện tại | Giá trị |
| --- | --- |
| BG_APP / BG_MAIN | `#0e0e14` |
| BG_SIDEBAR | `#16161e` |
| BG_PANEL / BG_PANEL_HOVER | `#1a1a24` / `#22222e` |
| BG_INPUT / BG_BUTTON / BG_SELECTED | `#1e1e2a` / `#20202c` / `#2a2a48` |
| BORDER_SUBTLE / BORDER_DEFAULT | `#252534` / `#32324a` |
| PRIMARY / BORDER_ACTIVE | `#6366f1` |
| TEXT_PRIMARY / TEXT_SECONDARY | `#e8e8f0` / `#9090a8` |
| SUCCESS / WARNING / DANGER | `#22c55e` / `#f59e0b` / `#f87171` |
| RADIUS_SM / MD / LG | `6 / 9 / 12` px |
| SP_1 / 2 / 3 / 4 / 5 / 6 / 8 | `4 / 8 / 12 / 16 / 20 / 24 / 32` px |
| FS_PAGE_TITLE / SECTION / CARD_TITLE / BODY | `25 / 17 / 14 / 13` px |
| FONT_STACK | `"Segoe UI Variable", "Segoe UI", Arial, sans-serif` |
| FONT_MONO | `"Consolas", "Cascadia Mono", monospace` |
| SIDEBAR_W / NAV_ITEM_H | `220 / 40` px |

Dùng chữ chính/phụ cho nội dung cần đọc; không dùng TEXT_MUTED cho thông tin quyết định. Bóng: chủ động bỏ trong artifact để giữ phân lớp bằng bề mặt/viền. Lớp hiển thị theo luồng tài liệu, không overlay. Thành phần dùng lại dự kiến: Card, GhostButton, StatusBadge, EmptyState/LoadingState, selector dự án, danh sách ngoại lệ, khung bằng chứng, selection phụ đề/timeline và player sẵn có. Nhãn trạng thái có chữ, không chỉ màu. Nhãn dài được xuống dòng; không dùng icon-only action. HTML dùng button/select chuẩn, Tab/Enter/Space, outline focus và live status; việc chọn ngoại lệ chuyển focus sang chi tiết.

## Ma trận trạng thái

| Trạng thái chọn được | Nội dung và hành động |
| --- | --- |
| data | Ngoại lệ câu có ID và khoảng thời gian; ngoại lệ cấp dự án không có đích câu. Chọn câu → mở minh họa → bật replay minh họa. |
| empty | Đánh giá đủ theo chính sách minh họa và không có ngoại lệ; không đồng nghĩa bản dịch/giọng tự nhiên đã đạt. |
| missing | Chưa có báo cáo hoặc thiếu bằng chứng bắt buộc → chưa đánh giá, không thay bằng 0 hoặc empty. |
| error | Tệp bị từ chối quyền đọc; hướng dẫn kiểm tra đường dẫn/quyền hệ điều hành. Nút đọc lại chỉ minh họa. |
| partial | Chỉ có phần bằng chứng đọc được; giữ ngoại lệ đã biết và nêu phần thiếu; chưa đánh giá đầy đủ. |
| loading | Chưa có kết luận; không hiển thị nội dung cũ như kết quả dự án mới. |

Role permission: không áp dụng cho luồng desktop local này; không bịa RBAC. File denial vẫn là lỗi đọc riêng, không phải rỗng hoặc không có ngoại lệ. `gate_metrics_only` luôn lộ rõ; độ tự nhiên và chất lượng bản dịch là **chưa đánh giá**. Mọi con số câu/thời gian trong HTML chỉ là fixture phục vụ thao tác, không phải metrics.

## Contract cần có trước implementation

Policy delivery phải đưa tới GUI kết quả **strict review** và danh sách ngoại lệ dùng **cùng thresholds, effective config và policy/config hash** với caller/backend. Không chạy lại legacy evaluator với mặc định GUI rồi coi tương đương. Cần schema/version, phạm vi đánh giá, verdict, lý do thiếu evidence, provenance/report identity và input/output identity để xác định stale. Contract này cần chốt cùng backend worker, chưa coi các tên field đề xuất là API đã có. Report thiếu, hash không khớp hoặc cấu hình thay đổi phải hiển thị chưa đánh giá/stale, không pass. Không mở rộng `gate_metrics_only` thành xác nhận naturalness/translation.

Điều hướng cần một target có kiểu: project/work-dir identity, report identity, `segment_id: int` theo ID thật (không dùng số hàng, không ép chuỗi tùy tiện), và phạm vi `sentence | project`. ID sai kiểu/không tồn tại phải báo không tìm được câu, không chọn câu đầu. Ngoại lệ project có segment ID vắng mặt, không dựng ID 0 hoặc câu giả.

`open_work_dir()` hiện trả `None` cả khi hủy hộp thoại bỏ thay đổi và khi lỗi nạp. Không được gọi mở rồi nhảy target vô điều kiện: nếu người dùng hủy, dự án cũ vẫn đang mở và có thể trùng ID câu. Cần kết quả nạp có kiểu (success/canceled/error), identity dự án đã nạp và request token/generation; chỉ áp target sau success đúng identity, đúng report và request còn mới nhất. Hủy/lỗi/chọn dự án khác phải xóa pending target; callback nạp muộn không được áp target cũ. Không thay đổi selection hiện tại khi hủy.

Replay chỉ bật khi đúng câu đã nạp và có start/end hữu hạn, hợp lệ trong media hiện tại (`0 <= start < end <= duration`). Dùng `_play_selection` và cơ chế dừng ở end hiện có sau khi xác minh wiring; seek mới, đổi dự án, lỗi media hoặc hủy phải vô hiệu pending replay. Không autoplay khi vừa chọn ngoại lệ. Media thiếu/không hợp lệ: giải thích và khóa replay; không thay bằng phát toàn video.

## Phạm vi implementation tiếp theo — chờ duyệt

Sau BA duyệt bố cục/copy và backend chốt contract: adapter strict-review read-only; danh sách ngoại lệ/state handling trong quality page; typed navigation handshake với editor; selection/focus và bounded replay; mapping copy keys. Không gồm scheduler retry, sửa nội dung tự động, export tự động hoặc thay policy. Main sở hữu PLAN và tích hợp; artifact này không chỉnh kế hoạch hoặc backend đang làm.

Copy keys đề xuất (chưa duyệt, không tạo i18n source trong lượt này):

| Key | Wording đề xuất |
| --- | --- |
| quality.review.title | Rà soát các mục cần kiểm tra |
| quality.review.scope | Chỉ kiểm tra các điều kiện kỹ thuật của cổng chất lượng |
| quality.review.unassessed_naturalness | Độ tự nhiên: chưa đánh giá |
| quality.review.unassessed_translation | Chất lượng bản dịch: chưa đánh giá |
| quality.review.empty | Không có ngoại lệ theo chính sách đã đánh giá |
| quality.review.missing | Chưa đánh giá: thiếu bằng chứng bắt buộc |
| quality.review.partial | Có dữ liệu một phần; chưa đánh giá đầy đủ |
| quality.review.file_denied | Không đọc được báo cáo. Kiểm tra quyền đọc tệp |
| quality.review.project_issue | Ngoại lệ cấp dự án; không có đích câu |
| quality.review.open_sentence | Mở đúng câu trong trình chỉnh sửa |
| quality.review.replay | Nghe lại trong khoảng câu này |
| quality.review.target_stale | Báo cáo không còn khớp dự án. Đọc lại báo cáo trước khi mở câu |
| quality.review.target_missing | Không tìm được câu trong dự án này |

Prompt bàn giao: triển khai luồng ngoại lệ → đúng câu → bounded replay bằng widget hiện có, token hiện có và typed contract nêu trên; giữ các trạng thái riêng, không biến unknown thành zero; không đưa fixture vào application source; mọi wording phải qua BA.

## Giấy phép và kiểm chứng

Không sử dụng tài nguyên ngoài, font tải về, icon pack, ảnh, thư viện hay tài nguyên có license mới. Chỉ tham chiếu code nội bộ và font hệ thống; không nhúng font. Không cài đặt hoặc truy cập mạng.

Đã kiểm tĩnh: HTML được phân tích bằng parser thư viện chuẩn, kiểm ID trùng và liên kết label; JavaScript inline qua `node --check` có sẵn. Đây không phải test ứng dụng hoặc browser verification. Không chạy test suite, model, server hay commit theo phạm vi giao.

Còn chờ: BA duyệt wording và bố cục; browser review trực quan, bàn phím thật, screen reader, contrast audit, long-label/zoom và viewport 375/768/1280; Qt DPI/Windows font/focus; kiểm strict-policy parity, typed ID, canceled/failed/late load, stale report, media bound/stop, project-level issue và regression sau implementation. Chưa chạy các kiểm chứng này; không claim đã pass UI hoặc đã duyệt.
