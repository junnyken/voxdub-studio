"""Bounded CLI checks with stub runners and actual on-disk measurement reports."""
import copy
import json
import wave
from types import SimpleNamespace

import pytest

from autodub import cli
from autodub.config import Settings
from autodub.languages import get_target
from autodub.media.audio import FALLBACKS
from autodub.media.timing import apply_soft_timing
from autodub.pipeline import DubPipeline


@pytest.fixture
def reports(tmp_path, monkeypatch):
    monkeypatch.setattr(FALLBACKS, "snapshot", lambda: {})
    segments = [{"id": i, "start": i * 5., "duration": 4., "text_vi": "Hi"}
                for i in range(2)]
    src = tmp_path / "wav"
    src.mkdir()
    for seg in segments:
        with wave.open(str(src / f"seg_{seg['id']:05d}.wav"), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(8000)
            wav.writeframes(b"\0\0" * 8000)
    _, timing = apply_soft_timing(segments, str(src), str(tmp_path / "timed"), Settings())
    good = DubPipeline._build_quality_report(get_target("vi"), segments, timing)
    legacy = copy.deepcopy(good)
    del legacy["measurement_evidence"]
    failed = copy.deepcopy(good)
    failed["summary"].update(segments_ok=1, segments_over_budget=1)
    failed["per_segment"] = [{"id": 0, "over_budget_chars": 5}]
    segments[1]["start"] = 0.9
    _, shifted = apply_soft_timing(segments, str(src), str(tmp_path / "shifted"), Settings())
    warn = DubPipeline._build_quality_report(get_target("vi"), segments, shifted)
    return {"pass": good, "legacy": legacy, "fail": failed, "warn": warn}


def write_report(base, name, reports):
    folder = base / name / "data"
    folder.mkdir(parents=True)
    if name != "missing":
        (folder / "quality_report.json").write_text(
            "{broken" if name == "invalid" else json.dumps(reports[name]), encoding="utf-8")


@pytest.fixture(autouse=True)
def local_settings(monkeypatch):
    monkeypatch.setattr(cli.Settings, "load", lambda: Settings())
    monkeypatch.setattr(cli, "_validate_voice", lambda *a: None)


@pytest.mark.parametrize("command", ["dub", "batch"])
def test_shared_arguments(command):
    parser = cli.build_parser()
    for flags, strict, legacy in [([], False, False), (["--quality-gate"], False, True),
                                  (["--strict-quality-gate"], True, False),
                                  (["--quality-gate", "--strict-quality-gate"], True, True)]:
        args = parser.parse_args([command, *flags])
        assert args.strict_quality_gate is strict
        assert args.quality_gate is legacy


@pytest.mark.parametrize("name,expected,status", [
    ("pass", 0, "pass"), ("missing", 3, "not_evaluated"),
    ("legacy", 3, "not_evaluated"), ("invalid", 3, "not_evaluated"),
    ("fail", 3, "fail"), ("warn", 0, "warn")])
@pytest.mark.parametrize("legacy_flag", [False, True])
def test_dub_strict(tmp_path, monkeypatch, capsys, reports, name, expected, status, legacy_flag):
    write_report(tmp_path, name, reports)
    monkeypatch.setattr(cli, "DubPipeline", lambda *a, **kw: SimpleNamespace(
        run=lambda req: SimpleNamespace(status="completed", work_dir=str(tmp_path / name), report={})))
    args = cli.build_parser().parse_args(["dub", "local-url", "--strict-quality-gate"] +
                                         (["--quality-gate"] if legacy_flag else []))
    assert cli._cmd_dub(args) == expected
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "completed"
    assert out["quality"]["status"] == status
    review = out["quality_review"]
    assert review["summary"]["quality_status"] == status
    assert review["summary"]["measurement_policy"] == "required"
    assert review["summary"]["acceptance_scope"] == "gate_metrics_only"
    if status == "not_evaluated":
        assert all("regenerate quality_report.json" in r for r in out["quality"]["reasons"])
        assert [(r["code"], r["scope"]) for r in review["exceptions"]] == [
            ("invalid_evidence", "project")]


@pytest.mark.parametrize("flag", [[], ["--quality-gate"]])
def test_dub_default_legacy_missing_unchanged(tmp_path, monkeypatch, capsys, flag):
    monkeypatch.setattr(cli, "DubPipeline", lambda *a, **kw: SimpleNamespace(
        run=lambda req: SimpleNamespace(status="completed", work_dir=str(tmp_path), report={})))
    assert cli._cmd_dub(cli.build_parser().parse_args(["dub", "local-url", *flag])) == 0
    out = json.loads(capsys.readouterr().out)
    assert out.get("quality") == ({"status": "pass", "reasons": []} if flag else None)
    assert "quality_review" not in out


@pytest.mark.parametrize("names,failed,expected", [
    (["pass"], 0, 0), (["warn"], 0, 0), (["pass", "missing"], 0, 3),
    (["pass", "legacy", "invalid", "fail"], 0, 3),
    (["pass", "missing"], 1, 1), ([], 0, 3), ([], 1, 1),
    (["no-folder"], 0, 3)])
def test_batch_strict_preserves_resume(tmp_path, monkeypatch, capsys, reports, names, failed, expected):
    from autodub import batch
    entries = []
    for name in names:
        if name != "no-folder":
            write_report(tmp_path, name, reports)
        entries.append({"video_url": name, "status": "success", "attempts": 7,
                        "custom": {"keep": True}, **({"output_folder": name} if name != "no-folder" else {})})
    entries.append({"video_url": "pending", "status": "waiting", "quality": {"old": True}})
    state = {"videos": entries, "output_dir": "unchanged", "extra": 42}
    path = tmp_path / "state.json"
    path.write_text(json.dumps(state))
    monkeypatch.setattr(batch, "run_batch", lambda *a, **kw: SimpleNamespace(
        total=len(entries), success=0, skipped=len(names), failed=failed))
    args = cli.build_parser().parse_args(["batch", "--strict-quality-gate", "--output-dir",
                                         str(tmp_path), "--state-path", str(path)])
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(read=lambda: "selected"))
    assert cli._cmd_batch(args) == expected
    after = json.loads(path.read_text())
    for before, current in zip(entries, after["videos"]):
        for key, value in before.items():
            assert current[key] == value
        if before["status"] == "success":
            assert current["quality"]["status"] == (before["video_url"] if before["video_url"] in ("pass", "fail", "warn") else "not_evaluated")
            review = current["quality_review"]
            assert review["summary"]["quality_status"] == current["quality"]["status"]
            assert review["summary"]["measurement_policy"] == "required"
            assert review["summary"]["acceptance_scope"] == "gate_metrics_only"
            if current["quality"]["status"] == "not_evaluated":
                assert review["exceptions"][0]["scope"] == "project"
        else:
            assert current == before
    assert {k: v for k, v in after.items() if k != "videos"} == {k: v for k, v in state.items() if k != "videos"}


@pytest.mark.parametrize("name,flags,total,expected", [("pass", [], 1, 0),
    ("fail", ["--quality-gate"], 1, 0), ("missing", ["--quality-gate"], 1, 0),
    ("pass", ["--strict-quality-gate"], 0, 3)])
def test_batch_legacy_and_empty_stale_state(tmp_path, monkeypatch, reports, name, flags, total, expected):
    from autodub import batch
    write_report(tmp_path, name, reports)
    path = tmp_path / "state.json"
    state = {"videos": [{"status": "success", "output_folder": name}]}
    path.write_text(json.dumps(state))
    monkeypatch.setattr(batch, "run_batch", lambda *a, **kw: SimpleNamespace(total=total, success=0, skipped=total, failed=0))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(read=lambda: ""))
    args = cli.build_parser().parse_args(["batch", "--output-dir", str(tmp_path), "--state-path", str(path), *flags])
    assert cli._cmd_batch(args) == expected
    after = json.loads(path.read_text())
    assert "quality_review" not in after["videos"][0]
    if flags == ["--quality-gate"]:
        assert after["videos"][0]["quality"]["status"] == ("fail" if name == "fail" else "pass")
    else:
        assert after == state


@pytest.mark.parametrize("status", ["failed", "cancelled"])
def test_dub_pipeline_failure_priority(tmp_path, monkeypatch, capsys, status):
    monkeypatch.setattr(cli, "DubPipeline", lambda *a, **kw: SimpleNamespace(
        run=lambda req: SimpleNamespace(status=status, work_dir=str(tmp_path), report={})))
    args = cli.build_parser().parse_args(["dub", "local-url", "--strict-quality-gate"])
    assert cli._cmd_dub(args) == 1
    assert "quality" not in json.loads(capsys.readouterr().out)


@pytest.mark.parametrize("content", [None, "{invalid"])
def test_batch_unreadable_state_is_not_accepted(tmp_path, content):
    path = tmp_path / "state.json"
    if content is not None:
        path.write_text(content)
    assert cli._apply_quality_gate_to_batch_state(
        str(path), str(tmp_path), get_target("vi"), Settings(), strict=True) is False


@pytest.mark.parametrize("folders", [["first", "second"], [None, None]])
def test_caller_project_ids_stable_and_distinct(tmp_path, monkeypatch, capsys, folders):
    from autodub import batch

    entries = [{"status": "success", "video_url": f"local-{i}",
                **({"output_folder": folder} if folder else {})}
               for i, folder in enumerate(folders)]
    path = tmp_path / "state.json"
    path.write_text(json.dumps({"videos": entries}))
    monkeypatch.setattr(batch, "run_batch", lambda *a, **kw: SimpleNamespace(
        total=2, success=0, skipped=2, failed=0))
    monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(read=lambda: "selected"))
    args = cli.build_parser().parse_args([
        "batch", "--strict-quality-gate", "--output-dir", str(tmp_path),
        "--state-path", str(path)])
    assert cli._cmd_batch(args) == 3
    first = json.loads(path.read_text())
    reviews = [e["quality_review"] for e in first["videos"]]
    ids = [r["exceptions"][0]["id"] for r in reviews]
    assert ids[0] != ids[1]
    assert str(tmp_path) not in json.dumps(reviews)
    assert cli._cmd_batch(args) == 3
    assert json.loads(path.read_text()) == first
    assert json.loads(capsys.readouterr().out.splitlines()[0]) == {
        "total": 2, "success": 0, "failed": 0, "skipped": 2}

    if folders[0]:
        monkeypatch.setattr(cli, "DubPipeline", lambda *a, **kw: SimpleNamespace(
            run=lambda req: SimpleNamespace(status="completed",
                work_dir=str(tmp_path / folders[0]), report={})))
        dub_args = cli.build_parser().parse_args(["dub", "local-url", "--strict-quality-gate"])
        for _ in range(2):
            assert cli._cmd_dub(dub_args) == 3
            assert json.loads(capsys.readouterr().out)["quality_review"] == reviews[0]


@pytest.mark.parametrize("command", ["dub", "batch"])
def test_review_uses_callers_custom_thresholds(tmp_path, monkeypatch, capsys, reports, command):
    from autodub import batch

    settings = Settings()
    settings.quality_gate_max_over_budget_ratio = 1.0
    monkeypatch.setattr(cli.Settings, "load", lambda: settings)
    write_report(tmp_path, "fail", reports)
    if command == "dub":
        monkeypatch.setattr(cli, "DubPipeline", lambda *a, **kw: SimpleNamespace(
            run=lambda req: SimpleNamespace(status="completed", work_dir=str(tmp_path / "fail"), report={})))
        args = cli.build_parser().parse_args(["dub", "local-url", "--strict-quality-gate"])
        assert cli._cmd_dub(args) == 0
        result = json.loads(capsys.readouterr().out)
    else:
        path = tmp_path / "state.json"
        path.write_text(json.dumps({"videos": [{"status": "success", "output_folder": "fail"}]}))
        monkeypatch.setattr(batch, "run_batch", lambda *a, **kw: SimpleNamespace(
            total=1, success=0, skipped=1, failed=0))
        monkeypatch.setattr(cli.sys, "stdin", SimpleNamespace(read=lambda: "selected"))
        args = cli.build_parser().parse_args(["batch", "--strict-quality-gate",
            "--output-dir", str(tmp_path), "--state-path", str(path)])
        assert cli._cmd_batch(args) == 0
        result = json.loads(path.read_text())["videos"][0]
    assert result["quality"]["status"] == "warn"
    assert result["quality_review"]["summary"]["quality_status"] == "warn"
    assert result["quality_review"]["summary"]["acceptance"] == "review_required"
