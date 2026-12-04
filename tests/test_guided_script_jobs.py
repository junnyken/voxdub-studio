"""Real ffmpeg acquisition; injected fixture adapters test control flow, not ASR/OCR accuracy."""
import hashlib
import json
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
    assert copied.parent.stat().st_mode & 0o077 == 0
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
    alias.symlink_to(media)
    assert run(alias)['reason'] == 'symlink_or_traversal'
    assert media.read_bytes() == original


def test_installed_wrappers_precisely_blocked(media):
    settings = SimpleNamespace(whisper_venv_configured=lambda: True, ocr_configured=lambda: True)
    for kind, reason in [('transcript', 'unsupported_raw_before_strip'), ('ocr', 'unsupported_uncancellable')]:
        result = jobs.run_local_extraction(media, media.parent, settings, threading.Event(), rights=RIGHTS, kinds=(kind,))
        assert result['state'] == 'failed' and reason in result['reason']
        assert result['stage'] == 'preflight' and result['cache_keys'] == {}
