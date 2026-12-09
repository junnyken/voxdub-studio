"""Harness helpers and contracts; integration runs explicitly in a fresh process."""
import ast
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / 'scripts/verify_quick_native_acceptance.py'
spec = importlib.util.spec_from_file_location('native_acceptance', ENTRY)
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


def test_sha_and_no_clobber(tmp_path):
    target = tmp_path / 'existing'
    target.mkdir()
    sentinel = target / 'sentinel'
    sentinel.write_bytes(b'abc')
    assert harness.sha256(sentinel) == 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'
    with pytest.raises(FileExistsError):
        harness.main(['--output', str(target), '--scale', '1'])
    assert sentinel.read_bytes() == b'abc' and not (target / 'status.json').exists()


def test_nonwindows_failure_is_terminal_without_qt(tmp_path, monkeypatch):
    monkeypatch.setattr(harness.sys, 'platform', 'linux')
    output = tmp_path / 'refused'
    assert harness.main(['--output', str(output), '--scale', '1.5']) == 1
    evidence = json.loads((output / 'status.json').read_text())
    assert evidence['status'] == 'failed' and evidence['errors']
    assert evidence['human_uat_verified'] is False
    assert evidence['packaged_gui_uat_verified'] is False


def test_diagnostic_never_becomes_windows_or_human_evidence(tmp_path, monkeypatch):
    seen = []
    def exercise(output, report, diagnostic):
        seen.append(diagnostic)
        assert harness.os.environ['QT_QPA_PLATFORM'] == 'offscreen'
        assert harness.os.environ['QT_SCALE_FACTOR'] == '2'
    monkeypatch.setattr(harness, 'exercise', exercise)
    for name in ('QT_QPA_PLATFORM', 'QT_SCALE_FACTOR', 'QT_SCALE_FACTOR_ROUNDING_POLICY', 'VOXDUB_API_URL', 'VOXDUB_API_KEY'):
        monkeypatch.setenv(name, 'test')
    output = tmp_path / 'diagnostic'
    assert harness.main(['--output', str(output), '--scale', '2', '--diagnostic-offscreen']) == 0
    report = json.loads((output / 'status.json').read_text())
    assert seen == [True] and report['status'] == 'diagnostic-passed'
    assert report['evidence_kind'] == 'offscreen-diagnostic'
    assert report['audio_listened'] is False


def test_exception_has_terminal_error_status(tmp_path, monkeypatch):
    def fail(*a):
        raise TimeoutError('actual worker failed')
    monkeypatch.setattr(harness, 'exercise', fail)
    monkeypatch.setattr(harness.sys, 'platform', 'win32')
    for name in ('QT_QPA_PLATFORM', 'QT_SCALE_FACTOR', 'QT_SCALE_FACTOR_ROUNDING_POLICY'):
        monkeypatch.setenv(name, 'test')
    output = tmp_path / 'failure'
    assert harness.main(['--output', str(output), '--scale', '1']) == 1
    report = json.loads((output / 'status.json').read_text())
    assert report['status'] == 'failed' and 'actual worker failed' in report['errors'][0]


def test_wait_pumps_events_and_times_out():
    class App:
        count = 0
        def processEvents(self):
            self.count += 1
    app = App()
    harness.wait_until(app, lambda: app.count >= 2, .5, 'deadline')
    assert app.count >= 2
    with pytest.raises(TimeoutError, match='deadline'):
        harness.wait_until(app, lambda: False, .02, 'deadline')


def test_chooser_restores_after_exception(tmp_path):
    class Dialog:
        @staticmethod
        def choose():
            return ('original', '')
    with pytest.raises(RuntimeError):
        with harness.chosen_file(Dialog, 'choose', tmp_path):
            assert Dialog.choose()[0] == str(tmp_path)
            raise RuntimeError()
    assert Dialog.choose() == ('original', '')


def test_fixture_creation_actual_media(tmp_path):
    import wave
    from PIL import Image
    import subprocess
    image, clip, wav = harness.create_fixtures(tmp_path / 'Nguồn')
    assert Image.open(image).size == (480, 320)
    with wave.open(str(wav)) as audio:
        assert audio.getnframes() == 12000 and audio.getframerate() == 24000
    probe = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(clip)], timeout=10))
    assert probe['streams'][0]['codec_type'] == 'video'
    assert float(probe['streams'][0]['duration']) == 1.5
    with pytest.raises(FileExistsError):
        harness.create_fixtures(tmp_path / 'Nguồn')


def test_no_synthetic_playback_or_new_renderer():
    tree = ast.parse(ENTRY.read_text())
    calls = [node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)]
    assert not {'emit', '_frame', '_position', '_media_status', '_render_ready', 'skip', 'importorskip'} & set(calls)
    for required in ('render_preview', 'review', 'export_video', 'save_as', 'load', 'close', 'grab', 'keyClick'):
        assert required in calls
    text = ENTRY.read_text()
    assert 'Explicit automated test action' in text
    assert 'exported.read_bytes() == Path(panel._binding).read_bytes()' in text
