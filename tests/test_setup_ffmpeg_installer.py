"""Installer-only synthetic archives/subprocesses; never download or execute tools."""
import importlib.util
import io
from pathlib import Path
import subprocess
from types import SimpleNamespace
import zipfile

import pytest


@pytest.fixture
def installer(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "setup_ffmpeg_under_test", Path(__file__).parents[1] / "scripts/setup_ffmpeg.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    monkeypatch.setattr(m, "BIN_DIR", str(tmp_path / "installation" / "bin"))
    monkeypatch.setattr(m, "_CAN_CO", ("ffmpeg.exe", "ffprobe.exe"))
    def run(command, **kw):
        assert kw["check"] and kw["timeout"] == 60
        assert Path(command[0]).is_absolute()
        if command[-1] == "-version":
            out = Path(command[0]).stem + " version synthetic"
        elif command[-1] == "-filters":
            out = " ... subtitles V->V libass"
        else:
            out = " V..... libx264 encoder\n A..... aac encoder"
        return SimpleNamespace(stdout=out)
    monkeypatch.setattr(m.subprocess, "run", run)
    return m


def pair(m, content=b"old"):
    root = Path(m.BIN_DIR)
    root.mkdir(parents=True, exist_ok=True)
    for name in m._CAN_CO:
        (root / name).write_bytes(content)
        (root / name).chmod(0o755)
    return root


def archive(names=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name in names or ["build/bin/ffmpeg.exe", "build/bin/ffprobe.exe"]:
            z.writestr(name, b"synthetic-new")
    return buf.getvalue()


@pytest.mark.parametrize("strict", [False, True])
def test_system_path_default_vs_strict(installer, monkeypatch, strict):
    m = installer
    monkeypatch.setattr(m.shutil, "which", lambda name: "/host/shim/" + name)
    calls = []
    monkeypatch.setattr(m, "tai_ve", lambda: calls.append("download") or archive())
    m.main(["--require-local"] if strict else [])
    assert calls == (["download"] if strict else [])
    assert Path(m.BIN_DIR).exists() == strict


def test_valid_pair_reused(installer, monkeypatch):
    pair(installer)
    monkeypatch.setattr(installer, "tai_ve", lambda: pytest.fail("must reuse"))
    installer.main(["--require-local"])


@pytest.mark.parametrize("damage", ["missing", "empty", "not_executable", "symlink"])
def test_invalid_local_pair_repaired(installer, monkeypatch, damage, tmp_path):
    root = pair(installer)
    tool = root / "ffprobe.exe"
    if damage in ("missing", "symlink"):
        tool.unlink()
    if damage == "empty":
        tool.write_bytes(b"")
    if damage == "not_executable":
        tool.chmod(0o644)
    if damage == "symlink":
        external = tmp_path / "external-probe"
        external.write_bytes(b"external")
        tool.symlink_to(external)
    monkeypatch.setattr(installer, "tai_ve", archive)
    installer.main(["--require-local"])
    assert tool.read_bytes() == b"synthetic-new"
    assert not tool.is_symlink()


@pytest.mark.parametrize("failure", ["rc", "timeout", "os", "version", "filters", "encoders"])
def test_validation_failure_preserves_old(installer, monkeypatch, failure):
    root = pair(installer)
    original = installer.subprocess.run
    def run(command, **kw):
        if failure == "rc":
            raise subprocess.CalledProcessError(7, command, stderr="broken")
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, 60)
        if failure == "os":
            raise OSError("bad executable")
        if command[-1] == {"version": "-version", "filters": "-filters", "encoders": "-encoders"}[failure]:
            return SimpleNamespace(stdout="")
        return original(command, **kw)
    monkeypatch.setattr(installer.subprocess, "run", run)
    with pytest.raises(RuntimeError, match="validate"):
        installer.giai_nen(archive())
    assert all((root / n).read_bytes() == b"old" for n in installer._CAN_CO)
    assert not list(root.parent.glob(".ffmpeg-stage-*"))


@pytest.mark.parametrize("payload", [
    b"truncated", archive(["build/bin/ffmpeg.exe"]),
    archive(["build/bin/ffmpeg.exe", "other/bin/ffmpeg.exe", "build/bin/ffprobe.exe"]),
    archive(["../bin/ffmpeg.exe", "build/bin/ffprobe.exe"]),
    archive(["build/bin/ffmpeg.exe", "build/bin/ffprobe.exe", "build/bin/avcodec.dll"]),
])
def test_bad_archive_preserves_pair(installer, payload):
    root = pair(installer)
    with pytest.raises((RuntimeError, zipfile.BadZipFile)):
        installer.giai_nen(payload)
    assert all((root / n).read_bytes() == b"old" for n in installer._CAN_CO)


def test_publish_failure_rolls_back(installer, monkeypatch):
    root = pair(installer)
    original = installer.os.replace
    def replace(src, dst):
        if Path(src).name == "ffprobe.exe" and Path(src).parent.name.startswith(".ffmpeg-stage-"):
            raise OSError("locked destination")
        original(src, dst)
    monkeypatch.setattr(installer.os, "replace", replace)
    with pytest.raises(OSError, match="locked"):
        installer.giai_nen(archive())
    assert all((root / n).read_bytes() == b"old" for n in installer._CAN_CO)


def test_download_failure_preserves_pair(installer, monkeypatch):
    root = pair(installer)
    monkeypatch.setattr(installer, "kiem_lai", lambda *a: (_ for _ in ()).throw(RuntimeError("broken")))
    monkeypatch.setattr(installer, "tai_ve", lambda: (_ for _ in ()).throw(TimeoutError("download")))
    with pytest.raises(SystemExit, match="provision"):
        installer.main(["--require-local"])
    assert all((root / n).read_bytes() == b"old" for n in installer._CAN_CO)


@pytest.mark.parametrize("case", ["truncated", "oversize", "deadline"])
def test_bounded_download(installer, monkeypatch, case):
    response = io.BytesIO(b"abc")
    response.headers = {"Content-Length": str(installer._MAX_BYTES + 1 if case == "oversize" else 5)}
    monkeypatch.setattr(installer.urllib.request, "urlopen", lambda *a, **kw: response)
    ticks = iter([0, 0, 121]) if case == "deadline" else iter([0] * 20)
    monkeypatch.setattr(installer.time, "monotonic", lambda: next(ticks))
    with pytest.raises((RuntimeError, TimeoutError)):
        installer.tai_ve()


def test_post_publish_validation_rolls_back(installer, monkeypatch):
    root = pair(installer)
    validate = installer.kiem_lai
    def check(directory=None):
        if Path(directory) == root:
            raise RuntimeError("validate: installed pair failed")
        validate(directory)
    monkeypatch.setattr(installer, "kiem_lai", check)
    with pytest.raises(RuntimeError, match="installed pair"):
        installer.giai_nen(archive())
    assert all((root / n).read_bytes() == b"old" for n in installer._CAN_CO)


def test_bin_symlink_rejected(installer, tmp_path):
    external = tmp_path / "external-bin"
    external.mkdir()
    root = Path(installer.BIN_DIR)
    root.parent.mkdir()
    root.symlink_to(external, target_is_directory=True)
    with pytest.raises(RuntimeError, match="ngoài đích"):
        installer.giai_nen(archive())
    assert list(external.iterdir()) == []


def test_empty_archive_tool_rejected(installer):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("build/bin/ffmpeg.exe", b"")
        z.writestr("build/bin/ffprobe.exe", b"synthetic")
    with pytest.raises(RuntimeError, match="rỗng"):
        installer.giai_nen(buf.getvalue())
    assert not Path(installer.BIN_DIR).exists()
