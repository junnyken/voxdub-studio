"""Bounded JSON-lines subprocess transport, including Windows anonymous pipes."""
import json
import os
import queue
import select
import subprocess
import threading
import time

from autodub.guided_script_jobs import JobBlocked, JobCancelled


def _available(fd):
    """Wait-free Windows pipe probe; POSIX readiness is polled separately."""
    import ctypes
    import msvcrt
    from ctypes import wintypes
    peek = ctypes.WinDLL('kernel32', use_last_error=True).PeekNamedPipe
    peek.argtypes = (wintypes.HANDLE, wintypes.LPVOID, wintypes.DWORD,
                     wintypes.LPVOID, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID)
    peek.restype = wintypes.BOOL
    count = wintypes.DWORD()
    if not peek(msvcrt.get_osfhandle(fd), None, 0, None, ctypes.byref(count), None):
        error = ctypes.get_last_error()
        if error in (109, 232):  # broken/disconnected pipe
            return -1
        raise ctypes.WinError(error)
    return count.value


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate_protocol_key')
        result[key] = value
    return result


def _nonfinite(_):
    raise ValueError('nonfinite_json')


def run_json_worker(command, *, env, cancel, receive, timeout_s, idle_s,
                    on_stderr=None, max_output=16 * 1024**2,
                    max_line=262144, stderr_limit=8192,
                    timeout_message='worker_timeout'):
    """Receive strict UTF-8 JSON lines; return bounded stderr bytes.

    `receive(item)` validates protocol state and must return promptly. Only its
    successful completion resets idle time. `on_stderr(tail)` runs once, also on
    failure. No shell or text-mode locale decoding is used. Reader threads only
    read ready bytes and poll stop every 25ms, including when the queue is full.
    """
    if cancel is not None and cancel.is_set():
        raise JobCancelled()
    proc = subprocess.Popen(command, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            env=env, bufsize=0)
    stop = threading.Event()
    chunks = queue.Queue(maxsize=8)
    tail = bytearray()
    errors = []
    eof = [threading.Event(), threading.Event()]

    def reader(stream, index):
        try:
            fd = stream.fileno()
            while not stop.is_set():
                if os.name == 'nt':
                    available = _available(fd)
                    if available < 0:
                        break
                    if not available:
                        stop.wait(.025)
                        continue
                    size = min(available, 65536)
                else:
                    if not select.select([fd], [], [], .025)[0]:
                        continue
                    size = 65536
                data = os.read(fd, size)
                if not data:
                    break
                if index == 1:
                    tail.extend(data)
                    del tail[:-stderr_limit]
                else:
                    while not stop.is_set():
                        try:
                            chunks.put(data, timeout=.025)
                            break
                        except queue.Full:
                            pass
        except Exception as exc:
            errors.append(exc)
        finally:
            eof[index].set()

    readers = [threading.Thread(target=reader, args=(stream, i),
                                name=f'guided-worker-{proc.pid}-{i}')
               for i, stream in enumerate((proc.stdout, proc.stderr))]
    started = []
    start = progress = time.monotonic()
    pending = bytearray()
    output_bytes = 0
    try:
        for thread in readers:
            thread.start()
            started.append(thread)
        while True:
            if cancel is not None and cancel.is_set():
                raise JobCancelled()
            now = time.monotonic()
            if now - start > timeout_s or now - progress > idle_s:
                raise TimeoutError(timeout_message)
            if errors:
                raise JobBlocked('worker_pipe_read_failed') from errors[0]
            try:
                data = chunks.get(timeout=.025)
            except queue.Empty:
                if all(event.is_set() for event in eof) and proc.poll() is not None:
                    break
                continue
            output_bytes += len(data)
            if output_bytes > max_output:
                raise JobBlocked('worker_output_limit')
            pending.extend(data)
            while True:
                newline = pending.find(b'\n')
                if newline < 0:
                    if len(pending) > max_line:
                        raise JobBlocked('worker_output_limit')
                    break
                if newline > max_line:
                    raise JobBlocked('worker_output_limit')
                line = bytes(pending[:newline])
                del pending[:newline + 1]
                item = json.loads(line.decode('utf-8'), object_pairs_hook=_unique,
                                  parse_constant=_nonfinite)
                receive(item)
                progress = time.monotonic()
                # Check budgets even within a chunk containing many records.
                if cancel is not None and cancel.is_set():
                    raise JobCancelled()
                if progress - start > timeout_s:
                    raise TimeoutError(timeout_message)
        if pending or proc.returncode != 0:
            raise JobBlocked('worker_failed_or_truncated')
    finally:
        stop.set()
        try:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=5)
        finally:
            for thread in started:
                thread.join(timeout=1)
            proc.stdout.close()
            proc.stderr.close()
            if on_stderr is not None:
                on_stderr(bytes(tail))
        if any(thread.is_alive() for thread in started):
            raise RuntimeError('worker_reader_cleanup_failed')
    return bytes(tail)
