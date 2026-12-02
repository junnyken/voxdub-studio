"""Cài FFmpeg cho VoxDub — tải bản đầy đủ về thư mục bin/ cạnh ứng dụng.

Chạy 1 lần:  py scripts/setup_ffmpeg.py   (hoặc đúp chuột tệp .bat cùng tên)

Vì sao có tệp này (mini-spec V82): FFmpeg là thành phần **bắt buộc** — thiếu
nó thì không đọc được video, không tải được YouTube, không chép lời được. Vậy
mà nó là thứ DUY NHẤT trong nhóm bắt buộc không có tệp .bat để đúp chuột,
trong khi Whisper/VieNeu/Paraformer/Douyin đều có. Người dùng mở thư mục ứng
dụng ra, thấy 4 tệp .bat, không tệp nào nói về FFmpeg — rồi phải tự đi tìm.

Bản tải về là "gpl" của BtbN: có sẵn libass, tức là ghi được phụ đề vào hình.
Bản "essentials" trên mạng thiếu libass, cài xong vẫn hỏng ở bước ghi phụ đề
mà không nói vì sao.
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import urllib.request
import zipfile

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIN_DIR = os.path.join(PROJECT_ROOT, "bin")

_URL = ("https://github.com/BtbN/ffmpeg-builds/releases/download/latest/"
        "ffmpeg-master-latest-win64-gpl.zip")
_MAX_BYTES = 256 * 1024 * 1024
_CAN_CO = ("ffmpeg.exe", "ffprobe.exe") if os.name == "nt" else ("ffmpeg", "ffprobe")


def log(msg: str) -> None:
    print(f"[setup-ffmpeg] {msg}", flush=True)


def da_co() -> bool:
    return all(os.path.isfile(os.path.join(BIN_DIR, t)) for t in _CAN_CO)


def tren_may() -> bool:
    return all(shutil.which(t.replace(".exe", "")) for t in _CAN_CO)


def tai_ve() -> bytes:
    log(f"tải FFmpeg từ {_URL}")
    deadline = time.monotonic() + 120
    req = urllib.request.Request(_URL, headers={"User-Agent": "VoxDub-Setup/1.0"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        total = int(resp.headers.get("Content-Length", 0))
        if total > _MAX_BYTES:
            raise RuntimeError("download: archive quá lớn")
        buf = io.BytesIO()
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("download: deadline tổng 120s")
            # Bound each socket read by the remaining overall budget.
            try:
                resp.fp.raw._sock.settimeout(remaining)
            except AttributeError:
                pass
            chunk = getattr(resp, "read1", resp.read)(65536)
            if time.monotonic() > deadline:
                raise TimeoutError("download: deadline tổng 120s")
            if not chunk:
                break
            if buf.tell() + len(chunk) > _MAX_BYTES:
                raise RuntimeError("download: archive quá lớn")
            buf.write(chunk)
        if total and buf.tell() != total:
            raise RuntimeError("download: archive bị cắt ngắn")
        return buf.getvalue()


def _run(tool: Path, *args: str) -> str:
    try:
        return subprocess.run(
            [str(tool), *args], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=60, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", "") or str(exc)
        raise RuntimeError(f"validate: {tool}: {str(detail)[-2000:]}") from exc


def _root(directory):
    root = Path(directory).absolute()
    if root.is_symlink() or root.resolve() != root:
        raise RuntimeError(f"validate: bin ngoài đích dự định: {root}")
    return root


def kiem_lai(directory=None) -> None:
    """Validate the actual complete pair, never a PATH substitute."""
    root = _root(directory or BIN_DIR)
    for name in _CAN_CO:
        tool = root / name
        if (tool.is_symlink() or tool.resolve().parent != root
                or not tool.is_file() or tool.stat().st_size == 0
                or not os.access(tool, os.X_OK)):
            raise RuntimeError(f"validate: executable thiếu/hỏng/ngoài bin: {tool}")
        if name.split(".")[0] + " version" not in _run(tool, "-version"):
            raise RuntimeError(f"validate: version không hợp lệ: {tool}")
    ffmpeg = root / _CAN_CO[0]
    filters = _run(ffmpeg, "-hide_banner", "-filters")
    encoders = _run(ffmpeg, "-hide_banner", "-encoders")
    if not any("subtitles" in line.split()[:2] for line in filters.splitlines()):
        raise RuntimeError(f"validate: {ffmpeg}: thiếu subtitles/libass")
    names = {p[1] for line in encoders.splitlines() if len(p := line.split()) >= 2}
    if not {"libx264", "aac"} <= names:
        raise RuntimeError(f"validate: {ffmpeg}: thiếu encoder libx264/AAC")


def giai_nen(du_lieu: bytes) -> None:
    """Stage and validate before publishing; restore old pair on publish failure."""
    root = _root(BIN_DIR)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".ffmpeg-stage-", dir=root.parent) as temp:
        stage = Path(temp)
        with zipfile.ZipFile(io.BytesIO(du_lieu)) as archive:
            selected = {}
            for info in archive.infolist():
                name = info.filename.replace("\\", "/")
                parts = name.split("/")
                if name.lower().endswith(".dll"):
                    raise RuntimeError("extract: archive cần DLL; yêu cầu bản static")
                if parts[-1].lower() not in _CAN_CO:
                    continue
                if (name.startswith("/") or ".." in parts or ":" in name
                        or len(parts) < 3 or parts[-2] != "bin"
                        or info.is_dir()
                        or (info.external_attr >> 16) & 0o170000 == 0o120000):
                    raise RuntimeError(f"extract: đường archive không hợp lệ: {name}")
                key = parts[-1].lower()
                if key in selected or not 0 < info.file_size <= _MAX_BYTES:
                    raise RuntimeError(f"extract: executable trùng/rỗng/quá lớn: {name}")
                selected[key] = info
            if set(selected) != set(_CAN_CO):
                raise RuntimeError("extract: archive thiếu cặp ffmpeg/ffprobe")
            for name, info in selected.items():
                with archive.open(info) as src, (stage / name).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                (stage / name).chmod(0o755)
        kiem_lai(stage)
        root.mkdir(exist_ok=True)
        backup = stage / "backup"
        backup.mkdir()
        installed, saved = [], []
        try:
            for name in _CAN_CO:
                target = root / name
                if target.exists() or target.is_symlink():
                    os.replace(target, backup / name)
                    saved.append(name)
                os.replace(stage / name, target)
                installed.append(name)
            kiem_lai(root)
        except BaseException:
            for name in installed:
                (root / name).unlink()
            for name in saved:
                os.replace(backup / name, root / name)
            raise


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-local", action="store_true",
                        help="Bắt buộc cặp hợp lệ trong bin, không dùng PATH hệ thống")
    args = parser.parse_args(argv)
    log("Cài FFmpeg cho VoxDub")
    if da_co():
        try:
            kiem_lai()
        except RuntimeError as exc:
            log(f"{exc}; sẽ repair qua staging")
        else:
            log(f"XONG — cặp local hợp lệ: {BIN_DIR}")
            return
    if not args.require_local and tren_may():
        log("XONG — dùng FFmpeg trên đường dẫn hệ thống")
        return
    try:
        giai_nen(tai_ve())
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile) as exc:
        raise SystemExit(f"!! provision: {BIN_DIR}: {exc}") from exc
    log(f"XONG — đã kiểm cặp local: {BIN_DIR}")


if __name__ == "__main__":
    main()
