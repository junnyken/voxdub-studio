"""Startup/stdio regressions; no engine imports or external calls."""
import io
import json
import queue
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from autodub.config import Settings
from autodub.speech.tts import vieneu_vi


class Stream:
    def __init__(self, lines=()):
        self.lines = queue.Queue()
        for line in lines:
            self.lines.put(line)

    def __iter__(self):
        while True:
            line = self.lines.get()
            if line is None:
                return
            yield line

    def close(self):
        self.lines.put(None)


class Process:
    def __init__(self, ready):
        self.stdout = Stream([json.dumps(ready)])
        self.stderr = io.StringIO('warm-up inference diagnostics\n')
        self.sent = threading.Event()
        self.stdin = self
        self.returncode = None

    def poll(self):
        return self.returncode

    def write(self, line):
        assert json.loads(line)['text']
        self.sent.set()
        self.stdout.lines.put('{"ok": true, "duration": 1.23}')

    def flush(self):
        pass

    def close(self):
        self.returncode = 0
        self.stdout.close()

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        self.close()


@pytest.fixture
def synth(monkeypatch):
    settings = Settings()
    monkeypatch.setattr(settings, 'vieneu_configured', lambda: True)
    value = vieneu_vi.VieNeuSynthesizer(settings, 'Minh Đức')
    yield value
    value.close()


def test_render_waits_for_async_warmup_handshake(monkeypatch, synth, tmp_path):
    proc = Process({'ready': True, 'backend': 'onnx', 'voice': 'Minh Đức'})
    monkeypatch.setattr(vieneu_vi.subprocess, 'Popen', lambda *a, **k: proc)
    worker = synth._workers[0]
    handshake = threading.Event()
    release = threading.Event()
    entered = threading.Event()
    original_read = worker._read_response
    original_ensure = worker.ensure

    def read(timeout):
        if timeout == vieneu_vi.STARTUP_TIMEOUT:
            handshake.set()
            assert release.wait(3)
        return original_read(timeout)

    def ensure():
        if threading.current_thread().name.startswith('render'):
            entered.set()
        return original_ensure()

    monkeypatch.setattr(worker, '_read_response', read)
    monkeypatch.setattr(worker, 'ensure', ensure)
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='render') as pool:
        synth.warm_up_async()
        assert handshake.wait(3)
        future = pool.submit(synth.synthesize, 'Xin chào.', str(tmp_path / 'out.wav'))
        try:
            assert entered.wait(3)
            assert not proc.sent.wait(.15), 'render sent before ready was consumed'
        finally:
            release.set()
        assert future.result(timeout=3).actual_duration == 1.23


@pytest.mark.parametrize('message', [
    {'ready': False, 'error': 'warmup failed'},
    {'ok': True, 'duration': 1.23},
])
def test_failed_handshake_is_closed_and_can_retry(monkeypatch, synth, message):
    failed = Process(message)
    good = Process({'ready': True, 'backend': 'onnx', 'voice': 'Minh Đức'})
    processes = iter([failed, good])
    monkeypatch.setattr(vieneu_vi.subprocess, 'Popen', lambda *a, **k: next(processes))
    worker = synth._workers[0]
    with pytest.raises(RuntimeError, match='failed to start'):
        worker.ensure()
    assert failed.poll() is not None
    worker.ensure()
    assert worker.render('Xin chào', 'out.wav') == 1.23


def test_timeout_and_closed_stream(synth):
    worker = synth._workers[0]
    proc = Process({'ready': True})
    worker._proc = proc
    with pytest.raises(RuntimeError, match='timed out'):
        worker._read_response(.001)
    assert proc.poll() is not None
    worker._resp_queue.put(None)
    with pytest.raises(RuntimeError, match='stream closed'):
        worker._read_response(.01)


def test_old_stdout_reader_keeps_its_own_queue(synth):
    worker = synth._workers[0]
    old_queue = worker._resp_queue
    stream = Stream(['{"ready": true}', None])
    # A reader started for a prior process must never poison a new queue.
    worker._resp_queue = queue.Queue()
    worker._pump_stdout(stream, old_queue)
    assert json.loads(old_queue.get_nowait()) == {'ready': True}
    assert old_queue.get_nowait() is None
    assert worker._resp_queue.empty()


def test_render_error_is_not_a_ready_message(monkeypatch, synth):
    proc = Process({'ready': True, 'backend': 'onnx', 'voice': 'Minh Đức'})
    monkeypatch.setattr(vieneu_vi.subprocess, 'Popen', lambda *a, **k: proc)
    worker = synth._workers[0]
    worker.ensure()
    proc.write = lambda line: proc.stdout.lines.put('{"ok": false, "error": "inference failed"}')
    with pytest.raises(RuntimeError, match='inference failed'):
        worker.render('Xin chào', 'out.wav')
    assert worker._proc is proc


def test_local_catalog_registration_and_legacy_collision_identity(monkeypatch, tmp_path):
    from autodub.languages import get_target
    from autodub.speech import tts
    from autodub.speech.tts import voices, capcut_catalog

    settings = Settings(vieneu_model_dir=str(tmp_path))
    target = get_target('vi')
    # Installed engine presets alone are deliberately not the app catalog.
    assert voices.resolve(settings, 'Minh Đức', target) != 'Minh Đức'
    api_name = next(iter(capcut_catalog.names(target.code)))
    (tmp_path / 'custom_voices.json').write_text(json.dumps({'presets': {
        'Minh Đức': {'source': 'custom'},
        api_name: {'source': 'custom'},
    }}))
    voices.invalidate_catalog_cache()
    assert voices.resolve(settings, 'Minh Đức', target) == 'Minh Đức'
    assert voices.synthesis_identity(settings, 'Minh Đức', target) == (target.code, 'vieneu', 'Minh Đức')
    # Keep existing API routing for colliding names; do not silently migrate
    # someone's CapCut selection to a local custom voice.
    assert voices.is_capcut_voice(api_name, target.code)
    assert voices.synthesis_identity(settings, api_name, target)[1] == 'capcut'
    made = []
    def factory(*args):
        obj = object()
        made.append(obj)
        return obj
    monkeypatch.setattr(tts, 'get_synthesizer', factory)
    cache = tts.SynthCache()
    local = cache.get(target, settings, 'Minh Đức')
    assert cache.get(target, settings, 'Minh Đức') is local
    assert cache.get(target, settings, api_name) is not local
    assert len(made) == 2
    cache.close()
