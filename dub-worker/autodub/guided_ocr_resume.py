"""Source-frame OCR resume, using the core pinned Win32/POSIX cache IO.

Trusted adapters/acquisition only; caller keeps acquired bytes and project/cache
roots immutable and exclusive during execution. Checksums are not authenticity.
No video segmentation, timestamp inference, model setup or human confirmation.
"""
import copy
import json
import math
import os
from pathlib import Path
import tempfile
import threading

from autodub import guided_script_cache as cache
from autodub import guided_script_jobs as jobs
from autodub import guided_script_session as session
from autodub.guided_script_resume import _digest

POLICY = 'source-frame-original-grid-v1'


def _project(spec, rows):
    records = []
    index = spec['sampling']['frame_index']
    for ordinal, row in enumerate(rows):
        records.append(dict(record_id='ocr-frame-' + session._hash([
            spec['source_sha256'], index, ordinal]), source_sha256=spec['source_sha256'],
            type='ocr', start=row['start'], end=row['end'], original_text=row['text'],
            quality='missing' if row['observation'] == 'empty_frame' else 'unreviewed',
            **{k: copy.deepcopy(spec[k]) for k in ('engine', 'model', 'engine_version', 'options')},
            options_hash=session._hash(spec['options'])))
    return records


def _observations(spec, rows, frame):
    index, requested = spec['sampling']['frame_index'], spec['sampling']['requested_at']
    session._fields(frame, 'index requested timestamp start end')
    actual = frame['timestamp']
    if (frame['index'] != index or frame['requested'] != requested or
            type(actual) not in (int, float) or not math.isfinite(actual) or
            not requested <= actual < spec['duration'] or frame['start'] != actual or
            frame['end'] != min(actual + .001, spec['duration']) or not rows or len(rows) > 900):
        raise jobs.JobBlocked('ocr_frame_completion_mismatch')
    for row in rows:
        session._fields(row, 'start end text bbox confidence observation frame_index sampled_at requested_at timestamp_semantics')
        if (row['frame_index'] != index or row['requested_at'] != requested or
                row['sampled_at'] != actual or row['start'] != actual or
                row['end'] != frame['end'] or row['timestamp_semantics'] != 'sampled_window'):
            raise jobs.JobBlocked('ocr_observation_frame_mismatch')
        session._text(row['text'], True)
        if row['observation'] == 'empty_frame':
            if len(rows) != 1 or row['text'] != '' or row['bbox'] is not None or row['confidence'] is not None:
                raise jobs.JobBlocked('ocr_empty_frame_evidence')
        elif row['observation'] == 'detection':
            box, score = row['bbox'], row['confidence']
            if (type(score) not in (int, float) or not 0 <= score <= 1 or
                    type(box) is not list or len(box) != 4 or any(type(p) is not list or
                    len(p) != 2 or any(type(v) not in (int, float) or not math.isfinite(v)
                    or not 0 <= v <= 960 for v in p) for p in box)):
                raise jobs.JobBlocked('ocr_detection_evidence')
        else:
            raise jobs.JobBlocked('ocr_observation_kind')


def run_ocr_resume(acquired_path, projectroot, cache_root, settings, cancel_event, *,
                   acquisition, rights, adapter, source_id='local-video',
                   existing_session=None, expected_session_hash=None):
    """Run trusted frame-selection adapter on verified original acquired MP4.

    adapter.preflight(settings) returns standard metadata; run retains its four
    positional arguments plus frame_indices=list[int], frame_done(frame_dict).
    Completion callback must follow actual worker frame completion, including an
    explicit empty observation. Completed frames survive later cancellation.
    Returns session/merge_report/raw_ref/resume_report and reused/extracted_frames.
    Existing sessions require exact source and expected snapshot hash; conflicts
    are archived by merge_attempt, never replacing corrections or confirmations.
    """
    result = dict(state='failed', reason=None, session=None, raw_ref=None,
                  merge_report=None, resume_report=None, reused_frames=0,
                  extracted_frames=0, resume_supported=False,
                  acquisition=copy.deepcopy(acquisition))
    specs, completed, attempt = [], {}, None
    try:
        session._fields(rights, 'status declarer declared_at scope')
        if rights['status'] != 'declared' or any(type(rights[k]) is not str or not rights[k].strip()
                for k in ('declarer', 'declared_at', 'scope')):
            raise jobs.JobBlocked('rights_declaration_required_before_source_io')
        # Validate binding before opening cache, source or creating attempt files.
        root, path = jobs._safe(projectroot), jobs._safe(acquired_path)
        cache_root = jobs._safe(cache_root)
        if cache_root == root or not cache_root.is_relative_to(root):
            raise jobs.JobBlocked('project_owned_cache_root_required')
        if (path.relative_to(root).as_posix() != acquisition['local_ref'] or
                path.suffix.lower() != '.mp4' or not path.is_file()):
            raise jobs.JobBlocked('explicit_acquired_root_reference_required')
        if acquisition['verification'] != 'bytes_copied_and_sha256_verified':
            raise jobs.JobBlocked('verified_acquisition_required')
        session._sha(acquisition['media_sha256'])
        if _digest(path, cancel_event) != (acquisition['media_sha256'], acquisition['size_bytes']):
            raise jobs.JobBlocked('acquisition_hash_mismatch')
        source = {k: acquisition[k] for k in ('media_sha256', 'size_bytes', 'duration', 'local_ref')}
        source.update(source_id=source_id, rights=rights, hash_status='caller_supplied_unverified')
        current = session.create_session(source, []) if existing_session is None else session.validate_session(existing_session)
        if current['source'] != source or (existing_session is not None and expected_session_hash != current['snapshot_hash']):
            raise jobs.JobBlocked('existing_session_source_or_hash_mismatch')
        result['session'] = current
        metadata = copy.deepcopy(adapter.preflight(settings))
        session.cache_key(source['media_sha256'], **metadata)
        options = metadata['options']
        every, maximum = options['every_s'], options['max_frames']
        if (type(every) not in (int, float) or not math.isfinite(every) or every < .1 or
                type(maximum) is not int or not 1 <= maximum <= 32 or
                options['sampling_policy'] != 'first-frame-at-or-after-grid-v1' or
                options['timestamp_semantics'] != 'sampled_window'):
            raise jobs.JobBlocked('ocr_invalid_sampling_options')
        for index in range(maximum):
            if index * every >= source['duration']:
                break
            # Whole-source interval: actual selected frame may cross grid cells.
            specs.append(cache.chunk_key(source['media_sha256'], duration=source['duration'],
                interval=[0, source['duration']], kind='ocr', **metadata, clock='absolute', offset=0,
                sampling=dict(policy=POLICY, frame_index=index, requested_at=index * every)))
        result['resume_supported'] = True
        attempt = Path(tempfile.mkdtemp(prefix='guided-ocr-resume-', dir=root))
        result['raw_ref'] = (attempt / 'raw.jsonl').relative_to(root).as_posix()
        with (attempt / 'raw.jsonl').open('x', encoding='utf-8') as output:
            def journal(value):
                output.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + '\n')
                output.flush()
                if output.tell() > session.MAX_BYTES:
                    raise jobs.JobBlocked('raw_journal_cap')
                os.fsync(output.fileno())

            missing = []
            for index, spec in enumerate(specs):
                jobs._check(cancel_event)
                hit = cache.load_completed_chunk(cache_root, spec)
                if hit is None:
                    missing.append(index)
                    continue
                provenance = hit['provenance']
                if provenance.get('completion') != 'worker_frame_done' or provenance.get('policy') != POLICY:
                    raise jobs.JobBlocked('ocr_cached_completion_evidence_required')
                _observations(spec, provenance['observations'], provenance['frame'])
                if hit['raw_records'] != _project(spec, provenance['observations']):
                    raise jobs.JobBlocked('ocr_cached_projection_mismatch')
                completed[index] = hit
                result['reused_frames'] += 1
                journal(dict(event='cache_hit', frame_index=index, key=spec['key'], provenance=provenance))
            pending = {}

            def emit(row):
                journal(dict(event='observation', raw=row))
                index = row['frame_index']
                if type(index) is not int or index not in missing or index in completed:
                    raise jobs.JobBlocked('ocr_unrequested_frame')
                pending.setdefault(index, []).append(copy.deepcopy(row))
                if sum(map(len, pending.values())) > 900:
                    raise jobs.JobBlocked('ocr_pending_record_cap')

            def frame_done(frame):
                index = frame['index']
                if type(index) is not int or index not in missing or index in completed:
                    raise jobs.JobBlocked('ocr_unrequested_completion')
                spec, rows = specs[index], pending.get(index, [])
                _observations(spec, rows, frame)
                # Completion evidence remains valid if cancellation arrives now.
                if (_digest(path, threading.Event()) != (source['media_sha256'], source['size_bytes']) or
                        adapter.preflight(settings) != metadata):
                    raise jobs.JobBlocked('source_or_adapter_changed')
                value = cache.completed_chunk(spec, _project(spec, rows), state='extracted',
                    provenance=dict(policy=POLICY, frame=copy.deepcopy(frame),
                                    observations=copy.deepcopy(rows), completion='worker_frame_done'))
                cache.save_completed_chunk(cache_root, spec, value)
                completed[index] = value
                pending.pop(index, None)
                result['extracted_frames'] += 1
                journal(dict(event='frame_done', frame=frame, key=spec['key']))

            if missing:
                adapter.run(path, settings, cancel_event, emit,
                            frame_indices=missing, frame_done=frame_done)
            jobs._check(cancel_event)
            if len(completed) != len(specs):
                raise jobs.JobBlocked('ocr_incomplete_frames')
            if (_digest(path, cancel_event) != (source['media_sha256'], source['size_bytes']) or
                    adapter.preflight(settings) != metadata):
                raise jobs.JobBlocked('source_or_adapter_changed')
        result['state'] = 'extracted'
    except jobs.JobCancelled:
        result.update(state='cancelled', reason='cancelled')
    except TimeoutError:
        result.update(state='timed_out', reason='finite_stage_timeout')
    except jobs.JobBlocked as exc:
        result.update(state='blocked', reason=str(exc))
    except Exception as exc:
        result.update(state='failed', reason='invalid_cache_input_or_adapter:' + type(exc).__name__)
    if specs:
        result['resume_report'] = dict(completed=sorted(completed),
            missing=[i for i in range(len(specs)) if i not in completed], state=result['state'])
    if completed and result['session'] is not None:
        records = [row for i in sorted(completed) for row in completed[i]['raw_records']]
        try:
            result['session'], result['merge_report'] = session.merge_attempt(result['session'], records,
                state='extracted', expected_session_hash=result['session']['snapshot_hash'])
        except (ValueError, KeyError, TypeError):
            result.update(state='failed', reason='completed_frames_session_merge_failed')
    if attempt is not None:
        with (attempt / 'result.json').open('x', encoding='utf-8') as output:
            json.dump(result, output, ensure_ascii=False, allow_nan=False)
    return result
