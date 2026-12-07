"""Trusted VG7 transcript adapter; explicit installed interpreter + local snapshot.

No setup, model-name resolution, wrapper fallback, or inference in this process.
Snapshot must stay immutable between preflight and completion. HF snapshot links
are allowed only into that same repository cache's blobs directory.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import time

from autodub.guided_script_jobs import JobBlocked, JobCancelled
from autodub.guided_worker_transport import run_json_worker


class GuidedWhisperASR:
    def __init__(self, python_path, model_path, timeout_s=180, cpu_threads=2,
                 no_progress_s=60):
        self.python = Path(python_path).absolute()
        self.model = Path(model_path).absolute()
        if (not all(type(v) in (int, float) and math.isfinite(v) and 0 < v <= 3600
                    for v in (timeout_s, no_progress_s)) or
                type(cpu_threads) is not int or not 1 <= cpu_threads <= 2):
            raise ValueError('invalid_resource_budget')
        self.timeout, self.idle, self.threads = timeout_s, no_progress_s, cpu_threads
        self.stderr_tail = b''
        self._verified = None

    def _inventory(self):
        deadline = time.monotonic() + min(self.timeout, 30)
        root = self.model.resolve(strict=True)
        def linked_directory(path):
            return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()
        if (not root.is_dir() or not root.samefile(self.model) or
                any(linked_directory(p) for p in (self.model, *self.model.parents))):
            raise JobBlocked('explicit_real_snapshot_required')
        blobroot = root.parent.parent / 'blobs' if root.parent.name.lower() == 'snapshots' else root
        files = sorted(root.rglob('*'))
        if len(files) > 256 or not {'model.bin', 'config.json', 'tokenizer.json'} <= {p.name for p in files if p.parent == root}:
            raise JobBlocked('incomplete_or_excessive_model_inventory')
        if not any((root / name).is_file() for name in ('vocabulary.json', 'vocabulary.txt')):
            raise JobBlocked('missing_model_vocabulary')
        inventory, total = {}, 0
        for path in files:
            target = path.resolve(strict=True)
            if path.is_symlink():
                link = path.readlink()
                source = link if link.is_absolute() else path.parent / link
                if (root.parent.name.lower() != 'snapshots' or
                        not path.parent.samefile(root) or
                        not target.is_relative_to(blobroot.resolve(strict=True)) or
                        any(linked_directory(p) for p in (blobroot, *blobroot.parents)) or
                        any(linked_directory(p) for p in source.parents)):
                    raise JobBlocked('model_link_outside_cache:' + path.relative_to(root).as_posix())
            if path.is_dir():
                if linked_directory(path):
                    raise JobBlocked('model_directory_link')
                continue
            if not target.is_file():
                raise JobBlocked('model_regular_file_required')
            digest = hashlib.sha256()
            with target.open('rb') as stream:
                before = os.fstat(stream.fileno())
                if before.st_size <= 0:
                    raise JobBlocked('empty_model_file')
                while block := stream.read(1024 * 1024):
                    total += len(block)
                    if total > 8 * 1024**3 or time.monotonic() > deadline:
                        raise JobBlocked('model_verification_budget')
                    digest.update(block)
                after = os.fstat(stream.fileno())
                if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                    raise JobBlocked('model_changed')
            inventory[path.relative_to(root).as_posix()] = digest.hexdigest()
        return hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()

    def _process(self, args, cancel, receive, budget):
        env = dict(os.environ, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
                   CUDA_VISIBLE_DEVICES='', OMP_NUM_THREADS=str(self.threads))
        worker = Path(__file__).parent / 'speech' / 'guided_whisper_worker.py'
        self.stderr_tail = b''
        run_json_worker(
            [str(self.python), '-I', '-u', str(worker), *args], env=env,
            cancel=cancel, receive=receive, timeout_s=budget, idle_s=self.idle,
            on_stderr=lambda tail: setattr(self, 'stderr_tail', tail),
            timeout_message='whisper_worker_timeout')

    def preflight(self, settings):
        self._verified = None
        if not self.python.is_file() or not os.access(self.python, os.X_OK):
            raise JobBlocked('installed_python_required')
        digest = self._inventory()
        versions = []
        self._process(['metadata'], None, versions.append, min(self.timeout, 10))
        if (len(versions) != 1 or type(versions[0]) is not dict or
                set(versions[0]) != {'python', 'faster-whisper', 'ctranslate2', 'av', 'tokenizers'} or
                any(type(v) is not str or not v for v in versions[0].values())):
            raise JobBlocked('invalid_engine_metadata')
        options = dict(model_sha256=digest, device='cpu', compute_type='int8',
                       cpu_threads=self.threads, num_workers=1, local_files_only=True,
                       language=None, beam_size=5, vad_filter=False, word_timestamps=False,
                       condition_on_previous_text=False, versions=versions[0])
        self._verified = dict(engine='faster-whisper', model=str(self.model),
                              engine_version=versions[0]['faster-whisper'], options=options)
        return json.loads(json.dumps(self._verified))

    def run(self, private_mp4, settings, cancel_event, emit):
        if cancel_event.is_set():
            raise JobCancelled()
        if self._verified is None:
            raise JobBlocked('preflight_required')
        if self._inventory() != self._verified['options']['model_sha256']:
            raise JobBlocked('model_changed_since_preflight')
        state = 'ready'
        def receive(item):
            nonlocal state
            if type(item) is not dict:
                raise JobBlocked('invalid_worker_protocol')
            if item == {'event': 'ready'} and state == 'ready':
                state = 'segments'
            elif item == {'event': 'done'} and state == 'segments':
                state = 'done'
            elif state == 'segments' and set(item) == {'start', 'end', 'text'}:
                if (type(item['text']) is not str or
                        any(type(item[k]) not in (int, float) or not math.isfinite(item[k]) for k in ('start', 'end')) or
                        not 0 <= item['start'] < item['end']):
                    raise JobBlocked('invalid_worker_segment')
                emit(item)
            else:
                raise JobBlocked('invalid_worker_protocol')
        self._process(['run', str(self.model), str(Path(private_mp4).absolute()), str(self.threads)],
                      cancel_event, receive, self.timeout)
        if state != 'done':
            raise JobBlocked('worker_missing_completion')
