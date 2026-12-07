"""Mocked engine control/provenance tests; no OCR accuracy claim or model IO."""
import copy
import json
import shutil
import subprocess
import threading

import pytest

from autodub import guided_ocr_resume as resume
from autodub import guided_script_ocr as ocr
from autodub import guided_script_session as session
from autodub.guided_script_jobs import JobCancelled
from autodub import guided_script_jobs as jobs


@pytest.fixture
def host(tmp_path, monkeypatch):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('Real ffmpeg/ffprobe unavailable; source acquisition not verified')
    original = tmp_path / 'source.mp4'
    def acquire(color):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i',
                        f'color=c={color}:s=64x64:r=10:d=3', '-c:v', 'libx264', str(original)],
                       check=True, timeout=15, capture_output=True)
        return jobs._acquire(original, tmp_path, threading.Event(), None, None)
    _, media, acquisition = acquire('black')
    root = tmp_path / 'cache'
    root.mkdir()
    rights = dict(status='declared', declarer='fixture', declared_at='2026-12-04', scope='test')
    adapter = ocr.GuidedOCRAdapter(every_s=2, max_frames=2)
    adapter._inventory = {'fixture': True}
    metadata = dict(engine='mock-local-ocr', model='mock-model', engine_version='1', options=dict(
        model_sha256='a' * 64, every_s=2, max_frames=2,
        sampling_policy='first-frame-at-or-after-grid-v1', timestamp_semantics='sampled_window'))
    monkeypatch.setattr(adapter, 'preflight', lambda settings: copy.deepcopy(metadata))
    monkeypatch.setattr(adapter, '_command', lambda settings: ['explicit-mock-worker'])
    monkeypatch.setattr(ocr, 'probe', lambda *args: {'streams': [{'codec_type': 'video'}]})
    monkeypatch.setattr(ocr, 'duration', lambda stream: 3.0)
    monkeypatch.setattr(ocr, 'tool_path', lambda name: name)
    sampled, inferred = [], []
    def frame(media, target, requested, cancel, deadline):
        sampled.append(requested)
        return requested + .04
    monkeypatch.setattr(adapter, '_frame', frame)
    control = dict(stop=None, empty=False, text='  RAW text  ')
    def worker(command, **kwargs):
        request = json.loads(open(command[-1], encoding='utf-8').read())
        receive = kwargs['receive']
        receive(dict(event='ready'))
        for frame in request['frames']:
            index = frame['index']
            inferred.append(index)
            if not control['empty']:
                receive(dict(event='record', frame=index, text=control['text'],
                    bbox=[[1, 2], [30, 2], [30, 20], [1, 20]], confidence=.73))
            if control['stop'] == 'unfinished':
                raise JobCancelled()
            receive(dict(event='frame', frame=index, count=0 if control['empty'] else 1))
            if control['stop'] == 'after_first':
                raise JobCancelled()
        receive(dict(event='done'))
    monkeypatch.setattr(ocr, 'run_json_worker', worker)
    def replace_source():
        nonlocal media
        _, media, updated = acquire('white')
        acquisition.clear()
        acquisition.update(updated)
    def run(**kwargs):
        return resume.run_ocr_resume(media, tmp_path, root, None, threading.Event(),
            acquisition=acquisition, rights=rights, adapter=adapter, **kwargs)
    return dict(run=run, acquisition=acquisition, rights=rights, media=media,
                metadata=metadata, control=control, sampled=sampled, inferred=inferred,
                cache=root, adapter=adapter, project=tmp_path, replace_source=replace_source)


def test_cancel_after_completed_frame_reuses_original_grid(host):
    host['control']['stop'] = 'after_first'
    first = host['run']()
    assert first['state'] == 'cancelled'
    assert first['resume_report']['completed'] == [0]
    assert first['resume_report']['missing'] == [1]
    host['control']['stop'] = None
    second = host['run']()
    assert second['state'] == 'extracted'
    assert second['reused_frames'] == 1 and second['extracted_frames'] == 1
    assert host['inferred'] == [0, 1]
    assert host['sampled'] == [0, 2, 2]  # extraction precedes inference; resume decodes only index 1
    assert [r['raw']['start'] for r in second['session']['records']] == [.04, 2.04]


def test_empty_frame_has_evidence_and_hits(host):
    host['control']['empty'] = True
    first = host['run']()
    second = host['run']()
    assert first['state'] == second['state'] == 'extracted'
    assert second['reused_frames'] == 2 and second['extracted_frames'] == 0
    assert all(r['raw']['quality'] == 'missing' for r in second['session']['records'])
    entries = [json.loads(p.read_text()) for p in host['cache'].glob('*.json')]
    assert all(e['provenance']['completion'] == 'worker_frame_done' for e in entries)
    assert all(e['provenance']['observations'][0]['observation'] == 'empty_frame' for e in entries)


def test_unfinished_detection_journaled_but_never_hit(host):
    host['control']['stop'] = 'unfinished'
    first = host['run']()
    assert first['state'] == 'cancelled' and first['extracted_frames'] == 0
    assert not list(host['cache'].iterdir())
    journal = (host['project'] / first['raw_ref']).read_text()
    assert '  RAW text  ' in journal and 'confidence' in journal
    host['control']['stop'] = None
    second = host['run']()
    assert second['reused_frames'] == 0 and second['extracted_frames'] == 2
    assert host['inferred'] == [0, 0, 1]


@pytest.mark.parametrize('change', ['model', 'options', 'source'])
def test_identity_invalidation(host, change):
    assert host['run']()['state'] == 'extracted'
    if change == 'model':
        host['metadata']['options']['model_sha256'] = 'b' * 64
    elif change == 'options':
        host['metadata']['options']['recognition_text_score'] = .1
    else:
        before = host['acquisition']['media_sha256']
        host['replace_source']()
        assert host['acquisition']['media_sha256'] != before
    second = host['run']()
    assert second['state'] == 'extracted' and second['reused_frames'] == 0


@pytest.mark.parametrize('option,value', [('every_s', float('nan')), ('max_frames', True),
    ('sampling_policy', 'unknown'), ('model_sha256', 'invalid')])
def test_invalid_options_block_before_engine(host, option, value):
    host['metadata']['options'][option] = value
    result = host['run']()
    assert result['state'] in ('blocked', 'failed')
    assert host['inferred'] == [] and not list(host['cache'].iterdir())


def test_raw_metadata_and_hit_journal_preserved(host):
    first = host['run']()
    second = host['run']()
    assert first['state'] == second['state'] == 'extracted'
    entries = [json.loads(p.read_text()) for p in host['cache'].glob('*.json')]
    raw = next(e['provenance']['observations'][0] for e in entries
               if e['spec']['sampling']['frame_index'] == 0)
    assert raw == dict(start=.04, end=.041, text='  RAW text  ',
        bbox=[[1, 2], [30, 2], [30, 20], [1, 20]], confidence=.73,
        observation='detection', frame_index=0, sampled_at=.04, requested_at=0,
        timestamp_semantics='sampled_window')
    hits = [json.loads(line) for line in (host['project'] / second['raw_ref']).read_text().splitlines()]
    assert hits[0]['provenance']['observations'][0] == raw
    assert all(r['raw']['original_text'] == '  RAW text  ' and not r['confirmations']
               for r in second['session']['records'])


def test_stable_ids_and_correction_conflicts(host):
    first = host['run']()['session']
    record = first['records'][0]
    rid, revision = record['raw']['record_id'], record['revisions'][-1]
    edited = session.revise_record(first, rid, 'human correction',
        expected_revision=revision['revision'], expected_hash=revision['hash'])
    same = host['run'](existing_session=edited, expected_session_hash=edited['snapshot_hash'])
    assert same['merge_report']['unchanged'] == [r['raw']['record_id'] for r in first['records']]
    host['metadata']['options']['model_sha256'] = 'c' * 64
    host['control']['text'] = 'new engine output'
    changed = host['run'](existing_session=edited, expected_session_hash=edited['snapshot_hash'])
    assert rid in changed['merge_report']['conflicts']
    kept = changed['session']['records'][0]
    assert kept['raw'] == record['raw']
    assert kept['revisions'][-1]['corrected_text'] == 'human correction'
    assert not kept['confirmations']


def test_rights_before_source_io(host, monkeypatch):
    host['rights']['status'] = 'unknown'
    monkeypatch.setattr(resume.jobs, '_safe', lambda *a: pytest.fail('source IO before rights'))
    assert host['run']()['reason'] == 'rights_declaration_required_before_source_io'


def test_source_hash_and_path_binding_before_cache_io(host, monkeypatch):
    monkeypatch.setattr(resume.cache, 'load_completed_chunk', lambda *a: pytest.fail('cache IO'))
    host['acquisition']['media_sha256'] = 'd' * 64
    assert host['run']()['reason'] == 'acquisition_hash_mismatch'
    host['acquisition']['local_ref'] = '../other.mp4'
    assert host['run']()['reason'] == 'explicit_acquired_root_reference_required'


def test_corrupt_cache_never_silently_hits_or_reruns(host):
    assert host['run']()['state'] == 'extracted'
    entry = next(host['cache'].glob('*.json'))
    entry.write_text('{broken', encoding='utf-8')
    host['inferred'].clear()
    assert host['run']()['state'] == 'failed'
    assert host['inferred'] == []


def test_callback_requires_actual_worker_completion(host):
    host['control']['stop'] = 'unfinished'
    callbacks, rows = [], []
    with pytest.raises(JobCancelled):
        host['adapter'].run(host['media'], None, threading.Event(), rows.append,
                            frame_indices=[1], frame_done=callbacks.append)
    assert rows[0]['frame_index'] == 1 and rows[0]['requested_at'] == 2
    assert callbacks == []


@pytest.mark.parametrize('selection', [[1, 0], [0, 0], [2], [True]])
def test_adapter_rejects_invalid_original_grid_selection(host, selection):
    with pytest.raises(ocr.JobBlocked):
        host['adapter'].run(host['media'], None, threading.Event(), lambda row: None,
                            frame_indices=selection)
    assert not host['sampled'] and not host['inferred']


def test_mutated_acquired_bytes_block_before_cache_or_engine(host, monkeypatch):
    assert host['run']()['state'] == 'extracted'
    host['inferred'].clear()
    monkeypatch.setattr(resume.cache, 'load_completed_chunk', lambda *a: pytest.fail('cache IO'))
    media = host['media']
    original = media.read_bytes()
    with media.open('r+b') as stream:
        stream.seek(len(original) // 2)
        stream.write(bytes([original[len(original) // 2] ^ 1]))
    assert media.stat().st_size == len(original)
    assert host['run']()['reason'] == 'acquisition_hash_mismatch'
    assert host['inferred'] == []
