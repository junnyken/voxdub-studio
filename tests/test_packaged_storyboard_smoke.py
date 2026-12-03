"""Local preparation evidence only; these tests do not pass a Windows gate."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

from autodub_gui import tu_kiem_storyboard as smoke


def test_source_dispatch_refuses_frozen_claim(tmp_path):
    run = subprocess.run([sys.executable, "-m", "autodub_gui", smoke.FLAG,
                          "--bang-chung", str(tmp_path)], capture_output=True)
    assert run.returncode == 4
    result = json.loads((tmp_path / "result.json").read_text())
    assert result["ok"] is False
    assert result["frozen"] is False
    assert "no source fallback" in result["loi"]


def test_real_local_fixture_and_renderer(tmp_path, monkeypatch):
    commands = []
    original = subprocess.run

    def record(command, **kwargs):
        commands.append(command)
        return original(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", record)
    result = smoke.exercise(tmp_path / "storyboard local")
    assert result["render"]["requires_human_review"] is True
    assert len(result["frames_rgb"]) == 2
    assert result["audio_peak"] > 100
    assert all(command[0] in result["tools"].values() for command in commands)
    import hashlib
    for name, path in result["tools"].items():
        assert result["tool_evidence"][name]["sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert Path(result["render"]["output"]).is_file()


def test_bad_frame_is_failure(tmp_path, monkeypatch):
    original = subprocess.check_output

    def corrupt(command, **kwargs):
        if "rawvideo" in command:
            return b"\0\0\0"
        return original(command, **kwargs)

    monkeypatch.setattr(subprocess, "check_output", corrupt)
    with pytest.raises(RuntimeError, match="scene order"):
        smoke.exercise(tmp_path)


def test_gate_calls_exe_before_dub_and_rejects_source_evidence(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import kiem_goi_phat_hanh as gate

    exe = tmp_path / "VoxDub.exe"
    calls = []

    def fake_run(candidate, args, evidence, timeout):
        calls.append((candidate, args, evidence))
        return subprocess.CompletedProcess([], 0), {"ok": True, "frozen": False}

    monkeypatch.setattr(gate, "chay_exe", fake_run)
    with pytest.raises(gate.Hong, match="candidate frozen exe"):
        gate.mot_luot_dub_bang_goi(exe, tmp_path / "input.mp4", tmp_path,
                                  tmp_path / "evidence", 60, [str(tmp_path)])
    assert calls == [(exe, [smoke.FLAG, "--bang-chung", str(tmp_path / "evidence" / "storyboard")],
                      tmp_path / "evidence" / "storyboard")]


def test_valid_frozen_evidence_continues_to_existing_dub(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import kiem_goi_phat_hanh as gate

    exe = tmp_path / "VoxDub.exe"
    calls = []

    def fake_run(candidate, args, evidence, timeout, *rest):
        calls.append(args[0])
        if len(calls) == 3:
            raise RuntimeError("existing dub reached")
        if args[0] == '--tu-kiem-template':
            return subprocess.CompletedProcess([], 0), {
                'ok': True, 'frozen': True, 'platform': 'win32', 'executable': str(exe),
                'modules': {str(i): {'path': str(tmp_path / f'm{i}.py')} for i in range(3)},
                'resources': [{'path': str(tmp_path / f'r{i}.json')} for i in range(5)],
                'tools': {name: {'path': str(tmp_path / 'bin' / (name + '.exe'))} for name in ('ffmpeg', 'ffprobe')},
                'templates': [{'id': name, 'negatives': {'unknown': {'rejected': True}},
                               'output': {'sha256': 'fixture'}, 'integrity_copy': {'sha256': 'fixture'}}
                              for name in ('announcement', 'product-focus', 'service-steps')]}
        return subprocess.CompletedProcess([], 0), {
            "ok": True, "frozen": True, "executable": str(exe),
            "renderer_file": str(tmp_path / "_internal" / "storyboard_renderer.py"),
            "tools": {name: str(tmp_path / "bin" / (name + ".exe"))
                      for name in ("ffmpeg", "ffprobe")}}

    monkeypatch.setattr(gate, "chay_exe", fake_run)
    with pytest.raises(RuntimeError, match="existing dub reached"):
        gate.mot_luot_dub_bang_goi(exe, tmp_path / "input.mp4", tmp_path,
                                  tmp_path / "evidence", 60, [str(tmp_path)])
    assert calls == [smoke.FLAG, "--tu-kiem-template", "--tu-kiem-goi"]
