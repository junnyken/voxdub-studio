# v3.17.23 — bản desktop Windows và đóng gói QUICK

VoxDub Studio tiếp tục dùng PyInstaller onedir trên Windows 64-bit.
Tệp phân phối: `VoxDub-Studio-v3.17.23-win64.zip`, kèm tệp `.zip.sha256`.
Giải nén ra thư mục riêng rồi mở `VoxDub.exe`; giữ lại bản cũ và dữ liệu
người dùng trước khi chuyển bản.

- Gói chính thức bổ sung **FFmpeg và ffprobe thật**, lấy từ thư mục công cụ
  của Chocolatey, không sao chép shim trên PATH. Cả hai được chạy kiểm phiên
  bản trước và sau khi sao chép với PATH chỉ còn System32.
- Thêm cổng QUICK trên chính `VoxDub.exe` đã đóng gói trước khi nén và phát
  hành. Cổng kiểm ba profile, frame giải mã và âm thanh có tín hiệu; lỗi hoặc
  quá hạn đều chặn phát hành. Các cổng dub thật, cài sạch, nâng cấp và ca âm
  hiện có được giữ nguyên.
- Tên ZIP lấy từ APP_VERSION; tag phải khớp phiên bản. Chạy tay trên nhánh
  chỉ tạo candidate, không đăng GitHub Release.
- CI tạo SHA256 cho ZIP ứng viên và tải lại ZIP sau khi đăng để đối chiếu.
  Nếu tải lại sai hash, main phải rút bản phát hành để điều tra.

## Bằng chứng và giới hạn

Automated Windows/DPI đã passed ở các commit đã biết `9aebdad` / `8684e96`.
Đây là bằng chứng tự động ở các commit đó, **không** phải kết quả CI của
v3.17.23 cuối cùng. Final release CI trên đúng commit/tag vẫn cần chạy và
đạt toàn bộ cổng trước khi coi bản này đã phát hành thành công.

Chưa tuyên bố human UAT, nghe đánh giá chất lượng, nghiệm thu GUI của gói
cuối, hoặc nâng cấp thực tế đã đạt. Cổng nâng cấp tự động chỉ là bằng chứng
của lượt CI tương ứng. Không có thay đổi AI/server/UI nào được mô tả là đã
nghiệm thu trong ghi chú này; main quyết định tích hợp AI trước khi chốt
commit phát hành và cập nhật ghi chú theo kết quả thật.

## Điều kiện phát hành và khôi phục

Main xác minh mốc release cũ thực sự tồn tại cùng asset đúng tên. Workflow
hiện giữ mốc đã ghi nhận `v3.17.21`, vì việc `v3.17.22` đã được đăng chưa
được kiểm chứng trong lượt chuẩn bị này. Nếu v3.17.22 là release liền trước
thực tế, main đổi mốc ghim và chạy lại CI trước khi phát hành.

Chưa tạo tag, đẩy git, đăng release hoặc thay production trong lượt chuẩn
bị. Main sở hữu các thao tác đó. Khi cần rollback, dừng quảng bá/rút bản
v3.17.23 lỗi, giữ asset bản ổn định trước và hướng dẫn dùng lại thư mục cũ;
không xóa cấu hình, model, môi trường phụ hoặc dữ liệu dự án. Cần kiểm tra
cấu hình updater thực tế trước mọi thay đổi production.
