# Các phần còn lại sau multi-format preview

## A/B measurement

`ab_measurement.py` tạo manifest không có số liệu giả. Sau khi phát hành các variant,
điền observation từ platform (impressions, views, watch time, completion, CTR,
conversions). Preview local không được coi là dữ liệu hiệu quả.

## Windows packaged verification

Chạy trên Linux:

```bash
bash scripts/verify_windows_release.sh
```

Script chỉ kiểm tra import/compile/spec; vẫn cần build `.exe` và chạy smoke test trên
Windows thật trước khi phát hành.

## Public/deploy

Chưa tự động public vì chưa có target URL/account/deploy approval. Release package
local đã có checksum; bước public cần target cụ thể và runbook riêng.
