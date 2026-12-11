"""Opt-in, one-line local timing observation; never approval or speech quality.

Caller owns current parents and any GUI job lifecycle. Temporary WAV is removed
on every outcome. Local worker has no retries, one CPU thread, offline HF cache,
and a single wall-clock timeout (including its existing warm-up render).
"""
import hashlib
import copy
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import wave
import time
import signal

from .guided_script_flow_draft import validate_flow_draft
from .media.audio import wav_duration_s

MAX_WAV_BYTES = 16 * 1024 * 1024


def fit_request(draft, preview, session, attachment, brief, *, intent, line_id,
                voice, style='tu_nhien', fill_content=False):
    fresh = validate_flow_draft(draft, preview, session, attachment, brief,
                               intent=intent, fill_content=fill_content)
    lines = [line for line in fresh['lines'] if line['line_id'] == line_id]
    if len(lines) != 1:
        raise ValueError('unknown stable line ID')
    line = lines[0]
    if not line['text'].strip() or len(line['text']) > 300:
        raise ValueError('nonempty text of at most 300 characters required')
    budget = line['duration_s']
    if type(budget) not in (int, float) or not math.isfinite(budget) or not 0 < budget <= 60:
        raise ValueError('finite positive slot budget at most 60 seconds required')
    if not isinstance(voice, str) or not voice.strip():
        raise ValueError('explicit local voice required')
    if style not in ('tu_nhien', 'tin_tuc', 'doc_truyen'):
        raise ValueError('unsupported local style')
    return dict(schema='flow-draft-tts-fit-request-v1', draft_hash=fresh['draft_hash'],
                line_id=line_id, text_sha256=hashlib.sha256(line['text'].encode()).hexdigest(),
                budget_s=budget, budget_source='current_working_draft_line.duration_s',
                engine='vieneu_local_worker_onnx', voice=voice,
                config=dict(style=style, intra_threads=1, workers=1, time_stretch=False))


def measure_owned_wav(request, path, *, error=None):
    """Read owned PCM output only. Header duration is checked against payload.

    A duration fitting a slot does not establish audible speech, naturalness,
    semantic fidelity or absence of silence. Never accept a partial failed run.
    """
    result = dict(schema='flow-draft-tts-fit-v1', request=copy.deepcopy(request),
                  status='not_evaluated', duration_s=None, overrun_s=None,
                  wav_sha256=None, error=error,
                  caveat='duration_only_includes_silence_no_speech_or_quality_certification')
    if error is not None:
        return result
    try:
        path = Path(path)
        if not path.is_file() or path.stat().st_size > MAX_WAV_BYTES:
            raise ValueError('missing_or_oversize_wav')
        duration = wav_duration_s(str(path))
        if duration is None or not math.isfinite(duration) or duration <= 0:
            raise ValueError('unknown_or_empty_wav_duration')
        with wave.open(str(path), 'rb') as stream:
            if stream.getcomptype() != 'NONE':
                raise ValueError('uncompressed_pcm_required')
            expected = stream.getnframes() * stream.getnchannels() * stream.getsampwidth()
            size = 0
            while chunk := stream.readframes(65536):
                size += len(chunk)
            if size != expected:
                raise ValueError('partial_wav_payload')
        budget = request['budget_s']
        if type(budget) not in (int, float) or not math.isfinite(budget) or budget <= 0:
            raise ValueError('invalid_budget')
        result.update(status='measured_fit' if duration <= budget else 'measured_overrun',
                      duration_s=duration, overrun_s=max(0.0, duration - budget),
                      wav_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    except (OSError, ValueError, wave.Error, EOFError) as exc:
        result['error'] = str(exc)[:200]
    return result


def require_current_fit(report, request):
    """Consistency only; hashes are not authenticity or approval."""
    if report.get('request') != request:
        raise ValueError('stale_tts_fit')
    return report



def _cancelable_run(cmd, *, input, timeout, cancel_event, **kwargs):
    """Owned process group; reap and close pipes before temporary WAV removal."""
    started = time.monotonic()
    if cancel_event.is_set():
        raise ValueError('local_synthesis_cancelled')
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE,
        start_new_session=os.name != 'nt',
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == 'nt' else 0,
        **kwargs)
    try:
        first = True
        while True:
            if cancel_event.is_set():
                raise ValueError('local_synthesis_cancelled')
            remaining = timeout - (time.monotonic() - started)
            if remaining <= 0:
                raise subprocess.TimeoutExpired(cmd, timeout)
            try:
                stdout, stderr = process.communicate(input=input if first else None,
                                                      timeout=min(.1, remaining))
                return subprocess.CompletedProcess(cmd, process.returncode, stdout, stderr)
            except subprocess.TimeoutExpired:
                first = False
    finally:
        # Also remove descendants after a parent has exited.
        if os.name != 'nt':
            try:
                os.killpg(process.pid, signal.SIGTERM)
                # Give a cooperative parent time to reap its own children.
                try:
                    process.wait(timeout=.3)
                except subprocess.TimeoutExpired:
                    pass
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        elif process.poll() is None:
            try:
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
            except (OSError, subprocess.TimeoutExpired):
                pass  # Still kill/reap the owned direct process below.
        if process.poll() is None:
            process.kill()
        process.communicate()
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe is not None:
                pipe.close()


def probe_local_draft(draft, preview, session, attachment, brief, *, intent,
                      line_id, voice, root, style='tu_nhien', fill_content=False,
                      timeout_s=80, cancel_event=None):
    """One actual existing worker invocation, local assets only; no fallback.

    root is explicit application installation, never inferred sibling installs.
    The worker normalizes neither text nor timing here; input is exact draft text.
    """
    request = fit_request(draft, preview, session, attachment, brief, intent=intent,
                          line_id=line_id, voice=voice, style=style, fill_content=fill_content)
    if type(timeout_s) not in (int, float) or not math.isfinite(timeout_s) or not 0 < timeout_s <= 90:
        raise ValueError('timeout must be finite, positive and at most 90 seconds')
    root = Path(root).resolve()
    model = root / 'models/vieneu'
    python = root / '.venv-vieneu' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    runtime = dict(model_dir=str(model), python=str(python), timeout_s=timeout_s,
                   offline=True, custom_voices=False)
    def measure(path, error=None):
        result = measure_owned_wav(request, path, error=error)
        result['runtime'] = copy.deepcopy(runtime)
        return result
    with tempfile.TemporaryDirectory(prefix='voidmix-tts-fit-') as directory:
        wav = Path(directory) / 'probe.wav'
        try:
            if not python.is_file() or not (model / 'installed_ok.json').is_file():
                raise ValueError('local_vieneu_not_installed')
            catalog = json.loads((model / 'voices.json').read_text(encoding='utf-8'))
            if voice not in [v['name'] for v in catalog]:
                raise ValueError('voice_not_in_installed_local_catalog')
            from .utils import bundled_file
            worker = Path(bundled_file('autodub', 'speech', 'tts', 'vieneu_worker.py'))
            runtime.update(worker_sha256=hashlib.sha256(worker.read_bytes()).hexdigest(),
                           install_marker_sha256=hashlib.sha256(
                               (model / 'installed_ok.json').read_bytes()).hexdigest(),
                           catalog_sha256=hashlib.sha256(
                               (model / 'voices.json').read_bytes()).hexdigest())
            cmd = [str(python), str(worker), '--voice', voice, '--style', style,
                   '--model-dir', str(model), '--intra-threads', '1']
            env = os.environ.copy()
            env.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_DATASETS_OFFLINE='1',
                       OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
            text = next(line['text'] for line in draft['lines'] if line['line_id'] == line_id)
            # subprocess.run kills AND waits on timeout; stdin EOF closes normal worker.
            runner = subprocess.run if cancel_event is None else _cancelable_run
            extra = {} if cancel_event is None else dict(cancel_event=cancel_event)
            completed = runner(cmd, **extra, input=json.dumps(dict(text=text, out=str(wav))) + '\n',
                                       text=True, encoding='utf-8', errors='replace',
                                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                       env=env, timeout=timeout_s)
            responses = [json.loads(line) for line in completed.stdout.splitlines()
                         if line.lstrip().startswith('{')]
            ready = next((r for r in responses if r.get('ready') is True), None)
            rendered = next((r for r in responses if r.get('ok') is True), None)
            if completed.returncode or ready is None or rendered is None:
                # Do not leak arbitrary stderr; keep actionable bounded protocol diagnostics.
                errors = [str(r['error'])[:200] for r in responses if 'error' in r]
                raise ValueError('local_synthesis_failed: ' + ('; '.join(errors) or 'worker_protocol_or_exit'))
            return measure(wav)
        except subprocess.TimeoutExpired:
            return measure(wav, error='local_synthesis_timeout')
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return measure(wav, error=str(exc)[:300])
