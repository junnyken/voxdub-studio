# Cổng nhận asset demo sản phẩm Mắt Bão

## Video demo đưa vào đâu?

Đưa video demo Vibe Host, Sendify, domain, hosting, cloud server hoặc sản phẩm khác
vào:

```text
/home/coder/workspace/projects/voidmix/benchmarks/assets/matbao/demo-videos/inbox/
```

Hỗ trợ `.mp4`, `.mov`, `.mkv`, `.webm`.

## Ảnh/screenshot đưa vào đâu?

Đưa screenshot dashboard, website, domain search, Vibe Host, Sendify hoặc Cloud Server
vào:

```text
/home/coder/workspace/projects/voidmix/benchmarks/assets/matbao/product-screens/
```

## Manifest local

Sau khi render preview, kiểm tra các file:

```text
matbao-demo-release-manifest.json
matbao-demo-preview-quality.json
matbao-demo-preview-metadata.json
```

Manifest ghi SHA-256 để đối chiếu file trước khi chuyển giao. `ready_for_release`
chỉ thành `true` sau khi technical gate pass và có Marketing/Brand approval.

- Chỉ gửi asset được Mắt Bão cho phép dùng trong preview/marketing nội bộ.
- Không đưa secret, API key, token, dữ liệu khách hàng hoặc thông tin cá nhân vào ảnh/video.
- Nếu chưa rõ quyền sử dụng, đặt vào `demo-videos/quarantine/`.
- Tất cả thư mục asset đã bị `.gitignore`, không commit vào repository.
- Không dùng video đối tác benchmark làm footage cho video Mắt Bão.

## Sau khi upload

Nhắn: **Đã đưa asset demo Mắt Bão vào inbox**.

Mình sẽ kiểm tra metadata/hash local, phát hiện màn hình có thông tin nhạy cảm ở mức
cơ bản, tạo contact sheet và nối asset vào storyboard nhiều cảnh. Asset không được tự
upload ra ngoài.
