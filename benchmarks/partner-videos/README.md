# Partner video intake

## Đưa video vào đâu?

Đặt video đối tác vào thư mục này trong workspace:

```text
/home/coder/workspace/projects/voidmix/benchmarks/partner-videos/inbox/
```

Trong VS Code, mở thư mục project `voidmix`, sau đó mở:

```text
benchmarks → partner-videos → inbox
```

Kéo/thả các file `.mp4`, `.mov`, `.mkv`, `.webm` vào `inbox`.

## Điều kiện sử dụng

Chỉ đưa video vào nếu đã được đối tác cho phép dùng cho benchmark nội bộ. Video
không được commit, không được đưa vào GitLab/GitHub, và không được tự động upload
ra ngoài. Các thư mục `inbox`, `quarantine`, `accepted` đều đã được `.gitignore`.

Nếu video có dữ liệu nhạy cảm hoặc chưa chắc quyền sử dụng, đặt vào:

```text
benchmarks/partner-videos/quarantine/
```

không chạy phân tích cho tới khi xác nhận quyền.

## Sau khi upload

Báo lại trong chat: **“Đã đưa video vào inbox”**. Agent sẽ chỉ đọc metadata/hash trước:

- filename
- SHA-256
- duration
- resolution
- codec
- audio/video streams
- phát hiện file trùng

Sau đó mới chuyển những video được phép sang `accepted/` và tạo manifest nhãn trống.
Boundary shot vẫn phải do người duyệt xác nhận, không lấy prediction làm ground truth.

## Không làm

- Không gửi video vào Git.
- Không đặt video vào `output/` để tránh lẫn artifact pipeline.
- Không dùng link công khai nếu đối tác chưa cho phép tải.
- Không benchmark video trùng như hai mẫu độc lập.
