"""VG7.1 bounded acquisition and synchronous local adapter seam (no UI).

Built-in extraction is deliberately blocked: current ASR strips raw text and may
fetch/fallback models; OCR can fall back to uncancellable in-process work. No
wrapper, setup, cloud client or model is started here. A future hardened adapter
must reuse those wrappers, preserve raw emissions, verify installed model/version
in preflight, enforce its own finite resource/time budget, and stop/reap actual
engine work before returning/raising. Injected adapters are trusted Python code,
not a plugin/untrusted input API; tests use fixtures, NOT accuracy evidence.
No cache reuse/chunk resume. Each call creates a unique tempfile attempt and
snapshot: POSIX mode 0700; Windows inherits parent ACLs, not an owner-only promise.
"""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
from fractions import Fraction

from autodub import guided_script_session as session
from autodub.template_media import probe, duration, tool_path

MAX_SOURCE_BYTES = 256 * 1024 * 1024


class JobBlocked(ValueError):
    pass


class JobCancelled(Exception):
    pass


def _check(cancel):
    if cancel.is_set():
        raise JobCancelled()


def _safe(path):
    path = Path(path).absolute()
    if '..' in path.parts or any(
            p.is_symlink() or (p.exists() and getattr(p.lstat(), 'st_file_attributes', 0)
                               & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400))
            for p in (path, *path.parents)):
        raise JobBlocked('symlink_or_traversal')
    return path


class _ProbeBudget:
    """Same probe parser as Studio, finite diagnostics, cancellation, no threads."""
    def __init__(self, cancel):
        self.cancel = cancel

    def run(self, args):
        _check(self.cancel)
        # MP4 references may only resolve local files; never fetch remote media.
        args = [args[0], '-protocol_whitelist', 'file', *args[1:]]
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=out, stderr=err)
            try:
                deadline = time.monotonic() + 15
                while proc.poll() is None:
                    _check(self.cancel)
                    if time.monotonic() >= deadline:
                        raise TimeoutError('probe_timeout')
                    if max(os.fstat(out.fileno()).st_size, os.fstat(err.fileno()).st_size) > 1048576:
                        raise JobBlocked('probe_output_limit')
                    self.cancel.wait(.025)
                if proc.returncode:
                    raise JobBlocked('probe_failed')
                out.seek(0)
                data = out.read(1048577)
                if len(data) > 1048576:
                    raise JobBlocked('probe_output_limit')
                return data
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=5)


def _windows_signature(fd=None, path=None):
    """Use one Win32 metadata API for both CRT descriptors and paths.

    CRT fstat and path stat can expose different inode/time fields. Path handles
    inspect reparse points themselves and allow deletion so swaps stay visible.
    """
    import ctypes
    from ctypes import wintypes as w
    import msvcrt

    class Info(ctypes.Structure):
        _fields_ = [('attributes', w.DWORD), ('created', w.FILETIME),
                    ('accessed', w.FILETIME), ('written', w.FILETIME),
                    ('volume', w.DWORD), ('size_hi', w.DWORD), ('size_lo', w.DWORD),
                    ('links', w.DWORD), ('index_hi', w.DWORD), ('index_lo', w.DWORD)]

    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID,
                               w.DWORD, w.DWORD, w.HANDLE]
    api.CreateFileW.restype = w.HANDLE
    api.GetFileInformationByHandle.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
    api.GetFileInformationByHandle.restype = w.BOOL
    class BasicInfo(ctypes.Structure):
        _fields_ = [('created', ctypes.c_longlong), ('accessed', ctypes.c_longlong),
                    ('written', ctypes.c_longlong), ('changed', ctypes.c_longlong),
                    ('attributes', w.DWORD)]

    api.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD]
    api.GetFileInformationByHandleEx.restype = w.BOOL
    api.GetFileType.argtypes = [w.HANDLE]
    api.GetFileType.restype = w.DWORD
    api.CloseHandle.argtypes = [w.HANDLE]
    api.CloseHandle.restype = w.BOOL
    handle = (msvcrt.get_osfhandle(fd) if fd is not None else
              api.CreateFileW(str(path), 0x80, 7, None, 3, 0x02200000, None))
    if handle == w.HANDLE(-1).value:
        raise OSError('source_metadata_unavailable')
    try:
        info = Info()
        if not api.GetFileInformationByHandle(handle, ctypes.byref(info)):
            raise OSError('source_metadata_unavailable')
        if api.GetFileType(handle) != 1 or info.attributes & (0x400 | 0x10):
            raise JobBlocked('regular_non_reparse_file_required')
        basic = BasicInfo()
        if not api.GetFileInformationByHandleEx(handle, 0, ctypes.byref(basic), ctypes.sizeof(basic)):
            raise OSError('source_metadata_unavailable')
        return (basic.changed, info.volume, info.index_hi, info.index_lo, info.size_hi, info.size_lo,
                info.written.dwHighDateTime, info.written.dwLowDateTime,
                info.created.dwHighDateTime, info.created.dwLowDateTime)
    finally:
        if fd is None:
            api.CloseHandle(handle)


def _source_signature(*, fd=None, path=None):
    if os.name == 'nt':
        return _windows_signature(fd=fd, path=path)
    value = os.fstat(fd) if fd is not None else path.lstat()
    if not stat.S_ISREG(value.st_mode):
        raise JobBlocked('regular_bounded_file_required')
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns, value.st_ctime_ns)


def _acquire(source, root, cancel, expected_sha256, expected_size):
    source, root = _safe(source), _safe(root)
    if not root.is_dir() or source.suffix.lower() != '.mp4':
        raise JobBlocked('existing_root_and_local_mp4_required')
    before = source.lstat()
    if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_SOURCE_BYTES:
        raise JobBlocked('regular_bounded_file_required')
    original = _source_signature(path=source)
    attempt = Path(tempfile.mkdtemp(prefix='guided-script-', dir=root))
    target = attempt / 'source.mp4'
    digest, size = hashlib.sha256(), 0
    try:
        fd = os.open(source, os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
        with os.fdopen(fd, 'rb') as src, target.open('xb') as dst:
            if _source_signature(fd=src.fileno()) != original:
                raise JobBlocked('source_changed')
            while True:
                _check(cancel)
                block = src.read(1024 * 1024)
                if not block:
                    break
                size += len(block)
                if size > MAX_SOURCE_BYTES:
                    raise JobBlocked('source_size_limit')
                digest.update(block)
                dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
            _safe(root)
            if _source_signature(fd=src.fileno()) != original or _source_signature(path=_safe(source)) != original:
                raise JobBlocked('source_changed')
        sha = digest.hexdigest()
        if (expected_sha256 is not None and sha != expected_sha256) or (expected_size is not None and size != expected_size):
            raise JobBlocked('source_changed')
        info = probe(target, tool_path('ffprobe'), _ProbeBudget(cancel))
        videos = [s for s in info['streams'] if s.get('codec_type') == 'video']
        if len(videos) != 1 or videos[0].get('codec_name') != 'h264' or 'mp4' not in info['format']['format_name'].split(','):
            raise JobBlocked('unsupported_mp4_h264_required')
        video = videos[0]
        fps = float(Fraction(video['avg_frame_rate']))
        seconds = duration(video)
        if not (0 < video['width'] <= 4096 and 0 < video['height'] <= 4096 and 0 < fps <= 120 and seconds <= 86400):
            raise JobBlocked('unsupported_media_limits')
        return attempt, target, {'media_sha256': sha, 'size_bytes': size,
            'duration': seconds, 'local_ref': target.relative_to(root).as_posix(),
            'verification': 'bytes_copied_and_sha256_verified',
            'width': video['width'], 'height': video['height'], 'fps': fps}
    except BaseException:
        target.unlink(missing_ok=True)
        attempt.rmdir()
        raise


def _default_block(settings, kind):
    # Availability methods only inspect local paths; never call setup/model load.
    checks = ('whisper_venv_configured', 'paraformer_configured') if kind == 'transcript' else ('ocr_configured',)
    available = any(getattr(settings, name, lambda: False)() for name in checks)
    if not available:
        return 'engine_missing', kind + ':local_engine_not_installed'
    return 'failed', (kind + ':unsupported_raw_before_strip_or_round_and_model_offline_guarantee'
                      if kind == 'transcript' else
                      'ocr:unsupported_uncancellable_in_process_fallback_and_partial_loss')


def run_local_extraction(source_path, projectroot, settings, cancel_event, *, rights,
                         source_id='local-video', expected_sha256=None, expected_size=None,
                         kinds=('transcript', 'ocr'), adapters=None):
    """Return state/stage/reason/acquisition/session/raw_ref; never claim full VG7.

    Rights are required before ANY source IO. Adapters map kind -> object with
    preflight(settings) -> {engine, model, engine_version, options}; metadata must
    be verified locally by adapter (include model digest in options). run receives
    (private_media_path, settings, cancel_event, emit). emit takes raw dict with
    start/end/text; OCR must supply its own actual interval, never ASR timestamps.
    Adapter run must return only after engine completion; cancellation/errors may
    raise JobCancelled/TimeoutError/MemoryError, retaining prior emissions. The diagnostic JSONL retains even nonfinite invalid timestamps (never loaded
    as a session). Every emission is journaled before validation/caps. No merging, trimming or review.
    No wall-clock thread timeout is used to pretend an engine has been stopped.
    """
    result = dict(state='failed', stage='validating', reason=None, acquisition=None,
                  session=None, raw_ref=None, cache_keys={}, resume_supported=False)
    raw_records, attempt, manifest = [], None, None
    try:
        session._fields(rights, 'status declarer declared_at scope')
        if rights['status'] != 'declared' or any(type(rights[k]) is not str or not rights[k].strip() for k in ('declarer', 'declared_at', 'scope')):
            raise JobBlocked('rights_declaration_required_before_source_io')
        if not kinds or len(set(kinds)) != len(kinds) or any(k not in ('transcript', 'ocr') for k in kinds):
            raise JobBlocked('unsupported_extraction_kind')
        _check(cancel_event)
        attempt, target, manifest = _acquire(source_path, projectroot, cancel_event, expected_sha256, expected_size)
        result['acquisition'] = manifest
        source = {k: manifest[k] for k in ('media_sha256', 'size_bytes', 'duration', 'local_ref')}
        source.update(source_id=source_id, rights=rights, hash_status='caller_supplied_unverified')
        result['session'] = session.create_session(source, [])
        result['stage'] = 'preflight'
        ready = []
        for kind in kinds:
            adapter = (adapters or {}).get(kind)
            if adapter is None:
                result['state'], result['reason'] = _default_block(settings, kind)
                break
            metadata = adapter.preflight(settings)
            # Strict session validator checks identity/options before any work starts.
            session._sha(metadata['options']['model_sha256'])
            session.cache_key(manifest['media_sha256'], **metadata)
            ready.append((kind, adapter, metadata))
        else:
            result['stage'] = 'extracting'
            journal = attempt / 'raw.jsonl'
            result['raw_ref'] = journal.relative_to(Path(projectroot).absolute()).as_posix()
            with journal.open('x', encoding='utf-8') as stream:
                for kind, adapter, metadata in ready:
                    _check(cancel_event)
                    def emit(item):
                        stream.write(json.dumps({'type': kind, 'raw': item}, ensure_ascii=False, allow_nan=True) + '\n')
                        stream.flush()
                        os.fsync(stream.fileno())
                        options = dict(metadata['options'])
                        start, end, quality = item['start'], item['end'], 'unreviewed'
                        # Keep the exact emission in raw.jsonl; the bounded session
                        # interval is an explicit projection, never an accurate timestamp claim.
                        if (type(end) in (int, float) and type(start) in (int, float)
                                and 0 <= start < manifest['duration'] < end
                                and end - manifest['duration'] <= 0.5):
                            options['timestamp_projection'] = {
                                'policy': 'intersect-source-end-v1',
                                'engine_start': start, 'engine_end': end,
                                'projected_end': manifest['duration']}
                            end, quality = manifest['duration'], 'noisy'
                        raw = dict(record_id=f'{kind}-{len(raw_records)}', source_sha256=manifest['media_sha256'],
                                   type=kind, start=start, end=end, original_text=item['text'],
                                   quality=quality, **{k: v for k, v in metadata.items() if k != 'options'},
                                   options=options, options_hash=session._hash(options))
                        candidate = session.create_session(source, raw_records + [raw])
                        raw_records.append(raw)
                        result['session'] = candidate
                    adapter.run(target, settings, cancel_event, emit)
                    _check(cancel_event)
                    result['cache_keys'][kind] = session.cache_key(manifest['media_sha256'], **metadata)
            result.update(state='extracted', stage='completed')
    except JobBlocked as exc:
        # Injected adapters can raise this class too; never expose their text.
        reason = str(exc)
        safe_reasons = {
            'symlink_or_traversal', 'probe_output_limit', 'probe_failed',
            'regular_non_reparse_file_required', 'regular_bounded_file_required',
            'existing_root_and_local_mp4_required', 'source_changed', 'source_size_limit',
            'unsupported_mp4_h264_required', 'unsupported_media_limits',
            'rights_declaration_required_before_source_io', 'unsupported_extraction_kind'}
        result.update(state='failed', reason=reason if reason in safe_reasons else 'local_job_blocked')
    except JobCancelled:
        result.update(state='cancelled', reason='engine_or_source_cancelled')
    except (TimeoutError, subprocess.TimeoutExpired):
        result.update(state='timed_out', reason='finite_stage_timeout')
    except (MemoryError, OSError):
        result.update(state='resource_failed', reason='local_resource_or_tool_failure')
    except Exception as exc:
        # No engine exception strings: they can contain source text/credentials.
        result.update(state='failed', reason='invalid_input_or_adapter_output:' + type(exc).__name__)
    if attempt is not None:
        result['partial'] = bool(raw_records) and result['state'] != 'extracted'
        # Unique private attempt; atomic snapshot, no overwrite of user files.
        payload = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
        with (attempt / 'result.tmp').open('xb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(attempt / 'result.tmp', attempt / 'result.json')
    return result
