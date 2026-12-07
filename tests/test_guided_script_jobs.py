"""Real ffmpeg acquisition; injected fixture adapters test control flow, not ASR/OCR accuracy."""
import hashlib
import json
import os
import shutil
import socket
import subprocess
import threading
from types import SimpleNamespace

import pytest

from autodub import guided_script_jobs as jobs

RIGHTS = dict(status='declared', declarer='fixture-author', declared_at='2026-12-04', scope='local test')
META = dict(engine='fixture', model='fixture', engine_version='test-v1', options={'model_sha256': 'a' * 64})


@pytest.fixture
def media(tmp_path):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('Real ffmpeg/ffprobe unavailable; acquisition not verified')
    path = tmp_path / 'fixture.mp4'
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    'color=c=black:s=64x64:r=10:d=1', '-c:v', 'libx264', str(path)],
                   check=True, timeout=15, capture_output=True)
    return path


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('No cloud/network allowed')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)


def run(media, **kwargs):
    return jobs.run_local_extraction(media, media.parent, SimpleNamespace(), threading.Event(),
                                     rights=RIGHTS, **kwargs)


class FixtureAdapter:
    def __init__(self, events, failure=None):
        self.events, self.failure = events, failure

    def preflight(self, settings):
        return META

    def run(self, path, settings, cancel_event, emit):
        assert path.is_file()
        for event in self.events:
            emit(event)
        if self.failure:
            self.failure(cancel_event)


def test_real_acquisition_missing_engine_no_cloud(media, monkeypatch):
    # Production extraction paths must never start when missing/unsupported.
    def forbidden(*args, **kwargs):
        pytest.fail('Extraction wrapper started')
    monkeypatch.setattr('autodub.transcribe_tool.transcribe_media', forbidden)
    monkeypatch.setattr('autodub.media.text_regions.read_text_regions', forbidden)
    result = run(media)
    assert result['state'] == 'engine_missing'
    manifest = result['acquisition']
    assert manifest['media_sha256'] == hashlib.sha256(media.read_bytes()).hexdigest()
    assert manifest['size_bytes'] == media.stat().st_size
    assert manifest['duration'] == pytest.approx(1)
    copied = media.parent / manifest['local_ref']
    assert copied.read_bytes() == media.read_bytes()
    if os.name != 'nt':
        assert copied.parent.stat().st_mode & 0o077 == 0
    else:
        assert_windows_directory_acl(copied.parent)
    assert result['session']['source']['hash_status'] == 'caller_supplied_unverified'
    assert json.loads((copied.parent / 'result.json').read_text())['state'] == 'engine_missing'


def test_small_end_overshoot_preserves_raw_and_requires_correction(media):
    result = run(media, kinds=('transcript',), adapters={'transcript': FixtureAdapter(
        [dict(start=0.5, end=1.2, text='engine text')])})
    assert result['state'] == 'extracted'
    raw = result['session']['records'][0]['raw']
    assert raw['end'] == result['acquisition']['duration']
    assert raw['quality'] == 'noisy'
    assert raw['options']['timestamp_projection']['engine_end'] == 1.2
    emission = json.loads((media.parent / result['raw_ref']).read_text())
    assert emission['raw']['end'] == 1.2
    assert not result['session']['active_confirmations']


def test_rights_denied_before_any_source_io(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, '_acquire', lambda *a: pytest.fail('Source IO before rights'))
    result = jobs.run_local_extraction(tmp_path / 'absent.mp4', tmp_path, None,
                                     threading.Event(), rights={**RIGHTS, 'status': 'unknown'})
    assert result['reason'] == 'rights_declaration_required_before_source_io'
    assert not list(tmp_path.iterdir())


def test_fixture_raw_distinct_and_unreviewed(media):
    adapters = {'transcript': FixtureAdapter([dict(start=.1, end=.3, text='  raw ASR  ')]),
                'ocr': FixtureAdapter([dict(start=.5, end=.6, text=' raw OCR ')])}
    result = run(media, adapters=adapters)
    assert result['state'] == 'extracted'
    records = [r['raw'] for r in result['session']['records']]
    assert [r['original_text'] for r in records] == ['  raw ASR  ', ' raw OCR ']
    assert [r['start'] for r in records] == [.1, .5]
    assert all(r['quality'] == 'unreviewed' for r in records)
    assert result['session']['active_confirmations'] == []
    assert result['resume_supported'] is False
    assert len(result['cache_keys']) == 2


@pytest.mark.parametrize('failure,state', [('cancel', 'cancelled'), ('timeout', 'timed_out'), ('memory', 'resource_failed')])
def test_partial_preserved(media, failure, state):
    def fail(cancel):
        if failure == 'cancel':
            cancel.set()
            raise jobs.JobCancelled()
        raise TimeoutError() if failure == 'timeout' else MemoryError()
    result = run(media, kinds=('transcript',), adapters={'transcript': FixtureAdapter(
        [dict(start=0, end=.5, text='kept')], fail)})
    assert result['state'] == state and result['partial']
    assert result['stage'] == 'extracting'
    assert result['session']['records'][0]['raw']['original_text'] == 'kept'
    assert 'kept' in (media.parent / result['raw_ref']).read_text()


@pytest.mark.parametrize('start,end', [(float('inf'), .5), (.7, .6), (0, 2)])
def test_invalid_timestamps_journaled_before_validation(media, start, end):
    # Diagnostic journal retains invalid intervals; strict session rejects them.
    result = run(media, kinds=('ocr',), adapters={'ocr': FixtureAdapter([dict(start=start, end=end, text='raw')])})
    assert result['state'] == 'failed'
    assert result['session']['records'] == []
    assert 'raw' in (media.parent / result['raw_ref']).read_text()


def test_changed_source_and_symlink_rejected(media):
    original = media.read_bytes()
    result = run(media, expected_sha256='0' * 64)
    assert result['reason'] == 'source_changed'
    alias = media.parent / 'alias.mp4'
    try:
        alias.symlink_to(media)
    except OSError as exc:
        if os.name == 'nt' and getattr(exc, 'winerror', None) == 1314:
            pytest.skip('Windows symlink privilege unavailable; hash rejection verified above')
        raise
    assert run(alias)['reason'] == 'symlink_or_traversal'
    assert media.read_bytes() == original


def test_installed_wrappers_precisely_blocked(media):
    settings = SimpleNamespace(whisper_venv_configured=lambda: True, ocr_configured=lambda: True)
    for kind, reason in [('transcript', 'unsupported_raw_before_strip'), ('ocr', 'unsupported_uncancellable')]:
        result = jobs.run_local_extraction(media, media.parent, settings, threading.Event(), rights=RIGHTS, kinds=(kind,))
        assert result['state'] == 'failed' and reason in result['reason']
        assert result['stage'] == 'preflight' and result['cache_keys'] == {}


def assert_windows_directory_acl(path):
    """Check a real DACL exists; inherited ACL is not a POSIX owner-only claim."""
    import ctypes
    from ctypes import wintypes as w
    api = ctypes.WinDLL('advapi32', use_last_error=True)
    api.GetFileSecurityW.argtypes = [w.LPCWSTR, w.DWORD, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)]
    api.GetFileSecurityW.restype = w.BOOL
    api.GetSecurityDescriptorDacl.argtypes = [w.LPVOID, ctypes.POINTER(w.BOOL),
                                            ctypes.POINTER(w.LPVOID), ctypes.POINTER(w.BOOL)]
    api.GetSecurityDescriptorDacl.restype = w.BOOL
    needed = w.DWORD()
    api.GetFileSecurityW(str(path), 4, None, 0, ctypes.byref(needed))
    assert needed.value > 0
    descriptor = ctypes.create_string_buffer(needed.value)
    assert api.GetFileSecurityW(str(path), 4, descriptor, needed.value, ctypes.byref(needed))
    present, defaulted, acl = w.BOOL(), w.BOOL(), w.LPVOID()
    assert api.GetSecurityDescriptorDacl(descriptor, ctypes.byref(present),
                                        ctypes.byref(acl), ctypes.byref(defaulted))
    assert present.value and acl.value, 'Missing/null DACL grants unrestricted access'


def test_real_acquisition_expected_identity_and_binary_copy(media):
    original = media.read_bytes()
    result = run(media, expected_sha256=hashlib.sha256(original).hexdigest(),
                 expected_size=len(original))
    assert result['state'] == 'engine_missing'
    manifest = result['acquisition']
    assert manifest['verification'] == 'bytes_copied_and_sha256_verified'
    assert (manifest['width'], manifest['height'], manifest['fps']) == (64, 64, 10)
    assert (media.parent / manifest['local_ref']).read_bytes() == original


@pytest.mark.parametrize('change', ['same_size_tamper', 'same_path_replace'])
def test_source_change_during_copy_blocked(media, monkeypatch, change):
    original_check = jobs._check
    changed = False
    def mutate(cancel):
        nonlocal changed
        original_check(cancel)
        if changed:
            return
        changed = True
        original = media.read_bytes()
        if change == 'same_path_replace':
            replacement = media.with_name('replacement.mp4')
            replacement.write_bytes(original)
            try:
                os.replace(replacement, media)
            except PermissionError:
                # CRT source handles can deny delete sharing on Windows. A
                # blocked swap cannot substitute another file under the reader.
                if os.name != 'nt':
                    raise
                assert replacement.exists()
                assert media.read_bytes() == original
                raise
        else:
            with media.open('r+b') as stream:
                stream.seek(len(original) // 2)
                stream.write(bytes([original[len(original) // 2] ^ 1]))
    monkeypatch.setattr(jobs, '_check', mutate)
    with pytest.raises((jobs.JobBlocked, PermissionError)) as blocked:
        jobs._acquire(media, media.parent, threading.Event(), None, None)
    if isinstance(blocked.value, PermissionError):
        assert os.name == 'nt' and change == 'same_path_replace'
    else:
        assert str(blocked.value) == 'source_changed'
    assert changed
    assert not list(media.parent.glob('guided-script-*'))


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows descriptor/path metadata')
def test_windows_uses_handle_metadata_not_crt_stat(media, monkeypatch):
    # Synthetic CRT fields deliberately disagree with path stat. Identity must
    # still come from actual Win32 volume/file IDs and native timestamps.
    real_fstat = os.fstat
    def crt_stat(fd):
        value = real_fstat(fd)
        return SimpleNamespace(st_mode=value.st_mode, st_size=value.st_size,
                               st_dev=0, st_ino=0, st_mtime_ns=0, st_ctime_ns=0)
    monkeypatch.setattr(os, 'fstat', crt_stat)
    assert run(media)['state'] == 'engine_missing'


@pytest.mark.skipif(os.name != 'nt', reason='Native Windows identity replacement')
def test_windows_same_size_same_timestamp_replacement_has_new_identity(media):
    before = jobs._source_signature(path=media)
    timestamps = media.stat()
    replacement = media.with_name('replacement.mp4')
    replacement.write_bytes(media.read_bytes())
    os.utime(replacement, ns=(timestamps.st_atime_ns, timestamps.st_mtime_ns))
    os.replace(replacement, media)
    assert jobs._source_signature(path=media) != before


def test_same_path_replaced_between_metadata_and_open_blocked(media, monkeypatch):
    original_open = jobs.os.open
    original_bytes = media.read_bytes()
    timestamps = media.stat()
    replacement = media.with_name('replacement.mp4')
    replacement.write_bytes(original_bytes)
    os.utime(replacement, ns=(timestamps.st_atime_ns, timestamps.st_mtime_ns))
    def swap_then_open(path, flags, *args, **kwargs):
        if path == media:
            os.replace(replacement, media)
        return original_open(path, flags, *args, **kwargs)
    monkeypatch.setattr(jobs.os, 'open', swap_then_open)
    with pytest.raises(jobs.JobBlocked, match='^source_changed$'):
        jobs._acquire(media, media.parent, threading.Event(), None, None)
    assert not list(media.parent.glob('guided-script-*'))


def test_blocked_adapter_diagnostic_does_not_leak_text(media):
    class BlockedAdapter:
        def preflight(self, settings):
            raise jobs.JobBlocked('private source text or credentials')
    result = run(media, kinds=('ocr',), adapters={'ocr': BlockedAdapter()})
    assert result['state'] == 'failed'
    assert result['reason'] == 'local_job_blocked'
    assert 'private source text' not in json.dumps(result)
