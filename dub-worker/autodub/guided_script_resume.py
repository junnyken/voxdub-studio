"""Actual local transcript chunk resume; trusted immutable acquisition required.

Audio-only ALAC chunks share exact half-open sample boundaries, without context.
Only the final chunk may cover less than one sample beyond declared duration;
projected evidence remains within the source. ASR word timing is model dependent.
OCR is blocked: re-encoding video cannot promise exact source frame coordinates.
Windows is explicitly blocked by cache's pinned-path capability guard. No model
installation/inference fallback. Trusted adapters must stop/reap before returning.
Caller keeps acquired bytes/root immutable and exclusively owned during the run;
path checks/hash verification are not protection against a hostile concurrent owner.
"""
import copy
from datetime import datetime, timezone
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time

from autodub import guided_script_cache as cache
from autodub import guided_script_session as session
from autodub import guided_script_jobs as jobs
from autodub.template_media import probe, tool_path

POLICY = {'method': 'alac-audio-sample-trim-v3', 'overlap': False,
          'sample_boundary_policy': 'shared-floor-interior-ceil-final-v3',
          'context_loss': True, 'end_overshoot': 'clamp-at-most-0.5s-noisy-v1'}


def _tool(name):
    path = Path(tool_path(name))
    if not path.is_absolute() or not path.is_file():
        raise jobs.JobBlocked('absolute_local_tool_required')
    return str(path)


def _digest(path, cancel):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        if not 0 < before.st_size <= jobs.MAX_SOURCE_BYTES:
            raise jobs.JobBlocked('bounded_acquisition_required')
        while block := stream.read(1024 * 1024):
            jobs._check(cancel)
            digest.update(block)
        after = os.fstat(stream.fileno())
    signature = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
    if signature(before) != signature(after) or signature(after) != signature(path.lstat()):
        raise jobs.JobBlocked('acquisition_changed')
    return digest.hexdigest(), after.st_size


def _audio(path, cancel):
    info = probe(path, _tool('ffprobe'), jobs._ProbeBudget(cancel))
    streams = [s for s in info['streams'] if s.get('codec_type') == 'audio']
    if len(streams) != 1:
        raise jobs.JobBlocked('exactly_one_audio_stream_required')
    stream = streams[0]
    rate = int(stream['sample_rate'])
    if not 1 <= rate <= 192000 or Fraction(stream.get('start_time', '0')) != 0:
        raise jobs.JobBlocked('zero_origin_bounded_audio_required')
    return stream, rate


def _sample_plan(duration, chunk_seconds, rate):
    """Snap shared interior boundaries down; cover only the final fractional sample."""
    nominal = cache.compile_chunks(duration, chunk_seconds)
    step = Fraction(str(chunk_seconds)) * rate
    boundaries = [math.floor(index * step) for index in range(len(nominal))]
    boundaries.append(math.ceil(Fraction(str(duration)) * rate))
    for index, (left, right) in enumerate(zip(boundaries, boundaries[1:])):
        if right <= left:
            raise ValueError('chunk_rounds_to_zero_samples')
        origin = left / rate
        end = duration if index == len(nominal) - 1 else right / rate
        yield [origin, end], dict(POLICY, sample_left=left, sample_right=right,
                                 sample_rate=rate, source_origin=origin)


def _segment(source, target, interval, rate, cancel, timeout_s, *, sampling):
    # Consume the integer plan directly: converting float seconds back into
    # sample positions can otherwise shift a shared boundary by one sample.
    left, right = sampling['sample_left'], sampling['sample_right']
    command = [_tool('ffmpeg'), '-nostdin', '-hide_banner', '-loglevel', 'error',
               '-protocol_whitelist', 'file', '-i', str(source), '-map', '0:a:0',
               '-vn', '-sn', '-dn', '-af',
               f'atrim=start_sample={left}:end_sample={right},asetpts=PTS-STARTPTS',
               '-c:a', 'alac', '-threads', '1', '-n', str(target)]
    with tempfile.TemporaryFile() as err:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=err)
        try:
            deadline = time.monotonic() + timeout_s
            while process.poll() is None:
                jobs._check(cancel)
                if time.monotonic() >= deadline:
                    raise TimeoutError('segment_timeout')
                if os.fstat(err.fileno()).st_size > 1048576 or target.exists() and target.stat().st_size > jobs.MAX_SOURCE_BYTES:
                    raise jobs.JobBlocked('segment_resource_limit')
                cancel.wait(.025)
            if process.returncode:
                raise jobs.JobBlocked('segment_failed')
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
    stream, actual_rate = _audio(target, cancel)
    if (actual_rate != rate or stream['codec_name'] != 'alac' or
            Fraction(stream['time_base']) * int(stream['duration_ts']) != Fraction(right-left, rate)):
        raise jobs.JobBlocked('segment_sample_extent_unverified')


def _project(spec, emissions):
    """Keep adapter options identical; per-record clipping goes in provenance."""
    records, projections = [], []
    length = spec['interval'][1] - spec['interval'][0]
    for index, item in enumerate(emissions):
        start, end = item['start'], item['end']
        session._number(start, length)
        session._number(end, length + .5)
        quality = 'unreviewed'
        if end > length:
            if not start < length or end - length > .5:
                raise jobs.JobBlocked('chunk_end_overshoot')
            projections.append(dict(ordinal=index, engine_start=start,
                                    engine_end=end, projected_end=length))
            end, quality = length, 'noisy'
        records.append(dict(record_id=f'emission-{index}', source_sha256=spec['source_sha256'],
            type=spec['kind'], start=start, end=end, original_text=item['text'], quality=quality,
            **{k: copy.deepcopy(spec[k]) for k in ('engine', 'model', 'engine_version', 'options')},
            options_hash=session._hash(spec['options'])))
    return records, projections


def run_chunked_extraction(acquired_path, projectroot, cache_root, settings, cancel_event, *,
                           acquisition, rights, adapters, source_id='local-video',
                           kinds=('transcript',), chunk_seconds=30, segment_timeout_s=60,
                           existing_session=None, expected_session_hash=None):
    """Return session, resume_report, merge_report, raw_ref and acquisition.

    acquisition is jobs._acquire's manifest, explicitly verified again here.
    Corrupt cache fails, never silently reruns. Only complete adapter returns are
    cached; partial emissions remain in raw JSONL. Cache hits require fresh local
    preflight per chunk. expected_session_hash is required for an existing session.
    No review/confirmation is created. Error reasons omit adapter exception text.
    """
    result = dict(state='failed', reason=None, session=None, acquisition=copy.deepcopy(acquisition),
                  raw_ref=None, resume_report=None, merge_report=None, reused_chunks=0,
                  extracted_chunks=0, context_loss=True, resume_supported=False)
    specs, completed, attempt = [], [], None
    try:
        session._fields(rights, 'status declarer declared_at scope')
        if rights['status'] != 'declared' or any(not isinstance(rights[k], str) or not rights[k].strip()
                for k in ('declarer', 'declared_at', 'scope')):
            raise jobs.JobBlocked('rights_declaration_required_before_source_io')
        if tuple(kinds) != ('transcript',):
            raise jobs.JobBlocked('ocr_chunk_source_frame_coordinates_unsupported')
        session._number(segment_timeout_s, 600)
        if not segment_timeout_s:
            raise jobs.JobBlocked('positive_segment_timeout_required')
        root = jobs._safe(projectroot)
        # Capability guard before any extraction; no weaker Windows path fallback.
        fd = cache._root_fd(cache_root)
        os.close(fd)
        path = jobs._safe(acquired_path)
        if not path.is_file() or path.suffix.lower() != '.mp4' or path.relative_to(root).as_posix() != acquisition['local_ref']:
            raise jobs.JobBlocked('explicit_acquired_root_reference_required')
        if acquisition['verification'] != 'bytes_copied_and_sha256_verified':
            raise jobs.JobBlocked('verified_acquisition_required')
        if _digest(path, cancel_event) != (acquisition['media_sha256'], acquisition['size_bytes']):
            raise jobs.JobBlocked('acquisition_hash_mismatch')
        source = {k: acquisition[k] for k in ('media_sha256', 'size_bytes', 'duration', 'local_ref')}
        source.update(source_id=source_id, rights=rights, hash_status='caller_supplied_unverified')
        current = session.create_session(source, []) if existing_session is None else session.validate_session(existing_session)
        if current['source'] != source or (existing_session is not None and expected_session_hash != current['snapshot_hash']):
            raise jobs.JobBlocked('existing_session_source_or_hash_mismatch')
        result['session'] = current
        adapter = adapters.get('transcript')
        if adapter is None:
            raise jobs.JobBlocked('explicit_local_adapter_required')
        stream, rate = _audio(path, cancel_event)
        if Fraction(stream['time_base']) * int(stream['duration_ts']) < Fraction(str(source['duration'])):
            raise jobs.JobBlocked('audio_does_not_cover_source_interval')
        metadata = copy.deepcopy(adapter.preflight(settings))
        session.cache_key(source['media_sha256'], **metadata)
        for interval, sampling in _sample_plan(source['duration'], chunk_seconds, rate):
            specs.append(cache.chunk_key(source['media_sha256'], duration=source['duration'], interval=interval,
                kind='transcript', **metadata, sampling=sampling,
                clock='relative', offset=interval[0]))
        result['resume_supported'] = True
        attempt = Path(tempfile.mkdtemp(prefix='guided-resume-', dir=root))
        journal = attempt / 'raw.jsonl'
        result['raw_ref'] = journal.relative_to(root).as_posix()
        with journal.open('x', encoding='utf-8') as output:
            for index, spec in enumerate(specs):
                jobs._check(cancel_event)
                if adapter.preflight(settings) != metadata:
                    raise jobs.JobBlocked('adapter_metadata_changed')
                hit = cache.load_completed_chunk(cache_root, spec)
                if hit is not None:
                    completed.append(hit)
                    result['reused_chunks'] += 1
                    continue
                chunk = attempt / f'chunk-{index}.mp4'
                try:
                    _segment(path, chunk, spec['interval'], rate, cancel_event, segment_timeout_s,
                             sampling=spec['sampling'])
                    emissions = []
                    def emit(item):
                        output.write(json.dumps(dict(chunk_key=spec['key'], raw=item), ensure_ascii=False, allow_nan=True) + '\n')
                        if output.tell() > session.MAX_BYTES:
                            raise jobs.JobBlocked('raw_journal_cap')
                        output.flush()
                        os.fsync(output.fileno())
                        if len(emissions) >= 1000:
                            raise jobs.JobBlocked('chunk_record_cap')
                        emissions.append(copy.deepcopy(item))
                    adapter.run(chunk, settings, cancel_event, emit)
                    jobs._check(cancel_event)
                    if adapter.preflight(settings) != metadata or _digest(path, cancel_event) != (source['media_sha256'], source['size_bytes']):
                        raise jobs.JobBlocked('source_or_adapter_changed')
                    records, projections = _project(spec, emissions)
                    value = cache.completed_chunk(spec, records, state='extracted', provenance=dict(
                        completed_at=datetime.now(timezone.utc).isoformat(), projections=projections,
                        segmentation=spec['sampling'], source_sha256=source['media_sha256']))
                    cache.save_completed_chunk(cache_root, spec, value)
                    completed.append(value)
                    result['extracted_chunks'] += 1
                finally:
                    chunk.unlink(missing_ok=True)
        if _digest(path, cancel_event) != (source['media_sha256'], source['size_bytes']):
            raise jobs.JobBlocked('acquisition_changed')
        result['state'] = 'extracted'
    except jobs.JobCancelled:
        result.update(state='cancelled', reason='cancelled')
    except (TimeoutError, subprocess.TimeoutExpired):
        result.update(state='timed_out', reason='finite_stage_timeout')
    except NotImplementedError:
        result.update(state='blocked', reason='pinned_cache_io_unsupported_on_platform')
    except jobs.JobBlocked as exc:
        result.update(state='blocked', reason=str(exc))
    except Exception as exc:
        result.update(state='failed', reason='invalid_cache_input_or_adapter:' + type(exc).__name__)
    if specs:
        result['resume_report'] = cache.resume_report(specs, completed, cancelled=result['state'] == 'cancelled')
    if completed and result['session'] is not None:
        try:
            result['session'], result['merge_report'] = cache.merge_completed(result['session'], completed,
                expected_session_hash=result['session']['snapshot_hash'])
        except (ValueError, KeyError, TypeError):
            result.update(state='failed', reason='completed_chunks_session_merge_failed')
    if attempt is not None:
        with (attempt / 'result.json').open('x', encoding='utf-8') as output:
            json.dump(result, output, ensure_ascii=False, allow_nan=False)
    return result
