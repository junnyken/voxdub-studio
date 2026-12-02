"""PyAV bounds and installer repair, without installing packages or models."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import wave

import pytest

ROOT = Path(__file__).resolve().parents[1]


def load_setup():
    spec = importlib.util.spec_from_file_location(
        "setup_whisper_av_test", ROOT / "scripts/setup_whisper.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_all_install_entry_points_bound_av():
    assert "\nav>=11,<19\n" in (ROOT / "requirements.txt").read_text()
    assert '"av>=11,<19"' in (ROOT / "pyproject.toml").read_text()
    assert load_setup()._AV_SPEC == "av>=11,<19"


@pytest.mark.parametrize("version,repair", [
    ("19.0.2", True), ("10.0.0", True), ("11.0.0", False),
    ("18.0.0", False), ("18.1.0", False),
])
def test_installer_probes_version_before_skipping(tmp_path, monkeypatch, version, repair):
    mod = load_setup()
    (tmp_path / "av.py").write_text(f"__version__ = {version!r}\n")
    (tmp_path / "faster_whisper.py").write_text("")
    monkeypatch.setenv("PYTHONPATH", str(tmp_path))
    monkeypatch.setattr(mod, "VENV_PY", sys.executable)
    run = subprocess.run
    installs = []

    def intercept(cmd, **kwargs):
        if cmd[1:3] == ["-m", "pip"]:
            installs.append(cmd)
            assert kwargs["check"] is True
            return subprocess.CompletedProcess(cmd, 0)
        # Execute the actual probe against importable fake distributions.
        return run(cmd, cwd=tmp_path, **kwargs)

    monkeypatch.setattr(mod.subprocess, "run", intercept)
    mod.step_install()
    assert len(installs) == int(repair)
    if repair:
        assert mod._WHISPER_SPEC in installs[0]
        assert "av>=11,<19" in installs[0]


def test_real_installed_av18_decodes_wav_with_metadata_errors(tmp_path):
    audio = tmp_path / "fixture.wav"
    with wave.open(str(audio), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 1600)
    # Exercise the test interpreter's installed decoder, also on clean Windows CI.
    result = subprocess.run([sys.executable, "-c", '''
import av, sys
assert 11 <= int(av.__version__.split('.')[0]) < 19, av.__version__
with av.open(sys.argv[1], metadata_errors="ignore") as container:
    samples = sum(frame.samples for frame in container.decode(audio=0))
assert samples == 1600, samples
print(f"PyAV {av.__version__}: decoded {samples} samples with metadata_errors=ignore")
''', str(audio)], capture_output=True, text=True, check=True)
    print(result.stdout.strip())
