"""Real local subprocess stdio tests; native Windows coverage requires Windows."""
import os
import subprocess
import sys
import threading
import time

import pytest

from autodub.guided_script_jobs import JobBlocked, JobCancelled
from autodub.guided_worker_transport import run_json_worker


def run(body, **options):
    return run_json_worker([sys.executable, '-u', '-c', body], env=os.environ.copy(),
                           cancel=options.pop('cancel', None),
                           receive=options.pop('receive', lambda _: None),
                           timeout_s=options.pop('timeout_s', 2),
                           idle_s=options.pop('idle_s', 1), **options)


@pytest.fixture(autouse=True)
def no_leaked_readers(monkeypatch):
    original = subprocess.Popen
    processes = []
    def launch(*args, **kwargs):
        proc = original(*args, **kwargs)
        processes.append(proc)
        return proc
    monkeypatch.setattr(subprocess, 'Popen', launch)
    yield
    assert processes and all(p.poll() is not None for p in processes)
    assert not any(t.name.startswith('guided-worker-') for t in threading.enumerate())


def test_split_utf8_and_partial_lines():
    items = []
    run("import os,time\n"
        "data='{\"text\":\"世界\"}\\n'.encode('utf-8')\n"
        "for byte in data:\n os.write(1,bytes([byte])); time.sleep(.002)",
        receive=items.append)
    assert items == [{'text': '世界'}]


@pytest.mark.parametrize('body', [
    "print('{}',end='')", "print('{',end='')", "import sys; sys.exit(3)",
])
def test_truncated_or_nonzero(body):
    with pytest.raises(JobBlocked, match='failed_or_truncated'):
        run(body)


@pytest.mark.parametrize('line', ['{"x":1,"x":2}', '{"x":NaN}', '{"x":Infinity}'])
def test_strict_json(line):
    with pytest.raises(ValueError):
        run('print(' + repr(line) + ')')


def test_big_stderr_and_stdout_flood_limit():
    assert run("import os; os.write(2,b'x'*1000000); print('{}')") == b'x'*8192
    with pytest.raises(JobBlocked, match='output_limit'):
        run("import os\nwhile True: os.write(1,b'x'*65536)", max_line=1024)


@pytest.mark.parametrize('body', [
    'import time; time.sleep(10)',
    "import os\nwhile True: os.write(2,b'x'*65536)",
    "import os,time\nwhile True: os.write(1,b' '); time.sleep(.01)",
])
def test_idle_timeout_not_extended_by_noise(body):
    started = time.monotonic()
    with pytest.raises(TimeoutError):
        run(body, idle_s=.15)
    assert time.monotonic() - started < 2


def test_total_timeout():
    with pytest.raises(TimeoutError):
        run("import time\nwhile True: print('{}'); time.sleep(.01)",
            timeout_s=.2, idle_s=1)


def test_cancellation_under_flood():
    cancel = threading.Event()
    timer = threading.Timer(.15, cancel.set)
    timer.start()
    try:
        with pytest.raises(JobCancelled):
            run("import os\nwhile True: os.write(1,b'{}\\n'*1000)",
                cancel=cancel, max_output=128*1024**2)
    finally:
        timer.join()


def test_receive_failure_cleans_full_queue():
    def fail(_):
        time.sleep(.1)
        raise ValueError('consumer_failed')
    with pytest.raises(ValueError, match='consumer_failed'):
        run("import os\nwhile True: os.write(1,b'{}\\n'*20000)", receive=fail)


def test_invalid_utf8_rejected():
    with pytest.raises(UnicodeDecodeError):
        run(r"import os; os.write(1,b'\xff\n')")


def test_total_output_limit_with_valid_lines():
    with pytest.raises(JobBlocked, match='output_limit'):
        run("import os\nwhile True: os.write(1,b'{}\\n'*1000)", max_output=10000)
