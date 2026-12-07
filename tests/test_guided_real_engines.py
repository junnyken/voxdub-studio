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


@pytest.fixture
def cache_snapshot(tmp_path):
    cache = tmp_path / 'cache'
    repo = cache / 'models--Systran--faster-whisper-tiny'
    snapshot = repo / 'snapshots' / ('a' * 40)
    snapshot.mkdir(parents=True)
    (repo / 'blobs').mkdir()
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt'):
        blob = repo / 'blobs' / name
        blob.write_bytes(b'fixture-' + name.encode())
        (snapshot / name).symlink_to('../../blobs/' + name)
    return cache, repo, snapshot, tmp_path / 'materialized'


def test_materialize_hf_double_link_global_nested_blob(cache_snapshot):
    cache, repo, snapshot, dest = cache_snapshot
    global_blob = cache / 'blobs/95/95abc'
    global_blob.parent.mkdir(parents=True)
    global_blob.write_bytes(b'actual-global-bytes')
    (repo / 'blobs/model.bin').unlink()
    (repo / 'blobs/model.bin').symlink_to('../../blobs/95/95abc')
    (snapshot / 'ignored.secret').write_bytes(b'do-not-copy')
    assert gate.materialize_model(snapshot, cache, dest) == dest
    assert (dest / 'model.bin').read_bytes() == global_blob.read_bytes()
    assert len(list(dest.iterdir())) == 4
    metadata = json.loads((dest.parent / 'model-materialization.json').read_text())
    entry = metadata['files']['model.bin']
    assert len(entry['hops']) == 2
    assert entry['source_sha256'] == entry['materialized_sha256'] == gate.sha(global_blob)
    assert gate.GuidedWhisperASR('/unused', dest)._inventory()
    with pytest.raises(ValueError, match='fresh_destination'):
        gate.materialize_model(snapshot, cache, dest)


@pytest.mark.parametrize('case', ['outside_final', 'outside_reenter', 'directory_link',
                                  'root_link', 'arbitrary_cache', 'too_many_links'])
def test_materialize_rejects_untrusted_paths(cache_snapshot, tmp_path, case):
    cache, repo, snapshot, dest = cache_snapshot
    blob = repo / 'blobs/model.bin'
    blob.unlink()
    outside = tmp_path / 'outside'
    outside.write_bytes(b'outside')
    if case == 'outside_final':
        blob.symlink_to(outside)
    elif case == 'outside_reenter':
        outside.unlink()
        outside.symlink_to(repo / 'blobs/config.json')
        blob.symlink_to(outside)
    elif case == 'directory_link':
        (cache / 'linked').symlink_to(repo / 'blobs', target_is_directory=True)
        blob.symlink_to(cache / 'linked/config.json')
    elif case == 'root_link':
        blob.write_bytes(b'valid')
        alias = tmp_path / 'alias'
        alias.symlink_to(cache, target_is_directory=True)
        cache, snapshot = alias, alias / snapshot.relative_to(cache)
    elif case == 'arbitrary_cache':
        (cache / 'arbitrary').write_bytes(b'untrusted')
        blob.symlink_to(cache / 'arbitrary')
    else:
        for i in range(9):
            (repo / 'blobs' / str(i)).symlink_to(str(i + 1))
        (repo / 'blobs/9').write_bytes(b'end')
        blob.symlink_to('0')
    with pytest.raises(ValueError):
        gate.materialize_model(snapshot, cache, dest)
    assert not (dest.parent / 'model-materialization.json').exists()


@pytest.mark.parametrize('name', ['model.bin', 'config.json', 'tokenizer.json', 'vocabulary.txt'])
def test_materialize_missing_required_files(cache_snapshot, name):
    cache, repo, snapshot, dest = cache_snapshot
    (snapshot / name).unlink()
    with pytest.raises((ValueError, FileNotFoundError)):
        gate.materialize_model(snapshot, cache, dest)


def test_materialize_detects_source_tamper(cache_snapshot, monkeypatch):
    cache, repo, snapshot, dest = cache_snapshot
    original = gate.sha
    def tamper(path):
        (repo / 'blobs' / Path(path).name).write_bytes(b'changed')
        return original(path)
    monkeypatch.setattr(gate, 'sha', tamper)
    with pytest.raises(ValueError, match='model_changed'):
        gate.materialize_model(snapshot, cache, dest)


def test_materialize_uses_consistent_native_identity(cache_snapshot, monkeypatch):
    cache, repo, snapshot, dest = cache_snapshot
    calls = []
    def native_identity(*, fd=None, path=None):
        calls.append('fd' if fd is not None else 'path')
        return ('native-volume-file-id-size-time',)
    monkeypatch.setattr(gate.jobs, '_source_signature', native_identity)
    gate.materialize_model(snapshot, cache, dest)
    assert calls.count('fd') == 8 and calls.count('path') == 8
    assert (dest.parent / 'model-materialization.json').is_file()


def test_pilot_persists_materialization_before_preflight_failure(cache_snapshot, tmp_path, monkeypatch):
    cache, repo, snapshot, dest = cache_snapshot
    root = tmp_path / 'project'
    root.mkdir()
    (root / 'mau_kiem_chay.mp4').write_bytes(b'owned-fixture')
    (root / 'mau_kiem_chay.json').write_text(json.dumps({
        'sha256': gate.sha(root / 'mau_kiem_chay.mp4'), 'byte': 13}))
    output = tmp_path / 'run'
    output.mkdir()
    monkeypatch.setattr(gate, 'ROOT', root)
    original = gate.materialize_model
    def materialize(model, explicit_cache, destination):
        assert explicit_cache == root / 'models/whisper'
        assert (output / 'model-paths.json').is_file()
        return original(model, cache, destination)
    monkeypatch.setattr(gate, 'materialize_model', materialize)
    original_sha = gate.sha
    monkeypatch.setattr(gate, 'sha', lambda path: original_sha(path) if Path(path).is_file() else 'unused')
    def fail(*args):
        assert (output / 'model-materialization.json').is_file()
        raise RuntimeError('actual preflight failure sentinel')
    monkeypatch.setattr(gate.GuidedWhisperASR, 'preflight', fail)
    with pytest.raises(RuntimeError, match='preflight failure sentinel'):
        gate.pilot(output, snapshot)
