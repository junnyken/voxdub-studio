# VoxDub Studio

**Lồng tiếng Việt cho video nước ngoài — tự động, chạy trên máy bạn, miễn phí.**

Ứng dụng desktop cho Windows. Dán link YouTube / TikTok / Douyin / Bilibili (hoặc chọn file trên máy), chọn giọng đọc, bấm chạy — nhận về video đã lồng tiếng Việt, **giữ nguyên nhạc nền và hiệu ứng âm thanh gốc**, kèm phụ đề và trình chỉnh sửa từng câu.

Nghe-chép, lồng tiếng, phụ đề, xuất video đều **chạy offline trên máy bạn**, không cần API key, không gửi video đi đâu.

```
Link / File video
   ├─► Tải về  ──►  Tách âm thanh  ──►  Tách nhạc nền (Demucs)
   │                       │
   │                       └──►  Nghe-chép lời gốc (Whisper / Paraformer)
   │                                     │
   │                                     └──►  Dịch sang tiếng Việt
   │                                                  │
   │                                                  └──►  Đọc thành giọng Việt (VieNeu)
   │                                                              │
   └───────────────────────────────────────────►  Khớp thời gian  ┘
                                                        │
                                    Trộn nhạc nền + phụ đề + che chữ gốc
                                                        │
                                                  dubbed_video.mp4
```

---

## Mục lục

1. [Cài đặt trong 5 phút](#1-cài-đặt-trong-5-phút)
2. [Chạy video đầu tiên](#2-chạy-video-đầu-tiên)
3. [Bước dịch — hai cách](#3-bước-dịch--hai-cách)
4. [Hướng dẫn từng trang](#4-hướng-dẫn-từng-trang)
5. [Kết quả nằm ở đâu](#5-kết-quả-nằm-ở-đâu)
6. [Cài thêm (không bắt buộc)](#6-cài-thêm-không-bắt-buộc)
7. [Câu hỏi thường gặp](#7-câu-hỏi-thường-gặp)
8. [Dành cho lập trình viên](#8-dành-cho-lập-trình-viên)
9. [Ủng hộ tác giả](#9-ủng-hộ-tác-giả)

---

## 1. Cài đặt trong 5 phút

> **Trước khi cài, chọn 1 trong 2 cách chạy:**
> - **Tự build/tự chạy từ mã nguồn này** (theo hướng dẫn dưới) → **100% offline, miễn phí, không kết nối máy chủ nào**, kể cả bước dịch (mặc định dịch tay: app ghi sẵn lời nhắc, bạn dán vào ChatGPT/Gemini).
> - **Tải bản `.exe` build sẵn từ tác giả** (nếu có công bố ở trang GitHub) → phần lồng tiếng chính vẫn miễn phí/offline như trên, nhưng bản build sẵn thường trỏ tới máy chủ của tác giả để bật tính năng **dịch tự động** (tốn Vox — hệ tín dụng trả trước, xem trang Tài khoản trong app). Đây không phải yêu cầu bắt buộc — bạn luôn tắt được ở Cài đặt và quay về dịch tay.
>
> App tự nói rõ đang ở chế độ nào ngay màn chào lần đầu, và trang Trợ giúp (mục "Ứng dụng này có tốn phí không?") — không đoán, không giấu.

### Bạn cần chuẩn bị 2 thứ

| Cần gì | Tải ở đâu | Lưu ý |
|---|---|---|
| **Python 3.10 trở lên** | <https://www.python.org/downloads/> | Khi cài **NHỚ TÍCH ô "Add Python to PATH"** — quên bước này là mọi thứ sau đó không chạy |
| **ffmpeg (bản full)** | <https://www.gyan.dev/ffmpeg/builds/> — file `ffmpeg-release-full.7z` | Giải nén ra ví dụ `C:\ffmpeg`, rồi thêm `C:\ffmpeg\bin` vào **PATH** của Windows |

<details>
<summary><b>Cách thêm ffmpeg vào PATH (bấm để xem)</b></summary>

1. Giải nén file `.7z` vừa tải (dùng [7-Zip](https://www.7-zip.org/) nếu Windows không mở được)
2. Đổi tên thư mục vừa giải nén thành `ffmpeg`, chép vào ổ `C:\` → được `C:\ffmpeg\bin\ffmpeg.exe`
3. Bấm phím Windows, gõ **"environment variables"** → mở **"Edit the system environment variables"**
4. Bấm **Environment Variables…** → ở khung dưới chọn dòng **Path** → **Edit** → **New** → dán `C:\ffmpeg\bin` → **OK** hết
5. **Mở lại** Command Prompt, gõ `ffmpeg -version`. Hiện ra một đống chữ = xong.

</details>

### Rồi chạy 1 file

Tải mã nguồn về (bấm **Code → Download ZIP** ở trang GitHub, hoặc `git clone`), giải nén, rồi:

> **Đúp chuột vào `cai_dat.bat`**

File này tự làm hết:

| Bước | Nội dung |
|---|---|
| 1 | Kiểm tra Python |
| 2 | Kiểm tra ffmpeg |
| 3 | Cài thư viện Python (`requirements.txt`) |
| 4 | Tạo file cấu hình `.env` |
| 5 | Cài bộ nghe-chép **Whisper** và bộ giọng đọc **VieNeu** |

Lần đầu tải về khoảng **1–2 GB** (model AI) nên hơi lâu. **Chạy lại `cai_dat.bat` lúc nào cũng an toàn** — phần nào đã xong sẽ được bỏ qua, không tải lại.

### Mở ứng dụng

> **Đúp chuột vào `chay_app.bat`**

<details>
<summary><b>Nếu bạn thích gõ lệnh hơn</b></summary>

```bash
pip install -r requirements.txt
copy .env.example .env
py scripts/setup_whisper.py      # bộ nghe-chép, ~1 GB
py scripts/setup_vieneu.py       # bộ giọng đọc, ~300 MB
py -m autodub_gui                # mở app
```

</details>

---

## 2. Chạy video đầu tiên

1. Mở app → thanh bên trái chọn **Tạo dự án**
2. **Dán link video** (hoặc bấm chọn file `.mp4` trên máy)
3. Chọn **ngôn ngữ gốc** của video — tiếng Trung, tiếng Anh, tiếng Hàn…
4. Chọn **giọng đọc** — bấm nghe thử trước cũng được
5. Bấm **Bắt đầu lồng tiếng** rồi ngồi chờ

Xong, app cho bạn 3 nút: **mở video**, **mở thư mục**, **chỉnh sửa từng câu**.

> **Chạy dở bị tắt giữa chừng?** Không mất gì. Mọi bước đều lưu ra file — vào trang **Dự án**, mở lại dự án đó, app chạy tiếp từ đúng chỗ đã dừng.

---

## 3. Bước dịch — hai cách

Cả pipeline chạy offline, **trừ bước dịch**. Bạn chọn một trong hai:

### Cách A — Dịch tay (mặc định, không cần cấu hình gì)

Chạy tới bước dịch, app dừng lại và ghi sẵn file `TRANSLATE_PENDING.txt` ngay trong thư mục dự án. File đó là hướng dẫn từng bước, có kèm sẵn lời nhắn viết hoàn chỉnh để gửi cho AI:

1. Bấm nút **Mở hướng dẫn** trong app (mở `TRANSLATE_PENDING.txt` bằng Notepad)
2. Làm theo 3 bước ghi trong đó: copy `data/transcript_original.json` → dán vào **ChatGPT / Gemini** cùng lời nhắn có sẵn → lưu kết quả thành `data/transcript_vi.json`
3. Quay lại app bấm **Đã dịch xong, tiếp tục**

Miễn phí, không giới hạn, chất lượng tuỳ AI bạn dùng.

### Cách B — Dịch tự động (cần tự dựng máy chủ)

Thư mục `control_server/` chứa sẵn một backend Node.js làm việc dịch. Dựng theo `control_server/README.md`, rồi điền địa chỉ vào `.env`:

```ini
VOXDUB_API_URL=http://localhost:3001
```

Từ đó pipeline chạy một mạch từ link tới video hoàn chỉnh, không cần thao tác tay.

> Để **trống** `VOXDUB_API_URL` = chạy thuần trên máy. App tự ẩn mọi thứ liên quan tới máy chủ và dùng Cách A.

### Dịch chuẩn hơn — điền ngữ cảnh video

Trang **Dịch thuật** trên thanh bên có mấy ô giúp bản dịch bám sát video hơn (áp dụng cho cả hai cách):

| Ô | Ví dụ |
|---|---|
| Chủ đề | `review công nghệ`, `phim cổ trang`, `vlog ẩm thực` |
| Xưng hô | `mình – các bạn`, `tôi – anh em`, `huynh – muội` |
| Thuật ngữ cố định | `内卷 = nội quyển`, mỗi dòng một cặp |
| Ghi chú văn phong | `giọng trẻ trung, nhiều tiếng lóng` |

---

## 4. Hướng dẫn từng trang

### Tạo dự án — làm 1 video

Ngoài link và giọng đọc, các tuỳ chọn đáng chú ý:

- **Nhạc nền**: `Demucs` tách hẳn giọng khỏi nhạc (chất lượng cao nhất, mặc định) — hoặc `Duck` giảm nhỏ tiếng gốc khi có giọng đọc (nhanh hơn nhiều)
- **Phụ đề**: không / **rời** (file `.srt`, bật tắt được trong trình phát) / **ghi thẳng vào hình** (luôn hiện, hợp đăng TikTok)
- **Phụ đề & che chữ…**: mở khung xem trước ngay trên khung hình video — **kéo thả** dòng phụ đề để đặt vị trí, chỉnh font/cỡ/màu/viền thấy ngay, và **khoanh vùng bằng chuột** để che mờ chữ Trung trên hình

### Xử lý hàng loạt — nhiều video một lượt

Dán link vào ô, **mỗi dòng một video**:

```
https://youtu.be/abc123
https://youtu.be/def456 | nữ
https://www.douyin.com/video/789 | nam
# dòng bắt đầu bằng # là ghi chú, bỏ qua
```

- Giọng đọc và ngôn ngữ chọn một lần cho cả loạt; muốn video nào khác giọng thì thêm `| nam` hoặc `| nữ` ở cuối dòng
- **Tiến độ tự lưu** vào `batch_state.json` — tắt app mở lại, dán lại danh sách cũ, video đã xong tự bỏ qua

### Trình chỉnh sửa — sửa từng câu

- Bảng liệt kê từng câu, bản gốc và bản dịch cạnh nhau
- Bấm **▶** nghe thử câu đó; **nhấp đôi** vào ô bản dịch để sửa
- Sửa bao nhiêu câu tuỳ thích rồi bấm **Lưu tất cả và đọc lại** một lần — app chỉ đọc lại đúng những câu đã sửa
- Bấm **Xuất video** khi ưng. Cạnh đó có sẵn nút tải riêng file `.SRT`, `.ASS` hoặc MP3 lồng tiếng.

### Giọng đọc AI

Thư viện giọng có bộ lọc theo **giới tính / vùng miền / phong cách**, nút **nghe thử** từng giọng. Repo đi kèm sẵn **120 giọng mẫu** trong `voices/preset_voices_vn/`.

**Thêm giọng của riêng bạn:** chọn một file WAV/MP3/M4A/FLAC dài khoảng 3–10 giây (nói rõ, không nhạc nền, tối thiểu 1 giây), đặt tên + chọn giới tính/vùng miền — app tự học giọng theo kiểu "zero-shot" (không cần bạn gõ lại đúng câu nói trong file) và thêm vào thư viện.

> Không dùng tính năng này để giả mạo giọng người khác.

### Phụ đề

Các bộ kiểu dựng sẵn: `clean`, `bold_yellow`, `box`, `tiktok`, `karaoke`, `cinema`. Chỉnh được vị trí, font, cỡ chữ, viền, bóng, nền mờ kiểu CapCut, số chữ mỗi dòng.

Chế độ **karaoke** làm chữ nhảy theo giọng đọc; bật *Khớp mốc chữ thật* để app nghe lại chính giọng vừa tạo và căn chuẩn từng cụm (thêm khoảng 30–60 giây mỗi video).

### Tải xuống

Chỉ tải video về, không lồng tiếng. Dán nhiều link một lượt. Hỗ trợ cookies trình duyệt cho video cần đăng nhập.

### Báo cáo chất lượng

Đọc `quality_report.json` của một dự án: bao nhiêu câu khớp đẹp, câu nào bị nén hoặc dồn trễ, câu nào chồng tiếng. Xem trang này để biết cần sửa tay câu nào.

### Cài đặt

Có một **nút vặn tổng** là `QUALITY_PRESET`: `fast` / `balanced` (khuyên dùng) / `quality`. Chỉnh mục chi tiết nào thì mục đó ghi đè preset.

| Thẻ | Nội dung chính |
|---|---|
| Cơ bản | Model Whisper, bộ nhận dạng, thư mục xuất, ngôn ngữ mặc định, tên hiển thị |
| Hiệu suất | Số việc chạy song song, số luồng giọng đọc |
| Nâng cao | Tốc độ video/giọng, ngân sách ký tự mỗi giây, chống chồng tiếng, âm lượng, dọn file trung gian |

---

## 5. Kết quả nằm ở đâu

Mỗi lần chạy tạo một thư mục trong `output/`:

```
output/VN/20260809103000_vi/
├── dubbed_video.mp4            ← VIDEO HOÀN CHỈNH (thứ bạn cần)
├── transcript_vi.srt           ← phụ đề tiếng Việt rời
├── youtube/                    ← tiêu đề, mô tả, hashtag, prompt thumbnail
└── data/                       ← file kỹ thuật, dùng để chạy tiếp & sửa câu
    ├── transcript_original.json/.srt   ← lời gốc app nghe được
    ├── transcript_vi.json              ← bản dịch tiếng Việt
    ├── original_audio.wav, vocals.wav, no_vocals.wav
    ├── audio_vi_full.wav               ← toàn bộ giọng đọc đã ghép
    ├── segments/                       ← giọng đọc từng câu (cache)
    ├── quality_report.json             ← chấm điểm khớp thời gian + kiểm output ffprobe
    └── timing_guide.json               ← liệt kê câu bị lệch, cần sửa tay
```

### Quy trình duyệt preview trước khi render toàn bộ

Có thể chạy theo vòng an toàn: **chép lời/dịch → nghe thử → duyệt → chạy bản đầy đủ**.

```bash
voxdub dub --file input.mp4 --preview-seconds 30 --output-dir output
# Sau khi nghe và kiểm tra giọng/xưng hô:
voxdub dub --file input.mp4 --output-dir output
```

Thư mục preview luôn có hậu tố `-preview30s`, không được coi là bản cuối. Đây là
workflow duyệt lấy cảm hứng từ `stickman-video-director`; VoxDub vẫn dùng pipeline
FFmpeg hiện tại, không tạo thêm một renderer khác.

### Kiểm tra release bằng CLI

```bash
voxdub marketing-release-check \\
  --video benchmarks/assets/matbao/matbao-demo-preview-branded-23s.mp4 \\
  --quality benchmarks/assets/matbao/matbao-demo-preview-quality.json \\
  --metadata benchmarks/assets/matbao/matbao-demo-preview-metadata.json \\
  --output benchmarks/assets/matbao/matbao-demo-release-gate.json
```

Exit `0` chỉ khi technical gate và Marketing/Brand approval đều có. Exit `2` nghĩa là
preview vẫn bị khóa phát hành; lệnh không public hoặc deploy.


Sau khi technical quality pass, hệ thống tạo manifest local kèm SHA-256 cho preview,
metadata và asset. Manifest không public/deploy tự động; Marketing/Brand approval
vẫn bắt buộc để chuyển `ready_for_release=true`.


Preview kỹ thuật đạt quality gate chưa đồng nghĩa được phát hành. Release gate kiểm tra
thêm metadata/asset và yêu cầu người duyệt Marketing/Brand:

```text
technical quality pass
+ approved_by
+ review_note
→ ready_for_release
```

Gate hiện tại của preview Mắt Bão nằm ở asset local:
`benchmarks/assets/matbao/matbao-demo-release-gate.json`.


Preview branded có thể kiểm tra kỹ thuật bằng `autodub.preview_quality.quality_gate()`:

- Duration.
- Audio/video stream.
- Integrated loudness.
- True peak.

Preview Mắt Bão hiện đã đo đạt khoảng `-16.5 LUFS` và `-1.3 dBTP`; artifact nằm
trong thư mục asset local và không commit vào Git.


Sau khi có Product Brief và `script_formula.json`:

```bash
voxdub script-generate \\
  --brief product-brief.json \\
  --formula script_formula.json \\
  --output product-scripts.json
```

Lệnh tạo ba hướng `safe`, `balanced`, `strong_hook`, nhưng luôn yêu cầu người dùng
review trước khi dựng; không tự bịa proof hoặc claim.


Dùng `script-formula` để phân loại cấu trúc từ `script_analysis.json`. Dùng
[product-brief.example.json](benchmarks/product-brief.example.json) làm mẫu input
cho giai đoạn sinh kịch bản; hệ thống bắt buộc có proof points và forbidden claims,
không tự bịa thông tin sản phẩm.


Trạng thái chi tiết: [docs/PHASE1_S1_STATUS.md](docs/PHASE1_S1_STATUS.md).

Lệnh phân tích cấu trúc từ breakdown và transcript:

```bash
voxdub script-analyze \\
  --breakdown breakdown.json \\
  --transcript transcript_original.json \\
  --output script_analysis.json
```

Nếu chưa có transcript, hệ thống chỉ báo pacing/shot structure và ghi rõ giới hạn;
không tự bịa hook, problem, proof hoặc CTA.


Để đánh giá shot detection trên nhiều video, xem [benchmarks/README.md](benchmarks/README.md).
Lệnh `voxdub shot-benchmark` chỉ nhận ground truth do người dùng gán nhãn và tính
precision/recall/F1. Chưa đạt gate thì `voxdub analyze` chỉ tạo timeline review-only;
không tự động điều khiển timeline dubbing.


Có thể kiểm tra nhanh capability của máy hoặc dùng trong CI:

```bash
voxdub doctor
voxdub doctor --json
```

Lệnh sẽ kiểm tra bản FFmpeg, các filter `loudnorm`, `subtitles`, `xfade`,
`drawtext` và trả exit code `1` nếu chưa đủ capability.


`rea-video` không nằm trong dependency chính. Cài nó trong virtualenv riêng rồi gọi:

```bash
# Cài theo hướng dẫn upstream vào .venv-rea, sau đó:
voxdub analyze --file input.mp4 --output-dir output/rea-analysis
# Nếu CLI không nằm trong PATH:
voxdub analyze --file input.mp4 --output-dir output/rea-analysis \\
  --rea-video-bin .venv-rea/bin/rea-video
```

Lệnh này mặc định không gọi VLM bên ngoài và tạo `breakdown.json` cùng báo cáo shot.
Muốn bật VLM phải dùng `--vlm` và tự chịu chi phí/quyền riêng tư của nhà cung cấp.
Kết quả là dữ liệu tham khảo cho storyboard/Flow Blueprint; không tự thay đổi transcript
hay chạy lại pipeline dub.

Mọi bước đều **cache theo file**: xoá file nào thì riêng bước đó chạy lại, phần còn lại giữ nguyên.

> Muốn tiết kiệm ổ cứng, bật `AUTO_CLEAN_INTERMEDIATES=true` — nhưng dự án đã dọn thì **không sửa từng câu hay xuất lại được nữa**.

---

## 6. Cài thêm (không bắt buộc)

Mỗi mục là một file `.bat`, đúp chuột là chạy:

| File | Làm gì | Dung lượng |
|---|---|---|
| `cai_them_paraformer.bat` | Bộ nghe tiếng Trung **Paraformer** — chính xác hơn Whisper và nhanh hơn trên CPU. Cài xong app tự dùng cho video tiếng Trung. | ~520 MB |
| `cai_them_douyin.bat` | Trình duyệt Chromium để tải video **Douyin** thẳng từ link | ~170 MB |
| `nap_giong_doc.bat` | Nạp 120 giọng mẫu trong `voices/` vào app. Thả thêm file `.wav` vào `voices/custom/` rồi chạy lại để thêm giọng riêng. | — |

Cần GPU NVIDIA để Whisper và Demucs chạy nhanh hơn? App tự phát hiện và dùng, không cần cấu hình gì.

---

## 7. Câu hỏi thường gặp

**Lần đầu chạy rất lâu?**
Whisper và Demucs phải tải model về (vài GB, **một lần duy nhất**). Từ lần thứ hai trở đi nhanh hơn hẳn.

**Máy không có card đồ hoạ có chạy được không?**
Được hết. Whisper chạy CPU tốt (chọn model `medium`), giọng đọc VieNeu vốn được thiết kế cho CPU (~1 giây/câu). Có GPU thì tự nhanh hơn.

**Lỗi `No such filter: subtitles` khi ghi phụ đề vào hình?**
ffmpeg của bạn thiếu libass. Cài lại bản **full** từ gyan.dev, hoặc tạm chuyển phụ đề sang chế độ **rời**.

**Giọng đọc bị chồng lên nhau / nhanh quá?**
Tiếng Việt thường dài hơn tiếng gốc khoảng 20%. Ba cách xử lý, thử theo thứ tự:
1. Vào **Trình chỉnh sửa**, viết lại những câu dài cho ngắn gọn hơn
2. Giảm `TRANSLATE_CPS_BUDGET` (mặc định `12.5`) để bản dịch tự ngắn lại
3. Đặt `VIDEO_SPEED=0.9` — làm chậm cả video một chút để có thêm chỗ trống

Câu nào bị lệch đều được liệt kê trong `data/timing_guide.json` và trang **Báo cáo chất lượng**.

**Không tải được video Douyin?**
Chạy `cai_them_douyin.bat`. Một số video vẫn cần cookies đăng nhập — trang **Tải xuống** có hỗ trợ.

**Chạy `cai_dat.bat` bị lỗi giữa chừng?**
Cứ chạy lại. Script được viết để chạy lại nhiều lần vô hại — phần đã xong sẽ bỏ qua.

**App báo thiếu bộ giọng đọc?**
Chạy lại `cai_dat.bat` (bước 5), hoặc gõ `py scripts/setup_vieneu.py`.

**Tôi có phải trả tiền gì không?**
Không. Toàn bộ pipeline chạy trên máy bạn. Chỉ khi bạn tự dựng máy chủ dịch ở [Cách B](#cách-b--dịch-tự-động-cần-tự-dựng-máy-chủ) thì mới phát sinh chi phí API của chính bạn.

---

## 8. Dành cho lập trình viên

### Cấu trúc

```
autodub/                 # lõi pipeline, không phụ thuộc GUI
├── pipeline.py          # DubPipeline — chạy đủ các bước, cache theo file
├── editor.py            # sửa câu / đọc lại / xuất lại
├── batch.py             # chạy hàng loạt, state crash-safe
├── config.py            # Settings đọc từ .env, validate lười
├── workdir.py           # bố cục thư mục dự án (data/, youtube/)
├── progress.py          # ProgressEvent callback + cancel
├── media/               # download, audio, video, phụ đề, che chữ, Demucs
├── speech/              # ASR (Whisper, Paraformer) + TTS (VieNeu, CapCut)
├── text/                # SRT, karaoke ASS, dịch, TRANSLATE_PENDING.txt
├── content/             # tiêu đề/mô tả/hashtag + prompt thumbnail
└── saas_client.py       # cổng duy nhất tới máy chủ dịch (tuỳ chọn)

autodub_gui/             # giao diện PySide6, dark theme
├── app.py               # MainWindow — thanh bên + các trang
├── workers.py           # QThread cho từng việc nặng
├── pages/               # mỗi trang một file
├── ui/                  # widget dùng chung
├── video/               # trình phát + timeline
├── theme.py             # QSS
└── tokens.py            # design tokens — file DUY NHẤT chứa mã màu

scripts/                 # cài đặt & đóng gói (mỗi script chạy lại được)
control_server/          # backend Node.js cho bước dịch (tuỳ chọn)
voices/preset_voices_vn/ # 120 giọng mẫu, đi kèm repo
tests/                   # 584 test
```

### Nguyên tắc thiết kế

- **Mỗi thành phần nặng một virtualenv riêng** — `.venv-vieneu` (ONNX, không torch), `.venv-whisper`, `.venv-asr`. Môi trường chính nhẹ, không xung đột phiên bản.
- **Cache theo file, không theo bộ nhớ** — mọi bước ghi kết quả ra đĩa, nên chạy tiếp sau khi tắt máy là chuyện bình thường.
- **Máy chủ là tuỳ chọn** — `saas_client.is_configured()` là chốt duy nhất; không cấu hình thì mọi thứ tự rẽ sang chế độ chạy thuần trên máy.
- **`tokens.py` là nơi duy nhất có mã màu** — không hardcode màu ở chỗ khác.

### Chạy test

```bash
py -m pytest -q
```

### Đóng gói `.exe`

```bash
py scripts/build_exe.py
```

Góp ý và báo lỗi: <https://github.com/junnyken/voxdub-studio/issues>

---

## 9. Ủng hộ tác giả

Dự án này miễn phí và mã nguồn mở. Nếu nó giúp ích cho bạn, có thể mời tác giả một ly cà phê:

| | |
|---|---|
| **Ngân hàng** | MB Bank |
| **Số tài khoản** | `0983832373` |
| **Chủ tài khoản** | TRAN TAN THANH |

Cảm ơn bạn rất nhiều. Một ngôi sao ⭐ trên GitHub cũng đã là động lực lớn.

---

## Giấy phép

Mã nguồn theo giấy phép **MIT** — xem [LICENSE](LICENSE).

Các model AI mà app tải về (VieNeu, Whisper, Paraformer, Demucs) có giấy phép riêng của từng dự án; kiểm tra trước khi dùng cho mục đích thương mại.

**Xin đừng dùng để giả mạo giọng người khác, hoặc lồng tiếng nội dung vi phạm bản quyền.**
