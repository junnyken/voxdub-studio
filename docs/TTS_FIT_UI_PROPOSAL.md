# VG7 — Đề xuất đo thời lượng TTS local cho một dòng

**Chờ duyệt bố cục, hành vi và câu chữ; chưa triển khai GUI.** Hai artifact mới: tài liệu này và [mockup tĩnh](mockups/vg7-tts-fit/index.html). Main sở hữu PLAN/TEST_LOG/release. Không sửa source, CLI hay test; không commit/deploy.

## Phạm vi quyết định

Người biên tập VoxDub Studio trên Windows chọn một dòng đã áp dụng vào bản nháp, chọn rõ giọng local và phong cách, rồi bấm đo để so thời lượng WAV với ngân sách dòng hiện tại. Tiếng Việt, desktop Qt, dark theme, mật độ và bảng/editor hiện có. Tham chiếu giới hạn: `autodub_gui/flow_draft_editor.py`, mockup `vg7-flow-draft`, `autodub_gui/tokens.py`; helper: `autodub/guided_script_flow_tts_fit.py`. Đã đọc CLAUDE, PLAN/VG7 guardrails và skill ui-ux-resource-navigator; không thêm tài nguyên bên ngoài.

Thêm một nhóm nhỏ ngay dưới ô sửa chữ/diff, trước các hành động editor hiện có: giọng, phong cách, ngân sách chỉ đọc, nút đo, nút hủy phép đo và vùng trạng thái cố định. Giữ bảng/chọn dòng/sửa chữ/áp dụng/hủy/lưu đã duyệt. Không thêm budget editor: ngân sách lấy từ `current_working_draft_line.duration_s`. Kế thừa token nền/panel/input/border/text/warning/danger/focus, Segoe UI 13px, heading 17px, khoảng cách bội 4px, radius 6/9px; production dùng tokens.py, CSS mockup chỉ là snapshot.

Không auto apply, stretch, rewrite, cloud, tải model, xác nhận approval, export, nghe thử hoặc chấm chất lượng. Không đổi bản nháp/preview hay trạng thái proof; kết quả đo chỉ nằm trong bộ nhớ UI, không mở rộng lưu tệp.

## Dữ liệu và điều kiện chạy

- Runtime đọc catalog **đã cài tại root ứng dụng được xác định**, `models/vieneu/voices.json`: hiện có danh sách object `name`/`label`; label để hiển thị, name để gửi helper. Không sao chép danh sách fixture vào app, không lấy catalog cloud, không suy giọng từ nhãn phong cách. Thiếu/hỏng/rỗng/không đọc được catalog thì báo đúng lỗi và khóa đo; giữ lựa chọn chỉ khi vẫn thuộc catalog hiện tại.
- Hai combobox ban đầu có placeholder, yêu cầu chọn rõ cả hai. Style hiện được helper hỗ trợ: `tu_nhien`, `tin_tuc`, `doc_truyen`; map nhãn bên dưới, không tự thêm khả năng.
- Chỉ đo dòng stable ID hiện chọn, parents/draft còn hợp lệ, không còn chữ chưa áp dụng, text không trắng và tối đa 300 ký tự, budget hữu hạn `0 < s <= 60`, local install hợp lệ. Chữ đang nhập phải do người dùng áp dụng bằng thao tác editor sẵn có; nút đo không áp dụng hộ.
- Snapshot request gồm current parents/draft hash, line ID, text hash, budget, voice/style và runtime/catalog identity. Kiểm lại trước launch và trước hiển thị. Đổi dòng, text (kể cả đang nhập), voice, style, budget, draft/parents hoặc catalog/runtime liên quan đều vô hiệu hiển thị ngay; không tự đo lại. Kết quả cũ không được gắn lại nếu đầu vào quay về giá trị trước.
- `duration_only`: thời lượng toàn WAV **bao gồm khoảng lặng**; không chứng minh có tiếng nói, độ tự nhiên, phát âm, ngữ nghĩa hay chất lượng. Dùng `duration_s`, `budget_s`, `overrun_s`; chỉ hiển thị số dương hữu hạn từ kết quả thành công, so sánh bằng giá trị gốc trước làm tròn. Chưa biết/lỗi/stale hiển thị “Chưa có số đo”, tuyệt đối không biến null thành 0. Fit chỉ nghĩa thời lượng không vượt ngân sách.

## Câu chữ tập trung — đề xuất chờ duyệt

Đây là nguồn copy đề xuất duy nhất cho nhóm TTS; mockup dùng các chuỗi này, chưa phải production copy. Sau một lần duyệt scoped, main mới đưa vào module copy Qt.

| Vị trí/trạng thái | Câu chữ đề xuất |
| --- | --- |
| Nhóm | Đo thời lượng TTS local |
| Trường | Giọng local / Chọn giọng đã cài · Phong cách / Chọn phong cách |
| Style | Tự nhiên / Tin tức / Đọc truyện |
| Hành động | Đo dòng đang chọn / Hủy phép đo |
| Ban đầu | Chưa có số đo. Chọn giọng và phong cách để đo dòng đã áp dụng. |
| Chưa áp dụng | Còn chữ chưa áp dụng. Áp dụng hoặc hủy trước khi đo. |
| Pending | Đang đo dòng đã chọn… Tối đa 90 giây. |
| Kết quả | Thời lượng WAV: {duration}s · Ngân sách: {budget}s · Không vượt ngân sách. |
| Vượt | Thời lượng WAV: {duration}s · Ngân sách: {budget}s · Vượt {overrun}s. |
| Stale | Đầu vào đã đổi. Số đo cũ hết hiệu lực; cần đo lại. Chưa có số đo. |
| Hủy | Đã hủy phép đo. Chưa có số đo. |
| Thiếu model/runtime | Bộ đọc local chưa sẵn sàng hoặc thiếu model offline. Chưa có số đo; kiểm tra cài đặt local. |
| Catalog lỗi | Không đọc được danh sách giọng đã cài. Chưa có số đo; kiểm tra cài đặt local. |
| Timeout | Đo quá thời gian cho phép. Chưa có số đo; có thể thử lại. |
| Lỗi tổng hợp | Không đo được thời lượng local. Chưa có số đo; kiểm tra cài đặt hoặc thử lại. |
| Caveat luôn hiện | Chỉ đo thời lượng WAV, gồm khoảng lặng; chưa đánh giá tiếng nói hay chất lượng. |

Pending khóa launch để không có hai worker; hủy vẫn dùng được. Nếu sửa đầu vào khi pending: chuyển stale, yêu cầu dừng worker, chỉ cho đo lại sau khi cleanup hoàn tất. Error/cancel không giữ số đo trước. Dòng/parents không hợp lệ khóa đo cùng editor; lỗi có nội dung chữ, không chỉ màu. Nhãn form, focus, thứ tự Tab và live status cần giữ trong Qt.

## Điều kiện kỹ thuật trước production Qt — rủi ro chưa giải quyết

Helper hiện dùng **blocking `subprocess.run`** (mặc định 80s, chấp nhận tối đa 90s); timeout giết và chờ child, TemporaryDirectory dọn WAV khi return. Helper chưa có cancel handle. **Không gọi trên GUI thread; chỉ bọc QThread cũng chưa giải quyết hủy/đóng.** Đây là rủi ro triển khai còn mở, không phải tích hợp đã sẵn sàng.

Main cần hoàn thiện lifecycle cancellable tối thiểu trong đường gọi helper/worker hiện có: controller sở hữu job/process handle, chạy ngoài UI thread (QProcess hoặc worker có Popen được quản lý), timeout tổng tối đa 90s tính từ launch bao gồm warm-up, một launch tại một thời điểm. Hủy, đóng dialog/window hoặc invalidation phải dừng process và child liên quan, đóng stdin/pipes, reap process, dọn WAV/temp trên mọi nhánh; bỏ callback muộn qua job generation ID. Không terminate QThread để giả hủy. GUI vẫn đáp ứng trong cleanup; không destroy owner khi worker còn sống. Nếu đóng bị từ chối bởi dirty-text dialog, không phá nội dung editor; khi đóng được chấp nhận phải hoàn tất cleanup. Không thêm một helper đo khác hoặc mở rộng vòng helper ngoài phần lifecycle cần thiết này.

Windows native: resolve installation root theo app hiện tại, không theo cwd hay tìm sibling install. Python local là `.venv-vieneu/Scripts/python.exe`; Unix development dùng `.venv-vieneu/bin/python`. Giữ `models/vieneu`, marker `installed_ok.json`, worker path theo packaging thật; cần xác minh đường dẫn worker trong bản PyInstaller, không suy từ source checkout. Dùng argv không shell, UTF-8, hỗ trợ đường dẫn có dấu/khoảng trắng, dọn handle trước xóa temp trên Windows; kill/reap process tree phải kiểm trên Windows, không giả POSIX signal hoạt động tương đương. Local offline flags hiện có giữ nguyên; thiếu model/cache/voice, protocol lỗi, nonzero exit, WAV thiếu/hỏng/partial hoặc timeout đều trả lỗi trung thực, không tải/fallback/cloud và không dùng WAV dở. Chỉ đưa chẩn đoán hữu hạn an toàn ra UI, không raw stderr.

## Một lần duyệt và việc tiếp theo

Main xin **một approval scoped** cho nhóm điều khiển, quy tắc trạng thái/invalidation, copy trong bảng và phần lifecycle tối thiểu nêu trên; không xin duyệt lại editor đã duyệt. Sau duyệt mới triển khai native Qt và xác minh pending/fit/overrun/error/stale, duplicate, timeout, cancel/close, late callbacks, offline missing assets và Windows paths/cleanup. Không cần thêm tính năng hay helper work ngoài ranh giới này.

Mockup mở trực tiếp bằng file, tất cả giọng/timing/lỗi đều **synthetic**, không phải catalog thật hoặc model output. Có fixture vừa/vượt/thiếu model/timeout/lỗi catalog; đổi text/voice/style/budget fixture làm stale, hủy dừng timer mô phỏng. Budget input chỉ là công cụ fixture, production là chỉ đọc. Không IO/network/libs/assets/server. Kiểm tra phiên này chỉ parser HTML và cú pháp JS; không chạy application test/model. Chưa kiểm browser/screen reader/native Windows; mockup không chứng minh lifecycle process hay chất lượng TTS.

Kết quả kiểm tra artifact: Python3 `HTMLParser.feed` đọc được HTML; `node --check` inline JS đạt; `git diff --check` cho hai đường dẫn không báo lỗi. Lượt đầu dùng alias `python` không tồn tại nên không chạy; đã chạy lại thành công bằng `python3`. Parser/cú pháp không thay thế kiểm tra tương tác bằng browser.
