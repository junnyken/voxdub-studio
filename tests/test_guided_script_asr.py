"""Protocol/lifecycle fixtures, not ASR accuracy evidence."""
import json
from pathlib import Path
import subprocess
import sys
import threading

import pytest

from autodub.guided_script_asr import GuidedWhisperASR
from autodub.guided_script_jobs import JobBlocked, JobCancelled


@pytest.fixture
def adapter(tmp_path):
    model = tmp_path / 'model'
    model.mkdir()
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.json'):
        (model / name).write_bytes(b'fixture')
    return GuidedWhisperASR(sys.executable, model, timeout_s=2, no_progress_s=1)


def fake_worker(monkeypatch, tmp_path, body):
    script = tmp_path / 'worker.py'
    script.write_text(body)
    original = subprocess.Popen
    processes = []
    def launch(args, **kwargs):
        proc = original([sys.executable, '-u', str(script)], **kwargs)
        processes.append(proc)
        return proc
    monkeypatch.setattr(subprocess, 'Popen', launch)
    return processes


def ready(adapter):
    adapter._verified = {'options': {'model_sha256': adapter._inventory()}}


def test_preflight_metadata_and_inventory(adapter, monkeypatch, tmp_path):
    versions = dict(python='3.12', **{k: '1.0' for k in ('faster-whisper', 'ctranslate2', 'av', 'tokenizers')})
    fake_worker(monkeypatch, tmp_path, 'print(' + repr(json.dumps(versions)) + ')')
    metadata = adapter.preflight(None)
    assert set(metadata) == {'engine', 'model', 'engine_version', 'options'}
    assert metadata['options']['local_files_only'] is True
    assert metadata['options']['device'] == 'cpu'
    assert len(metadata['options']['model_sha256']) == 64
    metadata['options']['device'] = 'cuda'
    assert adapter._verified['options']['device'] == 'cpu'
    (adapter.model / 'config.json').write_bytes(b'changed')
    with pytest.raises(JobBlocked, match='changed_since_preflight'):
        adapter.run(tmp_path / 'private.mp4', None, threading.Event(), lambda _: None)


def test_raw_emissions(adapter, monkeypatch, tmp_path):
    ready(adapter)
    raw = {'start': 0.123456789, 'end': 2.987654321, 'text': '  hello\n世界  '}
    events = [{'event': 'ready'}, raw, {'event': 'done'}]
    processes = fake_worker(monkeypatch, tmp_path, '\n'.join('print(' + repr(json.dumps(e)) + ')' for e in events))
    emitted = []
    adapter.run(tmp_path / 'private.mp4', None, threading.Event(), emitted.append)
    assert emitted == [raw]
    assert processes[0].poll() == 0


@pytest.mark.parametrize('line', [
    '{"start":-1,"end":2,"text":"x"}',
    '{"start":0,"end":NaN,"text":"x"}',
    '{"start":true,"end":2,"text":"x"}',
    '{"start":0,"end":0,"text":"x"}',
    '{"start":0,"start":1,"end":2,"text":"x"}',
    '{"event":"done","extra":1}', 'not-json',
])
def test_bad_protocol(adapter, monkeypatch, tmp_path, line):
    ready(adapter)
    processes = fake_worker(monkeypatch, tmp_path,
                            'print(\'{"event":"ready"}\')\nprint(' + repr(line) + ')')
    with pytest.raises((JobBlocked, ValueError)):
        adapter.run(tmp_path / 'private.mp4', None, threading.Event(), lambda _: None)
    assert processes[0].poll() is not None


@pytest.mark.parametrize('cancel', [False, True])
def test_hung_process_reaped(adapter, monkeypatch, tmp_path, cancel):
    ready(adapter)
    adapter.timeout = .2
    adapter.idle = .1
    processes = fake_worker(monkeypatch, tmp_path, 'import time\ntime.sleep(10)')
    event = threading.Event()
    timer = threading.Timer(.05, event.set) if cancel else None
    if timer:
        timer.start()
    try:
        with pytest.raises(JobCancelled if cancel else TimeoutError):
            adapter.run(tmp_path / 'private.mp4', None, event, lambda _: None)
    finally:
        if timer:
            timer.join()
    assert processes[0].poll() is not None


def test_stderr_bounded_and_missing_done(adapter, monkeypatch, tmp_path):
    ready(adapter)
    processes = fake_worker(monkeypatch, tmp_path,
                            'import sys\nsys.stderr.write("x"*200000)\nprint(\'{"event":"ready"}\')')
    with pytest.raises(JobBlocked, match='missing_completion'):
        adapter.run(tmp_path / 'private.mp4', None, threading.Event(), lambda _: None)
    assert len(adapter.stderr_tail) == 8192
    assert processes[0].poll() == 0


def test_snapshot_link_policy(adapter, tmp_path):
    external = tmp_path / 'external'
    external.write_bytes(b'weights')
    (adapter.model / 'model.bin').unlink()
    (adapter.model / 'model.bin').symlink_to(external)
    with pytest.raises(JobBlocked, match='outside_cache'):
        adapter._inventory()
    cache = tmp_path / 'hf-repo'
    blobs = cache / 'blobs'
    blobs.mkdir(parents=True)
    (blobs / 'hash').write_bytes(b'weights')
    snapshot = cache / 'snapshots' / 'revision'
    snapshot.mkdir(parents=True)
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.json'):
        (snapshot / name).symlink_to(blobs / 'hash')
    assert len(GuidedWhisperASR(sys.executable, snapshot)._inventory()) == 64


def test_required_files_and_budget(adapter):
    (adapter.model / 'tokenizer.json').unlink()
    with pytest.raises(JobBlocked, match='incomplete'):
        adapter._inventory()
    with pytest.raises(ValueError):
        GuidedWhisperASR(sys.executable, adapter.model, timeout_s=float('inf'))


def test_driver_calls_installed_library_without_transforming(monkeypatch, capsys, tmp_path):
    import runpy
    import types
    calls = []
    raw = types.SimpleNamespace(start=.123456789, end=1.987654321, text='  raw  ')
    class Model:
        def __init__(self, path, **options):
            calls.append((path, options))
        def transcribe(self, path, **options):
            calls.append((path, options))
            return iter([raw]), None
    monkeypatch.setitem(sys.modules, 'faster_whisper', types.SimpleNamespace(WhisperModel=Model))
    monkeypatch.setattr(sys, 'argv', ['worker', 'run', '/explicit/snapshot', str(tmp_path / 'private.mp4'), '2'])
    runpy.run_path(str(Path(__file__).parents[1] / 'autodub/speech/guided_whisper_worker.py'), run_name='__main__')
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert events == [{'event': 'ready'}, vars(raw), {'event': 'done'}]
    assert calls[0] == ('/explicit/snapshot', dict(device='cpu', compute_type='int8', cpu_threads=2, num_workers=1, local_files_only=True))
    assert calls[1][1]['vad_filter'] is False
    assert calls[1][1]['condition_on_previous_text'] is False


def test_total_timeout_with_continuing_segments(adapter, monkeypatch, tmp_path):
    ready(adapter)
    adapter.timeout, adapter.idle = .2, 1
    processes = fake_worker(monkeypatch, tmp_path,
        'import time\nprint(\'{"event":"ready"}\')\nwhile True:\n print(\'{"start":0,"end":1,"text":"raw"}\', flush=True)\n time.sleep(.02)')
    emitted = []
    with pytest.raises(TimeoutError):
        adapter.run(tmp_path / 'private.mp4', None, threading.Event(), emitted.append)
    assert emitted
    assert processes[0].poll() is not None


@pytest.mark.parametrize('layout', ['nested', 'outside', 'linked_blobs', 'linked_subdir', 'internal_dirlink', 'linked_snapshot', 'plain_root'])
def test_nested_snapshot_blob_policy(tmp_path, layout):
    repo = tmp_path / 'models--fixture--whisper'
    blobs = repo / 'blobs'
    nested = blobs / '95'
    nested.mkdir(parents=True)
    blob = nested / 'hash'
    blob.write_bytes(b'weights')
    snapshot = repo / 'snapshots' / 'revision'
    snapshot.mkdir(parents=True)
    if layout == 'outside':
        blob = tmp_path / 'private-target'
        blob.write_bytes(b'weights')
    elif layout in ('linked_blobs', 'linked_subdir', 'internal_dirlink'):
        directory = blobs if layout == 'linked_blobs' else nested
        moved = blobs / 'moved' if layout == 'internal_dirlink' else tmp_path / 'moved'
        directory.rename(moved)
        directory.symlink_to(moved, target_is_directory=True)
    elif layout == 'linked_snapshot':
        alias = repo / 'snapshots' / 'alias'
        alias.symlink_to(snapshot, target_is_directory=True)
        snapshot = alias
    elif layout == 'plain_root':
        snapshot = tmp_path / 'plain'
        snapshot.mkdir()
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.json'):
        (snapshot / name).symlink_to(blob)
    if layout == 'nested':
        import os
        for path in snapshot.iterdir():
            path.unlink()
            path.symlink_to(os.path.relpath(blob, snapshot))
    engine = GuidedWhisperASR(sys.executable, snapshot)
    if layout == 'nested':
        digest = engine._inventory()
        blob.write_bytes(b'changed bytes')
        assert engine._inventory() != digest
    else:
        with pytest.raises(JobBlocked, match='outside_cache|explicit_real_snapshot_required') as error:
            engine._inventory()
        assert str(tmp_path) not in str(error.value)
        assert 'private-target' not in str(error.value)


@pytest.mark.skipif(sys.platform != 'win32', reason='requires real Windows filesystem semantics')
def test_windows_snapshot_case_and_short_alias(tmp_path):
    import ctypes
    repo = tmp_path / 'LongCacheRepositoryName'
    blobs = repo / 'blobs' / '95'
    blobs.mkdir(parents=True)
    blob = blobs / 'hash'
    blob.write_bytes(b'weights')
    snapshot = repo / 'snapshots' / 'revision'
    snapshot.mkdir(parents=True)
    for name in ('model.bin', 'config.json', 'tokenizer.json', 'vocabulary.json'):
        (snapshot / name).symlink_to(blob)
    expected = GuidedWhisperASR(sys.executable, snapshot)._inventory()
    assert GuidedWhisperASR(sys.executable, str(snapshot).swapcase())._inventory() == expected
    buffer = ctypes.create_unicode_buffer(32768)
    get_short = ctypes.windll.kernel32.GetShortPathNameW
    get_short.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32]
    assert get_short(str(snapshot), buffer, len(buffer))
    assert GuidedWhisperASR(sys.executable, buffer.value)._inventory() == expected
