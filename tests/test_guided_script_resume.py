"""Real generated media/segmentation, fixture adapters: no accuracy evidence.

Not native Windows proof. These tests require existing ffmpeg/ffprobe only.
"""
import copy
import hashlib
import os
from types import SimpleNamespace
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

from autodub import guided_script_resume as r
from autodub import guided_script_jobs as jobs
from autodub import guided_script_session as s


class FixtureAdapter:
    def __init__(self, cancel_at=None):
        self.calls = 0
        self.cancel_at = cancel_at
        self.option = 1

    def preflight(self, settings):
        return dict(engine='fixture', model='fixture', engine_version='1',
                    options=dict(model_sha256='b'*64, option=self.option))

    def run(self, media, settings, cancel, emit):
        self.calls += 1
        # Inspect actual segment, not a fake runner success.
        stream, rate = r._audio(media, cancel)
        assert stream['codec_name'] == 'alac' and rate == 16000
        emit(dict(start=0, end=.2, text='fixture raw'))
        if self.calls == self.cancel_at:
            cancel.set()
            raise jobs.JobCancelled()


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'existing local tools required')
class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / 'cache'
        self.cache.mkdir()
        self.media = self.root / 'source.mp4'
        subprocess.run([shutil.which('ffmpeg'), '-nostdin', '-loglevel', 'error',
            '-f', 'lavfi', '-i', 'color=size=32x32:rate=10:duration=2',
            '-f', 'lavfi', '-i', 'sine=sample_rate=16000:duration=2',
            '-c:v', 'libx264', '-c:a', 'alac', str(self.media)], check=True,
            timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        self.acquisition = dict(media_sha256=hashlib.sha256(self.media.read_bytes()).hexdigest(),
            size_bytes=self.media.stat().st_size, duration=2, local_ref='source.mp4',
            verification='bytes_copied_and_sha256_verified')
        self.rights = dict(status='declared', declarer='fixture',
            declared_at='2026-01-01T00:00:00+00:00', scope='fixture test')

    def run_job(self, adapter, **kw):
        tools = lambda name: shutil.which(name)
        with patch.object(r, 'tool_path', side_effect=tools):
            return r.run_chunked_extraction(self.media, self.root, self.cache, None,
                threading.Event(), acquisition=self.acquisition, rights=self.rights,
                adapters={'transcript': adapter}, chunk_seconds=1, **kw)

    def test_runner_probes_cache_backend_before_extraction(self):
        adapter = FixtureAdapter()
        with patch.object(r.cache, 'check_pinned_io', side_effect=NotImplementedError) as probe:
            result = self.run_job(adapter)
        probe.assert_called_once_with(self.cache)
        self.assertEqual(result['state'], 'blocked')
        self.assertEqual(result['reason'], 'pinned_cache_io_unsupported_on_platform')
        self.assertEqual(adapter.calls, 0)

    def test_cancel_resume_and_invalidated_options(self):
        first = self.run_job(FixtureAdapter(cancel_at=2))
        self.assertEqual(first['state'], 'cancelled')
        self.assertEqual(first['extracted_chunks'], 1)
        self.assertEqual(len(first['resume_report']['missing']), 1)
        self.assertEqual(len(list(self.cache.glob('*.json'))), 1)
        second = self.run_job(FixtureAdapter(), existing_session=first['session'],
            expected_session_hash=first['session']['snapshot_hash'])
        self.assertEqual(second['state'], 'extracted', second['reason'])
        self.assertEqual(second['reused_chunks'], 1)
        self.assertEqual(second['extracted_chunks'], 1)
        self.assertEqual(len(second['session']['records']), 2)
        self.assertFalse(second['session']['active_confirmations'])
        adapter = FixtureAdapter()
        adapter.option = 2
        changed = self.run_job(adapter)
        self.assertEqual(changed['reused_chunks'], 0)
        self.assertEqual(changed['extracted_chunks'], 2)
        self.acquisition['media_sha256'] = 'c'*64
        invalid = self.run_job(FixtureAdapter())
        self.assertEqual(invalid['reason'], 'acquisition_hash_mismatch')

    def test_corrupt_cache_never_reruns(self):
        self.assertEqual(self.run_job(FixtureAdapter())['state'], 'extracted')
        for path in self.cache.glob('*.json'):
            path.write_text('{}')
        adapter = FixtureAdapter()
        result = self.run_job(adapter)
        self.assertEqual(result['state'], 'failed')
        self.assertEqual(adapter.calls, 0)

    def test_correction_conflict_and_projection(self):
        first = self.run_job(FixtureAdapter())
        current = first['session']
        record = current['records'][0]
        current = s.revise_record(current, record['raw']['record_id'], 'human',
            expected_revision=0, expected_hash=record['revisions'][0]['hash'])
        class Different(FixtureAdapter):
            def run(self, media, settings, cancel, emit):
                emit(dict(start=0, end=1.2, text='changed raw'))
        # Changed config gets new cache keys but stable record IDs.
        adapter = Different()
        adapter.option = 3
        result = self.run_job(adapter, existing_session=current,
            expected_session_hash=current['snapshot_hash'])
        self.assertEqual(result['state'], 'extracted', result['reason'])
        self.assertIn(record['raw']['record_id'], result['merge_report']['conflicts'])
        self.assertEqual(result['session']['records'][0], current['records'][0])
        self.assertIn('1.2', (self.root / result['raw_ref']).read_text())

    def test_probe_decimal_duration_resumes_without_losing_final_chunk(self):
        self.acquisition['duration'] = 1.999999
        first = self.run_job(FixtureAdapter())
        self.assertEqual(first['state'], 'extracted', first['reason'])
        self.assertEqual(first['extracted_chunks'], 2)
        second = self.run_job(FixtureAdapter())
        self.assertEqual(second['state'], 'extracted', second['reason'])
        self.assertEqual(second['reused_chunks'], 2)
        self.assertEqual(second['extracted_chunks'], 0)

    def test_fractional_chunks_decode_to_exact_source_samples(self):
        plan = list(r._sample_plan(1.999999, 1.00001, 16000))
        decoded = []
        tools = lambda name: shutil.which(name)
        def pcm(path):
            return subprocess.run([shutil.which('ffmpeg'), '-nostdin', '-v', 'error',
                '-i', str(path), '-map', '0:a:0', '-f', 's16le', '-'],
                check=True, timeout=20, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE).stdout
        with patch.object(r, 'tool_path', side_effect=tools):
            for index, (interval, sampling) in enumerate(plan):
                target = self.root / f'exact-{index}.mp4'
                r._segment(self.media, target, interval, 16000,
                           threading.Event(), 20, sampling=sampling)
                decoded.append(pcm(target))
                self.assertEqual(len(decoded[-1]) // 2,
                                 sampling['sample_right'] - sampling['sample_left'])
        self.assertEqual(b''.join(decoded), pcm(self.media))
        self.assertEqual(plan[0][1]['sample_right'], plan[1][1]['sample_left'])

    def test_real_twenty_second_three_chunks(self):
        source = self.root / 'sixty.mp4'
        subprocess.run([shutil.which('ffmpeg'), '-nostdin', '-v', 'error',
            '-f', 'lavfi', '-i', 'sine=sample_rate=16000:duration=60',
            '-c:a', 'alac', str(source)], check=True, timeout=20,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        with patch.object(r, 'tool_path', side_effect=lambda name: shutil.which(name)):
            for index, (interval, sampling) in enumerate(r._sample_plan(60, 20, 16000)):
                target = self.root / f'twenty-{index}.mp4'
                r._segment(source, target, interval, 16000,
                           threading.Event(), 20, sampling=sampling)
                stream, rate = r._audio(target, threading.Event())
                self.assertEqual(r.Fraction(stream['time_base']) * int(stream['duration_ts']), 20)
                self.assertEqual(rate, 16000)

    def test_ocr_is_explicitly_blocked(self):
        result = self.run_job(FixtureAdapter(), kinds=('ocr',))
        self.assertEqual(result['state'], 'blocked')
        self.assertFalse(result['resume_supported'])


class DigestTests(unittest.TestCase):
    def test_shared_signatures_checked_before_after_and_path(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'source.mp4'
            path.write_bytes(b'original')
            for signatures, blocked in (([('id',)] * 3, False),
                                        ([('id',), ('mutated',), ('id',)], True),
                                        ([('id',), ('id',), ('replacement',)], True)):
                with patch.object(jobs, '_source_signature', side_effect=signatures) as signature:
                    if blocked:
                        with self.assertRaisesRegex(jobs.JobBlocked, 'acquisition_changed'):
                            r._digest(path, threading.Event())
                    else:
                        self.assertEqual(r._digest(path, threading.Event()),
                                         (hashlib.sha256(b'original').hexdigest(), 8))
                        self.assertEqual(signature.call_count, 3)
                        self.assertIn('fd', signature.call_args_list[0].kwargs)
                        self.assertIn('fd', signature.call_args_list[1].kwargs)
                        self.assertEqual(signature.call_args_list[2].kwargs, {'path': path})

    @unittest.skipUnless(os.name == 'nt', 'Native Windows descriptor/path metadata')
    def test_native_digest_ignores_incompatible_crt_identity(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'source.mp4'
            path.write_bytes(b'original')
            real_fstat = os.fstat
            def crt_stat(fd):
                value = real_fstat(fd)
                return SimpleNamespace(st_size=value.st_size, st_dev=0, st_ino=0,
                                       st_mtime_ns=0, st_ctime_ns=0)
            with patch.object(os, 'fstat', side_effect=crt_stat):
                self.assertEqual(r._digest(path, threading.Event()),
                                 (hashlib.sha256(b'original').hexdigest(), 8))


class ProjectionTests(unittest.TestCase):
    def test_projection_preserves_metadata_and_original_source_hash(self):
        metadata = FixtureAdapter().preflight(None)
        spec = r.cache.chunk_key('a'*64, duration=2, interval=[1,2], kind='transcript',
            **metadata, sampling=r.POLICY, clock='relative', offset=1)
        records, projections = r._project(spec, [dict(start=0, end=1.5, text='raw')])
        self.assertEqual(records[0]['options'], metadata['options'])
        self.assertEqual(records[0]['source_sha256'], 'a'*64)
        self.assertEqual(records[0]['quality'], 'noisy')
        self.assertEqual(projections[0]['engine_end'], 1.5)
        with self.assertRaises(ValueError):
            r._project(spec, [dict(start=0, end=1.501, text='raw')])


class SamplePlanTests(unittest.TestCase):
    def spec(self, interval, sampling, duration):
        return r.cache.chunk_key('a'*64, duration=duration, interval=interval,
            kind='transcript', **FixtureAdapter().preflight(None),
            sampling=sampling, clock='relative', offset=interval[0])

    def test_fractional_shared_boundaries_descriptor_and_projection(self):
        plan = list(r._sample_plan(3, 1.00001, 16000))
        self.assertEqual([x[1]['sample_left'] for x in plan], [0, 16000, 32000])
        self.assertEqual([x[1]['sample_right'] for x in plan], [16000, 32000, 48000])
        interval, sampling = plan[1]
        spec = self.spec(interval, sampling, 3)
        self.assertEqual(spec['offset'], 1)
        self.assertEqual(spec['offset'], sampling['source_origin'])
        self.assertEqual(sampling['sample_rate'], 16000)
        self.assertEqual(sampling['method'], 'alac-audio-sample-trim-v3')
        records, projections = r._project(spec, [dict(start=0, end=.2, text='raw')])
        value = r.cache.completed_chunk(spec, records, state='extracted', provenance={})
        self.assertFalse(projections)
        self.assertEqual(r.cache._records(spec, value['raw_records'])[0]['start'], 1)
        old = dict(sampling, method='alac-audio-sample-trim-v2')
        self.assertNotEqual(spec['key'], self.spec(interval, old, 3)['key'])

    def test_final_sample_is_clipped_with_explicit_noisy_projection(self):
        interval, sampling = list(r._sample_plan(1.999999, 1.00001, 16000))[-1]
        self.assertEqual(interval, [1, 1.999999])
        self.assertEqual(sampling['sample_right'], 32000)
        spec = self.spec(interval, sampling, 1.999999)
        emission = dict(start=0, end=1, text='raw')
        records, projections = r._project(spec, [emission])
        self.assertEqual(emission['end'], 1)
        self.assertEqual(records[0]['quality'], 'noisy')
        self.assertEqual(records[0]['end'], interval[1] - interval[0])
        self.assertEqual(projections[0]['engine_end'], 1)
        value = r.cache.completed_chunk(spec, records, state='extracted', provenance={})
        self.assertLessEqual(r.cache._records(spec, value['raw_records'])[0]['end'], 1.999999)

    def test_integer_twenty_second_three_chunk_plan(self):
        plan = list(r._sample_plan(60, 20, 16000))
        self.assertEqual([x[0] for x in plan], [[0, 20], [20, 40], [40, 60]])
        self.assertEqual([x[1]['sample_right'] - x[1]['sample_left'] for x in plan],
                         [320000] * 3)

    def test_zero_sample_chunks_are_rejected(self):
        with self.assertRaisesRegex(ValueError, 'chunk_rounds_to_zero_samples'):
            list(r._sample_plan(.001, .00001, 16000))
