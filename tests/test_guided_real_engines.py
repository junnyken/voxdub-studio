"""Pilot evidence helpers; these unit tests never substitute for native inference."""
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('real_gate', Path(__file__).parents[1] / 'scripts/verify_guided_real_engines.py')
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def test_independent_word_and_character_metrics_keep_vietnamese_errors():
    assert gate.error_rate('Hello, WORLD!', 'hello world', True)['rate'] == 0
    assert gate.error_rate('one two', 'one three four', True)['rate'] == 1
    assert gate.error_rate('Tiếng Việt', 'Tieng Viet')['rate'] > 0
    assert gate.error_rate('Tiếng Việt', 'Tie\u0302\u0301ng Vie\u0323\u0302t')['rate'] == 0


def test_local_snapshot_ref_does_not_guess_or_download(tmp_path):
    with pytest.raises(FileNotFoundError):
        gate.resolve_model(tmp_path)
    repo = tmp_path / 'models--Systran--faster-whisper-tiny'
    (repo / 'refs').mkdir(parents=True)
    (repo / 'refs/main').write_text('../escape')
    with pytest.raises(ValueError, match='invalid local HF revision'):
        gate.resolve_model(tmp_path)
    revision = 'a' * 40
    (repo / 'refs/main').write_text(revision)
    snapshot = repo / 'snapshots' / revision
    snapshot.mkdir(parents=True)
    (snapshot / 'model.bin').write_bytes(b'local')
    assert gate.resolve_model(tmp_path) == snapshot


def test_non_windows_refusal_produces_false_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, 'native_windows', lambda: False)
    monkeypatch.setattr(gate, 'pilot', lambda *a: pytest.fail('must refuse before engines'))
    assert gate.main(['--output', str(tmp_path)]) == 1
    report = json.loads(next(tmp_path.glob('run-*/evidence.json')).read_text())
    assert not report['windows_verified'] and not report['contract_passed']
    assert 'native Windows required' in report['errors'][0]


def test_preparation_never_claims_windows_even_on_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, 'native_windows', lambda: True)
    monkeypatch.setattr(gate, 'resolve_model', lambda p: p)
    monkeypatch.setattr(gate, 'tool_path', lambda n: __file__)
    monkeypatch.setattr(gate.subprocess, 'check_output', lambda *a, **k: 'test-version')
    monkeypatch.setattr(gate, 'pilot', lambda *a: {'quality': {'fixture_only': True}})
    assert gate.main(['--local-preparation', '--output', str(tmp_path)]) == 0
    report = json.loads(next(tmp_path.glob('run-*/evidence.json')).read_text())
    assert report['contract_passed'] and not report['windows_verified']


def test_missing_engine_fails_preparation_not_skip(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, 'native_windows', lambda: False)
    monkeypatch.setattr(gate, 'tool_path', lambda n: __file__)
    monkeypatch.setattr(gate.subprocess, 'check_output', lambda *a, **k: 'test-version')
    monkeypatch.setattr(gate, 'resolve_model', lambda p: (_ for _ in ()).throw(FileNotFoundError('model missing')))
    assert gate.main(['--local-preparation', '--output', str(tmp_path)]) == 1
    report = json.loads(next(tmp_path.glob('run-*/evidence.json')).read_text())
    assert not report['windows_verified'] and not report['contract_passed']
    assert 'model missing' in report['errors'][0]
