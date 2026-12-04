"""Adapter contract tests. Optional real English smoke is not accuracy evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from autodub import guided_script_ocr as ocr
from autodub.guided_script_jobs import JobBlocked, JobCancelled
from autodub.guided_worker_transport import run_json_worker


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    obj = ocr.GuidedOCRAdapter(python=sys.executable, max_frames=2)
    obj._inventory = {'fixture': True}
    monkeypatch.setattr(ocr, 'probe', lambda *a: {'streams': [
        {'codec_type': 'video', 'duration': '3'}]})
    monkeypatch.setattr(ocr, 'duration', lambda s: 3.0)
    monkeypatch.setattr(ocr, 'tool_path', lambda name: name)
    monkeypatch.setattr(obj, '_frame', lambda media, path, t, cancel, deadline: t + .04)
    media = tmp_path / 'source.mp4'
    media.write_bytes(b'fixture-not-real-media')
    return obj, media


def stream(monkeypatch, events, error=None):
    def run(command, **kwargs):
        for event in events:
            kwargs['receive'](event)
        if error:
            raise error
    monkeypatch.setattr(ocr, 'run_json_worker', run)


READY = {'event': 'ready'}
RECORD = dict(event='record', frame=0, text='  HELLO  ',
              bbox=[[0, 0], [100, 0], [100, 30], [0, 30]], confidence=.75)


def test_raw_and_empty_observations(adapter, monkeypatch):
    obj, media = adapter
    stream(monkeypatch, [READY, RECORD, RECORD, dict(event='frame', frame=0, count=2),
                         dict(event='frame', frame=1, count=0), {'event': 'done'}])
    rows = []
    report = obj.run(media, None, threading.Event(), rows.append)
    assert [r['text'] for r in rows] == ['  HELLO  ', '  HELLO  ', '']
    assert rows[0]['bbox'] == RECORD['bbox']
    assert rows[0]['sampled_at'] == .04
    assert rows[-1]['observation'] == 'empty_frame'
    assert all(0 <= r['start'] < r['end'] <= 3 for r in rows)
    assert report['coverage'] == 'sampled_frames_only'
    assert [f['timestamp'] for f in report['frames']] == [.04, 2.04]


@pytest.mark.parametrize('error', [JobBlocked('failed'), TimeoutError(), JobCancelled()])
def test_partial_emission_survives(adapter, monkeypatch, error):
    obj, media = adapter
    stream(monkeypatch, [READY, RECORD], error)
    rows = []
    with pytest.raises(type(error)):
        obj.run(media, None, threading.Event(), rows.append)
    assert rows[0]['text'] == '  HELLO  '


@pytest.mark.parametrize('events', [[], [RECORD], [READY, {'event': 'done'}],
    [READY, dict(RECORD, confidence=float('nan'))],
    [READY, dict(RECORD, bbox=[[0, 0]])], [READY, READY],
    [READY, dict(event='frame', frame=0, count=1)]])
def test_protocol_rejected(adapter, monkeypatch, events):
    obj, media = adapter
    stream(monkeypatch, events)
    with pytest.raises(JobBlocked):
        obj.run(media, None, threading.Event(), lambda r: None)


def test_cancel_before_launch(adapter, monkeypatch):
    obj, media = adapter
    cancel = threading.Event()
    cancel.set()
    monkeypatch.setattr(ocr, 'run_json_worker', lambda *a, **k: pytest.fail('launched'))
    with pytest.raises(JobCancelled):
        obj.run(media, None, cancel, lambda r: None)


@pytest.mark.parametrize('mode', ['cancel', 'idle', 'total'])
def test_actual_child_killed_reaped(tmp_path, mode):
    # The child emits once then simulates native inference that never completes.
    pidfile = tmp_path / 'pid'
    code = ("import os,time,pathlib; pathlib.Path(" + repr(str(pidfile)) +
            ").write_text(str(os.getpid())); print('{}',flush=True); time.sleep(60)")
    cancel = threading.Event()
    received = []
    def receive(item):
        received.append(item)
        if mode == 'cancel':
            cancel.set()
    with pytest.raises(JobCancelled if mode == 'cancel' else TimeoutError):
        run_json_worker([sys.executable, '-c', code], env=os.environ.copy(),
                        cancel=cancel, receive=receive, timeout_s=.6,
                        idle_s=.15 if mode == 'idle' else 2)
    assert received == [{}]
    if os.name == 'posix':
        pid = int(pidfile.read_text())
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)
        with pytest.raises(ChildProcessError):
            os.waitpid(pid, os.WNOHANG)


def test_ffmpeg_cancel_kills_and_reaps(adapter, monkeypatch):
    obj, media = adapter
    cancel = threading.Event()
    process = SimpleNamespace(returncode=None, killed=False, reaped=False)
    def poll():
        cancel.set()
        return None
    def kill():
        process.killed = True
    def wait(timeout):
        process.reaped = True
    process.poll, process.kill, process.wait = poll, kill, wait
    monkeypatch.setattr(ocr.subprocess, 'Popen', lambda *a, **k: process)
    with pytest.raises(JobCancelled):
        ocr.GuidedOCRAdapter._frame(obj, media, media.parent / 'frame.png', 0,
                                    cancel, time.monotonic() + 10)
    assert process.killed and process.reaped


def test_preflight_inventory_and_model_directory(monkeypatch, tmp_path):
    files = {k: dict(path=str(tmp_path / (k + '.onnx')), size=1, sha256='a' * 64)
             for k in ('det', 'cls', 'rec')}
    inv = dict(files=files, versions={'rapidocr-onnxruntime': '1.4.4'}, python='3.12')
    stream(monkeypatch, [inv])
    obj = ocr.GuidedOCRAdapter(sys.executable, tmp_path)
    metadata = obj.preflight(None)
    assert len(metadata['options']['model_sha256']) == 64
    assert metadata['options']['timestamp_semantics'] == 'sampled_window'
    assert obj._inventory == inv
    with pytest.raises(JobBlocked):
        ocr.GuidedOCRAdapter(sys.executable, tmp_path / 'wrong').preflight(None)


@pytest.mark.skipif(os.environ.get('GUIDED_OCR_REAL_SMOKE') != '1',
                    reason='opt-in installed local OCR + ffmpeg smoke')
def test_real_generated_english_mp4(tmp_path):
    # Generate with the OCR interpreter's existing Pillow; no dependencies/setup.
    python = Path(__file__).resolve().parents[1] / '.venv-ocr' / 'bin' / 'python'
    if not python.exists():
        pytest.skip('local .venv-ocr absent')
    image = tmp_path / 'english.png'
    code = """from PIL import Image,ImageDraw,ImageFont
import sys
im=Image.new('RGB',(640,240),'white')
font=ImageFont.truetype(sys.argv[2],64)
ImageDraw.Draw(im).text((40,70),'HELLO WORLD',font=font,fill='black')
im.save(sys.argv[1])
"""
    font_path = Path(__file__).resolve().parents[1] / 'fonts' / 'BarlowCondensed-Regular.ttf'
    subprocess.run([str(python), '-I', '-c', code, str(image), str(font_path)], check=True, timeout=10)
    media = tmp_path / 'english.mp4'
    subprocess.run([ocr.tool_path('ffmpeg'), '-nostdin', '-loglevel', 'error',
                    '-loop', '1', '-i', str(image), '-t', '1', '-r', '5',
                    '-c:v', 'libx264', '-threads', '2', '-pix_fmt', 'yuv420p', str(media)],
                   check=True, timeout=20)
    obj = ocr.GuidedOCRAdapter(str(python), max_frames=1)
    metadata = obj.preflight(None)
    rows = []
    report = obj.run(media, None, threading.Event(), rows.append)
    assert 'HELLO' in ' '.join(r['text'] for r in rows).upper()
    assert report['frames'][0]['timestamp'] == 0
    assert rows[0]['bbox'] and metadata['options']['inventory']['files']['rec']['sha256']


@pytest.mark.parametrize('mode', ['error', 'cancel', 'timeout'])
def test_fake_inference_partial_cleanup(adapter, monkeypatch, mode, tmp_path):
    obj, media = adapter
    pidfile = tmp_path / 'inference.pid'
    cancel = threading.Event()
    events = json.dumps(READY) + '\n' + json.dumps(RECORD) + '\n'
    code = ('import os,sys,time,pathlib; pathlib.Path(' + repr(str(pidfile)) +
            ').write_text(str(os.getpid())); sys.stdout.write(' + repr(events) +
            '); sys.stdout.flush(); ' + ('sys.exit(3)' if mode == 'error' else 'time.sleep(60)'))
    monkeypatch.setattr(obj, '_command', lambda settings: [sys.executable, '-c', code])
    obj.timeout_s, obj.idle_s = 2, .3
    rows = []
    def emit(row):
        rows.append(row)
        if mode == 'cancel':
            cancel.set()
    expected = {'error': JobBlocked, 'cancel': JobCancelled, 'timeout': TimeoutError}[mode]
    with pytest.raises(expected):
        obj.run(media, None, cancel, emit)
    assert rows[0]['text'] == RECORD['text']
    if os.name == 'posix':
        with pytest.raises(ProcessLookupError):
            os.kill(int(pidfile.read_text()), 0)


def test_ffmpeg_timeout_reaps(adapter, monkeypatch):
    obj, media = adapter
    process = SimpleNamespace(returncode=None, killed=False, reaped=False)
    process.poll = lambda: None
    process.kill = lambda: setattr(process, 'killed', True)
    process.wait = lambda timeout: setattr(process, 'reaped', True)
    monkeypatch.setattr(ocr.subprocess, 'Popen', lambda *a, **k: process)
    with pytest.raises(TimeoutError):
        ocr.GuidedOCRAdapter._frame(obj, media, media.parent / 'frame.png', 0,
                                    threading.Event(), time.monotonic() - 1)
    assert process.killed and process.reaped
