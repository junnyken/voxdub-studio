# I0-SB-FF — FFmpeg xác định trong sandbox bản Windows

- Ngày: 02/12/2026.
- Trạng thái: **ĐẠT gate Windows clean/upgrade/ca âm** tại `a0923fb`, run `46857240040`; main đã đọc artifact evidence. Chưa kiểm tương tác GUI Windows và chưa publish release.
- Baseline: `359f9c48e379a14be86ac4b531f17280000bd883`.
- Phạm vi: packaged storyboard clean-install/upgrade, không xử lý Vibe Host 403.

## Context

Windows dry-run [46842889443](https://github.com/junnyken/voxdub-studio/actions/runs/46842889443) qua source dub, nhưng bước I0-D/I0-F dừng với `Storyboard media tool outside allowed sandbox: C:\ProgramData\Chocolatey\bin\ffmpeg.EXE`. Diagnostic exe trả 0 không đồng nghĩa nguồn công cụ hợp lệ. Gate đã bắt đúng việc phụ thuộc runner; không mở rộng allowed roots để nhận Chocolatey.

Native Sol planner lỗi `codex_exit_failed`, không tạo tài liệu; main lập kế hoạch này từ code hiện hành. Cần đọc CLAUDE, ARCH, hai mini-spec I0/FDE, plan stabilization và Mini-Spec Playbook v2 trước implementation.

## Goal

Chứng minh cùng candidate Windows executable dựng storyboard và dub trong sandbox bằng cặp FFmpeg/ffprobe hợp lệ, độc lập công cụ hệ thống, giữ đúng reuse khi nâng cấp và giữ nguyên chốt provenance.

## Constraints

1. Không xóa/chỉnh assertion provenance, mở allowed roots ra Chocolatey/toàn ổ đĩa, hoặc đổi lỗi thành warning/skip.
2. Không chạy source thay exe; source/local pass không đóng Windows gate.
3. Không biến FFmpeg hệ thống thành bị cấm trong ứng dụng thông thường: chỉ gate artifact yêu cầu hermetic.
4. Không chép `shutil.which()` result từ runner: đó có thể là shim phụ thuộc Chocolatey/DLL ngoài sandbox.
5. Không tải/lưu secret, không sửa billing/DB/AI providers; không publish/tag/deploy trong phần này.
6. Giữ ZIP phân phối không nhúng FFmpeg như thiết kế hiện hành; gate dùng đường cài hỗ trợ của candidate.
7. Không chỉ kiểm file tồn tại hoặc `-version`: phải chạy decode/render/probe thật và giữ human review.
8. Không tăng timeout vô hạn, không nạp dữ liệu A/B giả. Thay đổi nguồn tải/giấy phép là việc riêng, không tự đổi nhà cung cấp.

## Scope A — Domain/state/evidence

Bổ sung manifest provisioning cặp công cụ trong thư mục evidence riêng mỗi mode/run: candidate SHA và ZIP SHA256, mode clean/upgrade, đường installer nguồn, đích bin tuyệt đối, đường exe thật đã resolve, version output, SHA256 từng file, nguồn archive và digest khi có tải, capability checks, subprocess rc/duration/timeout/stderr. Hash chứng minh nhận dạng bytes, không tự chứng minh archive đáng tin; không gọi archive hash là signature.

Fail-closed theo stage: provision, validate pair, resolve, execute, provenance, output verification. Không dùng result.json còn lại từ lượt trước; thư mục evidence/run tách biệt hoặc xóa đúng tệp kết quả của lượt do harness sở hữu trước chạy.

## Scope B — Provisioning và resolution

### Một design được chọn

**Installer hỗ trợ chế độ local bắt buộc + gate môi trường tường minh + reuse nâng cấp đã xác minh.**

- Thêm cờ `--require-local` cho `scripts/setup_ffmpeg.py`. Không cờ: giữ hành vi chấp nhận hệ thống đang chạy. Có cờ: không đi nhánh `tren_may()`, bảo đảm cặp thật trong `<install>/bin` qua installer candidate; không dùng shim hệ thống làm nguồn copy.
- Cặp local đã có phải chạy kiểm cả hai; hỏng/thiếu thì repair theo cùng installer. Download/extract vào staging tạm mới, kiểm xong mới thay cặp; tránh để lần cài lỗi phá bản hợp lệ. Chặn archive thiếu/trùng tên đầu ra, không extract đường dẫn tùy ý. Giữ bản static không cần DLL ngoài; nếu thay đổi định dạng archive yêu cầu DLL ngoài thì fail có bằng chứng, không copy thiếu.
- Kiểm cả ffmpeg và ffprobe với timeout hữu hạn và `check` return code. Kiểm filter cần dùng của ứng dụng (libass/subtitles), encode libx264/AAC và probe; capability thiếu là lỗi trong chế độ strict, không chỉ log.
- Gate clean chạy installer **từ candidate đã giải nén**, ghi stdout/stderr; không chạy installer checkout để thay thế. Candidate phải ở ngoài cây source.
- Gate upgrade gieo bin vào bản cũ hợp lệ bằng cơ chế seed hiện có, chụp hash; candidate không có bin riêng phải khám phá bin của sibling cùng cha bằng runtime discovery thật. Không đưa thẳng old/bin lên PATH để giả chứng minh discovery. Không copy/xóa/ghi đè bin/config bản cũ khi kiểm reuse. Thêm case candidate có bin hợp lệ: candidate bin thắng.
- Trước chạy exe, tạo PATH kiểm soát: bỏ thư mục hệ thống cung cấp ffmpeg/ffprobe của runner, vẫn giữ thư mục OS cần thiết. Không sửa PATH global. Clean để `_frozen.init()` chọn candidate bin; upgrade để discovery chọn đúng sibling bin khi hệ thống không che mất.
- Diagnostic và renderer phải dùng **cùng cặp đã resolve**, không ghi evidence từ `which()` rồi thực thi một binary khác. Kiểm ffprobe cũng thuộc cùng installation bin, không chỉ hỏi có ffmpeg. Không đổi resolver production rộng nếu gate environment đủ đóng gap; chỉ sửa runtime pair discovery khi test chứng minh gap của ứng dụng.

## Scope C — Contracts/packaging

Giữ schema render và trạng thái `ready_for_review` hiện tại. Evidence additive, không thay API. Diagnostic vẫn từ chối non-frozen/non-Windows. Audit lại các subprocess trong fixture/renderer để resolution thống nhất. Nếu thêm đối số engine đường công cụ, default giữ nguyên hành vi CLI/GUI và test mọi caller.

`build_exe.py` phải tiếp tục đưa installer/các script cần thiết vào artifact; không thêm dependency AI vào GUI bundle. Dry-run vẫn không publish và lỗi gate vẫn chặn phát hành.

## Scope D — UI/operational surfaces

Không redesign hoặc đổi wording nghiệp vụ. Báo lỗi installer/CI phải nêu công cụ, đường dẫn, stage và lỗi thật; không in env/token. GUI responsiveness trên Windows là gate độc lập: diagnostic headless không được dùng làm bằng chứng GUI responsive.

## Scope E — Tests

Giữ mọi test I0 hiện có; bổ sung test local unit/wiring + real decode và Windows artifact. Các fixture tổng hợp local phải ghi rõ, không phải media/hiệu quả marketing thật.

## Audit Before Build

| Code hiện tại | Evidence / gap |
|---|---|
| `scripts/build_exe.py:21` | Phân phối không chứa FFmpeg; không nên vá bằng nhét shim runner vào ZIP |
| `scripts/setup_ffmpeg.py:37–42,102–115` | File existence là local-ready; system pair khiến installer return trước tải local |
| `scripts/setup_ffmpeg.py:67–84` | Chép thẳng hai binary ra bin; thiếu staging/validation pair trước thay thế |
| `scripts/setup_ffmpeg.py:87–99` | Chỉ chạy ffmpeg filters; thiếu strict ffprobe và capability failure |
| `scripts/kiem_goi_phat_hanh.py:202–208,211–242` | Provisioning hiện tập trung Whisper/VieNeu, chưa chuẩn bị cặp media local cho gate mới |
| `scripts/kiem_goi_phat_hanh.py:293–312` | Chốt executable ngoài source đúng, giữ nguyên |
| `scripts/kiem_goi_phat_hanh.py:549–573` | Gate storyboard mới kiểm tools thuộc allowed roots; hiện bắt đúng host tool ngoài sandbox |
| `autodub_gui/_frozen.py:78–93` | Prepend candidate root/bin; chỉ tìm old bin khi không thấy ffmpeg, nên system PATH che upgrade discovery |
| `autodub_gui/tu_kiem_storyboard.py:17–32` | Fixture lấy tools qua which; cần bảo đảm tool được đo chính là tool thực thi |
| `storyboard_renderer.py:98–126` | Gọi tên ffmpeg; cần chứng minh lookup thống nhất với pair evidence |

Dòng có thể dịch sau implementation; người sửa xác nhận lại trước edit. Đường Chocolatey trong log chưa đủ để kết luận đó là shim hay real binary; không tự coi nó an toàn.

## Test Plan

### Unit và integration local

1. `--require-local` không skip khi host PATH có cả hai công cụ; không cờ giữ nhánh system-compatible.
2. Local pair đầy đủ/hợp lệ dùng lại; thiếu ffprobe, binary zero-byte, lỗi return, thiếu encoder/filter, timeout: lỗi rõ hoặc repair qua staging, không báo success.
3. Tải lỗi/truncated/archive thiếu file hoặc file trùng: bản local cũ không bị phá. Không ghi ra ngoài staging/bin dự định.
4. PATH đầu có host shim/host ffmpeg; strict mode chọn pair trong sandbox hoặc fail. Không whitelist shim. Kiểm old sibling discovery khi host ffmpeg tồn tại trước sanitize.
5. FFmpeg local nhưng ffprobe host/ngoài root: fail; pair ngoài root, symlink/junction thoát root, hoặc candidate exe giả/source fallback: fail.
6. Hai scene màu và audio mẫu local: encode/probe/decode thực, duration/FPS/scene order/audio non-silent hợp lệ, timeout có terminal failure. Test âm frame sai/output thiếu không được xanh.
7. Evidence không stale, paths/hash/versions khớp công cụ thật; giới hạn dữ liệu ghi log.
8. Regression liên quan setup_ffmpeg/discovery/frozen/package gate/storyboard; sau đó full Python và script packaging preparation.

### Windows CI trên đúng candidate SHA

- Dry-run build ZIP từ candidate, chạy clean-install ngoài checkout, PATH không chứa host ffmpeg/ffprobe, bằng exe thật. Provision strict bằng script trong candidate, kiểm output đầy đủ.
- Upgrade từ release thật theo I0: dùng lại old bin qua discovery thật, đọc hash trước/sau chứng minh không sửa old install; candidate-bin precedence riêng.
- Ca âm: bỏ một tool, cho lookup ra host/outside sandbox, tool hỏng/timeout. Phải đỏ đúng stage; không chạy paid AI.
- Artifact evidence luôn upload kể cả failure; khai source SHA, ZIP digest, OS/Python, công cụ paths/hash/version, stdout/stderr/return code và media probes. Mỗi mode có namespace riêng.
- Chỉ báo Windows gate đạt khi clean/upgrade thực sự chạy trên artifact mới. Kiểm tương tác GUI riêng: mở/sửa/lưu/render, event loop đáp ứng; chưa có bằng chứng thì giữ chưa xác minh.

## Success Criteria

1. Không cần FFmpeg hệ thống để clean storyboard/dub bằng candidate.
2. FFmpeg và ffprobe thực thi đều thuộc allowed bin đúng mode, không trộn host/local; nguồn gốc đọc lại kiểm được.
3. Upgrade dùng đúng cơ chế reuse, không phá dữ liệu/config/tool bản cũ.
4. Mọi negative control đỏ đúng nguyên nhân, không thay assertion gốc để đạt.
5. Windows clean + upgrade candidate SHA mới xanh, output video/audio kiểm thật; source/local pass riêng.
6. Gate lỗi/timeout không thành skip xanh, đủ artifact chẩn đoán và không publish.

## Thứ tự triển khai

1. Viết test tái hiện system PATH làm installer skip/local pair thiếu và lookup bị che; giữ log run đỏ làm baseline.
2. Sửa installer strict-local và staging/validation pair; thêm tests cơ chế cài và lỗi.
3. Nối provisioning candidate/upgrade seed và environment per-process trong `kiem_goi_phat_hanh.py`; giữ nguyên allowed-root validator.
4. Đồng bộ resolution/evidence diagnostic và renderer nếu cần, test provenance âm.
5. Chạy focused + full regression; cập nhật ARCH/TEST_LOG/remaining gate. Commit/push trong phạm vi user cho phép.
6. Windows dry-run đúng SHA; đọc artifact từng mode; sửa theo lỗi thật rồi rerun, không đánh đạt sớm.

## Timeouts / rollback / giới hạn

- Giữ timeout tải 120s và probe 60s hiện có làm baseline; bổ sung deadline tổng tải hữu hạn (socket timeout không phải tổng thời gian) và render nằm dưới deadline gate. Chốt cụ thể theo lần đo CI, không tăng vô hạn để che treo.
- Rollback đúng commit/hunk mới; không reset worktree khác, không xóa volume/old bin. Provision staging chỉ dọn temp do chính lượt tạo. Giữ artifact lỗi để so sánh.
- Nguồn installer hiện dùng URL `latest` thay đổi theo thời gian. Trong cùng run phải giữ cùng artifact đã kiểm/hash cho seed/clean; không gọi hash là xác thực publisher. Nếu cần reproducibility qua nhiều ngày, chốt release asset/version và kiểm license trước khi mở rộng scope.
- Chưa nghiệm thu Windows/GUI; cloud TLS/Vibe Host 403 và số liệu A/B platform không nằm trong mini-spec. Không yêu cầu cấp quyền rộng hay bỏ sandbox.
