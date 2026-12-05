"""VG7 sampled offline OCR adapter. Raw extras survive in jobs' raw.jsonl only.

Trusted local engines/tools, not an OS sandbox. No setup, fallback or downloads.
Chinese/English bundled recognizer has limited Vietnamese accuracy.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

from autodub.guided_script_jobs import JobBlocked, JobCancelled, _ProbeBudget, _safe
from autodub.guided_worker_transport import run_json_worker
from autodub.template_media import probe, duration, tool_path

WORKER = Path(__file__).parent / 'media' / 'guided_ocr_worker.py'


class GuidedOCRAdapter:
    """preflight(settings); run(media, settings, cancel, emit) -> sampling report.

    python defaults to settings.ocr_venv_python_path(). model_dir optionally
    asserts the package's bundled model directory (never substitutes models).
    Time budgets cover frame extraction and actual inference, not UI threads.
    run optionally selects sorted original-grid frame_indices; frame_done receives
    index/requested/timestamp/start/end only after the actual worker frame event.
    The four positional run arguments and default sampling remain unchanged.
    """
    def __init__(self, python=None, model_dir=None, *, every_s=2.0, max_frames=32,
                 timeout_s=180, idle_s=30):
        if not (math.isfinite(every_s) and every_s >= .1 and
                type(max_frames) is int and 1 <= max_frames <= 32 and
                0 < idle_s <= timeout_s <= 600):
            raise ValueError('invalid_ocr_budget')
        self.python, self.model_dir = python, model_dir
        self.every_s, self.max_frames = every_s, max_frames
        self.timeout_s, self.idle_s = timeout_s, idle_s
        self._inventory = None

    def _command(self, settings):
        python = Path(self.python or settings.ocr_venv_python_path()).absolute()
        # Venv executables are commonly symlinks; model files must not be.
        if not python.is_file():
            raise JobBlocked('ocr_interpreter_missing')
        return [str(python), '-I', str(WORKER)]

    @staticmethod
    def _env():
        env = os.environ.copy()
        env.update(OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2', MKL_NUM_THREADS='2',
                   PYTHONUTF8='1')
        return env

    def preflight(self, settings):
        values = []
        run_json_worker(self._command(settings) + ['--inventory'], env=self._env(),
                        cancel=None, receive=values.append, timeout_s=30, idle_s=30)
        if len(values) != 1 or set(values[0]) != {'versions', 'python', 'files'}:
            raise JobBlocked('ocr_inventory_protocol')
        inv = values[0]
        if self.model_dir is not None:
            directory = _safe(self.model_dir).resolve()
            if any(Path(inv['files'][k]['path']).parent != directory for k in ('det', 'cls', 'rec')):
                raise JobBlocked('ocr_model_directory_mismatch')
        self._inventory = inv
        digest = hashlib.sha256(json.dumps(inv['files'], sort_keys=True).encode()).hexdigest()
        return dict(engine='rapidocr-onnxruntime', model='bundled-PP-OCRv4',
                    engine_version=inv['versions']['rapidocr-onnxruntime'], options=dict(
                        model_sha256=digest, inventory=inv, cpu_threads=2,
                        sampling_policy='first-frame-at-or-after-grid-v1', every_s=self.every_s,
                        max_frames=self.max_frames, max_resolution=960,
                        timestamp_semantics='sampled_window', sampled_window_s=.001,
                        coverage='sampled_frames_only_not_continuous_text',
                        raw_metadata='raw.jsonl_only_session_projects_start_end_text',
                        recognition_text_score=0.0, language='bundled-Chinese-English'))

    def _frame(self, media, target, requested, cancel, deadline):
        command = [tool_path('ffmpeg'), '-hide_banner', '-nostdin', '-loglevel', 'info',
                   '-protocol_whitelist', 'file', '-threads', '2', '-i', str(media),
                   '-an', '-sn', '-dn', '-vf',
                   f"select=gte(t\\,{requested}),scale=w='min(960,iw)':h='min(960,ih)':force_original_aspect_ratio=decrease,showinfo",
                   '-frames:v', '1', '-threads', '2', '-y', str(target)]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            try:
                stop = min(deadline, time.monotonic() + self.idle_s)
                while proc.poll() is None:
                    if cancel.is_set():
                        raise JobCancelled()
                    if time.monotonic() >= stop:
                        raise TimeoutError('ocr_frame_timeout')
                    if os.fstat(err.fileno()).st_size > 1024**2:
                        raise JobBlocked('ocr_ffmpeg_output_limit')
                    cancel.wait(.025)
                err.seek(0)
                log = err.read(1024**2 + 1)
                stamps = re.findall(rb'\bpts_time:([0-9.eE+-]+)', log)
                if proc.returncode or not target.is_file() or not stamps or len(log) > 1024**2:
                    raise JobBlocked('ocr_frame_failed')
                return float(stamps[0])
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)

    def run(self, media, settings, cancel, emit, *, frame_indices=None, frame_done=None):
        if self._inventory is None:
            raise JobBlocked('ocr_preflight_required')
        if cancel.is_set():
            raise JobCancelled()
        media = _safe(media)
        if media.suffix.lower() != '.mp4' or not media.is_file():
            raise JobBlocked('ocr_local_mp4_required')
        deadline = time.monotonic() + self.timeout_s
        probe_deadline = min(deadline, time.monotonic() + self.idle_s)

        class ProbeCancel:
            def is_set(inner):
                if time.monotonic() >= probe_deadline:
                    raise TimeoutError('ocr_probe_timeout')
                return cancel.is_set()

            def wait(inner, seconds):
                return cancel.wait(seconds)

        seconds = duration(next(s for s in probe(media, tool_path('ffprobe'),
                            _ProbeBudget(ProbeCancel()))['streams'] if s.get('codec_type') == 'video'))
        if not math.isfinite(seconds) or not 0 < seconds <= 86400:
            raise JobBlocked('ocr_invalid_duration')
        grid = [i for i in range(self.max_frames) if i * self.every_s < seconds]
        if frame_indices is None:
            frame_indices = grid
        if (type(frame_indices) is not list or any(type(i) is not int or i not in grid
                for i in frame_indices) or frame_indices != sorted(set(frame_indices))):
            raise JobBlocked('ocr_invalid_frame_selection')
        frames = []
        # System temp, never source directory; remove only this owned directory.
        with tempfile.TemporaryDirectory(prefix='guided-ocr-') as temporary:
            root = Path(temporary)
            for index in frame_indices:
                requested = index * self.every_s
                if requested >= seconds:
                    break
                target = root / f'{index}.png'
                actual = self._frame(media, target, requested, cancel, deadline)
                if not math.isfinite(actual) or not requested <= actual < seconds:
                    raise JobBlocked('ocr_frame_timestamp')
                frames.append(dict(index=index, path=str(target), requested=requested,
                                   timestamp=actual, start=actual, end=min(actual + .001, seconds)))
            request = root / 'request.json'
            request.write_text(json.dumps(dict(inventory=self._inventory, frames=frames)), encoding='utf-8')
            state = dict(ready=False, done=False, frame=0, count=0, records=0)

            def receive(item):
                if type(item) is not dict or state['done']:
                    raise JobBlocked('ocr_protocol')
                event = item.get('event')
                if event == 'ready' and item == {'event': 'ready'} and not state['ready']:
                    state['ready'] = True
                    return
                if not state['ready']:
                    raise JobBlocked('ocr_protocol')
                if event == 'done' and item == {'event': 'done'} and state['frame'] == len(frames):
                    state['done'] = True
                    return
                if state['frame'] >= len(frames) or item.get('frame') != frames[state['frame']]['index']:
                    raise JobBlocked('ocr_protocol_frame')
                frame = frames[state['frame']]
                extra = dict(frame_index=frame['index'], sampled_at=frame['timestamp'],
                             requested_at=frame['requested'], timestamp_semantics='sampled_window')
                if event == 'record' and set(item) == {'event', 'frame', 'text', 'bbox', 'confidence'}:
                    box, score = item['bbox'], item['confidence']
                    if (type(item['text']) is not str or len(item['text'].encode()) > 65536 or
                        type(score) not in (int, float) or not 0 <= score <= 1 or
                        type(box) is not list or len(box) != 4 or any(
                            type(p) is not list or len(p) != 2 or any(type(v) not in (int, float)
                            or not math.isfinite(v) or not 0 <= v <= 960 for v in p) for p in box)):
                        raise JobBlocked('ocr_protocol_detection')
                    emit(dict(start=frame['start'], end=frame['end'], text=item['text'],
                              bbox=box, confidence=score, observation='detection', **extra))
                    state['count'] += 1
                    state['records'] += 1
                    if state['records'] > 900:
                        raise JobBlocked('ocr_record_limit')
                elif event == 'frame' and set(item) == {'event', 'frame', 'count'} and type(item['count']) is int and item['count'] == state['count']:
                    if not state['count']:
                        emit(dict(start=frame['start'], end=frame['end'], text='', bbox=None,
                                  confidence=None, observation='empty_frame', **extra))
                    if frame_done is not None:
                        frame_done({k: v for k, v in frame.items() if k != 'path'})
                    state['frame'] += 1
                    state['count'] = 0
                else:
                    raise JobBlocked('ocr_protocol')

            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('ocr_total_timeout')
            run_json_worker(self._command(settings) + ['--request', str(request)],
                            env=self._env(), cancel=cancel, receive=receive,
                            timeout_s=remaining, idle_s=min(self.idle_s, remaining))
            if not state['done']:
                raise JobBlocked('ocr_incomplete')
        return dict(frames=[{k: v for k, v in f.items() if k != 'path'} for f in frames],
                    coverage='sampled_frames_only', records=state['records'])
