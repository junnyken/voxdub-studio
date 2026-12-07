"""Bounded local chunk declarations, NOT an extraction runner or authenticity proof.

No overlap: cutting context can change ASR; chunk output is not equivalent to a
whole-source run. Caller must actually segment immutable acquired media, verify
its digest and adapter preflight, and save only after adapter completion/reaping.
Checksums detect corruption, not malicious re-signing. No media/path is read from
cached provenance. Import session snapshots with session.load_session (which
clears active confirmations); this module accepts only raw unreviewed records.
"""
import copy
import json
import math
import ntpath
import os
from pathlib import Path
import stat
import secrets

from autodub import guided_script_session as s

SCHEMA = 'guided-script-chunks-v1'
METHOD = 'source-interval-no-overlap-context-loss-v1'
MAX_CHUNKS = 1000


def compile_chunks(duration, chunk_seconds=30):
    """Return actual [start,end] source intervals, no overlap, at most 1000."""
    s._number(duration, 86400)
    s._number(chunk_seconds, 86400)
    if not duration or not chunk_seconds or math.ceil(duration / chunk_seconds) > MAX_CHUNKS:
        raise ValueError('positive bounded chunk plan required')
    return [[i * chunk_seconds, min((i + 1) * chunk_seconds, duration)]
            for i in range(math.ceil(duration / chunk_seconds))]


def chunk_key(source_sha256, *, duration, interval, kind, engine, model,
              engine_version, options, sampling, clock, offset):
    """Exact adapter options + sampling + model digest + schema + clock binding.

    clock='relative' requires offset=interval[0]; 'absolute' requires offset=0.
    No implicit clock detection or timestamp clipping. Include actual adapter
    sampling/decode configuration in sampling, even if it is an empty dict.
    """
    s._sha(source_sha256)
    s._number(duration, 86400)
    if type(interval) is not list or len(interval) != 2:
        raise ValueError('interval pair required')
    for n in interval:
        s._number(n, duration)
    if not interval[0] < interval[1] or kind not in ('transcript', 'ocr'):
        raise ValueError('invalid interval/kind')
    if clock not in ('relative', 'absolute') or type(offset) not in (float, int) or offset != (interval[0] if clock == 'relative' else 0):
        raise ValueError('explicit matching clock transform required')
    for text in (engine, model, engine_version):
        s._text(text)
    if type(options) is not dict or type(sampling) is not dict:
        raise ValueError('options and sampling objects required')
    s._sha(options.get('model_sha256'))
    spec = dict(schema=SCHEMA, session_schema=s.SCHEMA, method=METHOD,
                source_sha256=source_sha256, duration=duration, interval=interval,
                kind=kind, engine=engine, model=model, engine_version=engine_version,
                options=options, sampling=sampling, clock=clock, offset=offset)
    s._tree(spec)
    if len(s._json(spec)) > 65536:
        raise ValueError('descriptor cap exceeded')
    return s._sealed(copy.deepcopy(spec), 'key')


def _spec(spec):
    if type(spec) is not dict:
        raise ValueError('chunk descriptor required')
    s._fields(spec, 'schema session_schema method source_sha256 duration interval kind engine model engine_version options sampling clock offset key')
    args = {k: spec[k] for k in ('duration', 'interval', 'kind', 'engine', 'model',
            'engine_version', 'options', 'sampling', 'clock', 'offset')}
    if spec != chunk_key(spec['source_sha256'], **args):
        raise ValueError('chunk key mismatch')
    return copy.deepcopy(spec)


def _source(spec):
    return dict(source_id='chunk', media_sha256=spec['source_sha256'],
                hash_status='caller_supplied_unverified', size_bytes=1,
                duration=spec['duration'], local_ref='source.mp4',
                rights=dict(status='unknown', declarer='', declared_at='', scope=''))


def _records(spec, records):
    if type(records) is not list or len(records) > 1000:
        raise ValueError('bounded raw record array required')
    projected = []
    for ordinal, original in enumerate(records):
        raw = copy.deepcopy(original)
        s._tree(raw)
        # Validate original raw schema before explicit relative->source transform.
        s._raw(raw, _source(spec))
        if any(raw[k] != spec[k] for k in ('engine', 'model', 'engine_version', 'options')) or raw['type'] != spec['kind']:
            raise ValueError('record adapter provenance mismatch')
        left, right = spec['interval']
        if spec['clock'] == 'relative':
            left, right = 0, right - left
        if not left <= raw['start'] < raw['end'] <= right:
            raise ValueError('record clock/interval mismatch')
        raw['start'] += spec['offset']
        raw['end'] += spec['offset']
        # Identity deliberately excludes cache/model/options and chunk list order.
        raw['record_id'] = 'chunk-' + s._hash([spec['source_sha256'],
            spec['kind'], spec['interval'], ordinal])
        projected.append(raw)
    s.create_session(_source(spec), projected)
    return projected


def completed_chunk(spec, raw_records, *, state, provenance):
    """Seal only completed output; raw_records retain adapter clock/options."""
    spec = _spec(spec)
    if state != 'extracted':
        raise ValueError('partial/cancelled/failed output cannot be cached')
    _records(spec, raw_records)
    if type(provenance) is not dict:
        raise ValueError('output provenance object required')
    value = dict(schema=SCHEMA, spec=spec, state=state,
                 raw_records=copy.deepcopy(raw_records), provenance=copy.deepcopy(provenance))
    s._tree(value)
    value = s._sealed(value, 'checksum')
    if len(s._json(value)) > s.MAX_BYTES:
        raise ValueError('cache cap exceeded')
    return value


def _completed(value, spec):
    s._fields(value, 'schema spec state raw_records provenance checksum')
    if value != completed_chunk(spec, value['raw_records'], state=value['state'], provenance=value['provenance']):
        raise ValueError('cache identity/checksum mismatch')
    return copy.deepcopy(value)


class _WindowsCache:
    """Fixed-drive, non-reparse IO with immutable, handle-based publication.

    Parents exclude WRITE sharing too: a writable directory handle could install
    a reparse point even while rename/delete is locked. No weak IO fallback.
    """
    def __init__(self, root):
        import ctypes as ct
        from ctypes import wintypes as w
        self.ct, self.w, self.handles = ct, w, []
        self.api = ct.WinDLL('kernel32', use_last_error=True)
        self.nt = ct.WinDLL('ntdll')
        self.nt.NtSetInformationFile.argtypes = [w.HANDLE, ct.c_void_p, ct.c_void_p, w.ULONG, ct.c_int]
        self.nt.NtSetInformationFile.restype = ct.c_int32
        self.nt.RtlNtStatusToDosError.argtypes = [ct.c_int32]
        self.nt.RtlNtStatusToDosError.restype = w.ULONG
        signatures = {
            'CreateFileW': (w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, ct.c_void_p, w.DWORD, w.DWORD, w.HANDLE]),
            'CloseHandle': (w.BOOL, [w.HANDLE]),
            'GetFileInformationByHandleEx': (w.BOOL, [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD]),
            'GetFinalPathNameByHandleW': (w.DWORD, [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]),
            'GetLongPathNameW': (w.DWORD, [w.LPCWSTR, w.LPWSTR, w.DWORD]),
            'GetDriveTypeW': (w.UINT, [w.LPCWSTR]),
            'ReadFile': (w.BOOL, [w.HANDLE, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD), ct.c_void_p]),
            'WriteFile': (w.BOOL, [w.HANDLE, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD), ct.c_void_p]),
            'FlushFileBuffers': (w.BOOL, [w.HANDLE]),
            'SetFileInformationByHandle': (w.BOOL, [w.HANDLE, ct.c_int, ct.c_void_p, w.DWORD]),
        }
        for name, (result, args) in signatures.items():
            function = getattr(self.api, name)
            function.restype, function.argtypes = result, args
        path = os.fspath(root).replace('/', '\\')
        drive, tail = ntpath.splitdrive(path)
        parts = tail.split('\\')[1:]
        if (not tail.startswith('\\') or len(drive) != 2 or drive[1] != ':' or not drive[0].isascii()
                or not drive[0].isalpha() or any(
                    part in ('.', '..') or part.endswith((' ', '.'))
                    or any(ch in part for ch in ':/*?"<>|') for part in parts if part)
                or self.api.GetDriveTypeW(drive + '\\') != 3):
            raise ValueError('Windows cache blocked: local fixed-drive path required')
        try:
            current = '\\\\?\\' + drive + '\\'
            # LIST_DIRECTORY | READ_ATTRIBUTES: metadata-only opens do not pin sharing.
            handle = self._open(current, 0x81, 3)
            self.handles.append(handle)
            current = self._validate(handle, directory=True)
            for part in filter(None, parts):
                expected = current.rstrip('\\') + '\\' + part
                handle = self._open(expected, 0x81, 3)
                self.handles.append(handle)
                current = self._validate(handle, directory=True, expected=expected)
            self.root = current.rstrip('\\')
        except BaseException:
            self.close()
            raise

    def _check(self, result):
        if not result:
            raise self.ct.WinError(self.ct.get_last_error())
        return result

    def _open(self, path, access, creation):
        # FILE_SHARE_READ only; BACKUP_SEMANTICS | OPEN_REPARSE_POINT.
        handle = self.api.CreateFileW(path, access, 1, None, creation, 0x02200000, None)
        if handle == self.ct.c_void_p(-1).value:
            raise self.ct.WinError(self.ct.get_last_error())
        return handle

    def _validate(self, handle, *, directory=False, expected=None):
        ct, w = self.ct, self.w
        class AttributeTag(ct.Structure):
            _fields_ = [('attributes', w.DWORD), ('tag', w.DWORD)]
        info = AttributeTag()
        self._check(self.api.GetFileInformationByHandleEx(handle, 9, ct.byref(info), ct.sizeof(info)))
        if info.attributes & 0x400 or bool(info.attributes & 0x10) != directory:
            raise ValueError('Windows cache blocked: reparse point or wrong file type')
        buffer = ct.create_unicode_buffer(32768)
        # VOLUME_NAME_GUID avoids later drive-letter/DOS-device remapping.
        length = self._check(self.api.GetFinalPathNameByHandleW(handle, buffer, len(buffer), 1))
        # Win32 can return doubled separators at the volume-GUID root.
        # Normalize lexically without resolving through mutable DOS drives.
        final = ntpath.normpath(buffer.value)
        if length >= len(buffer):
            raise ValueError('Windows cache blocked: final path mismatch')
        if expected is not None:
            expected = ntpath.normpath(expected)
            if ntpath.normcase(final) != ntpath.normcase(expected):
                # Expand only the locked component under the already canonical,
                # pinned parent. Both handles deny WRITE/DELETE sharing and the
                # child was checked for reparse points. No DOS/volume fallback.
                if ntpath.normcase(ntpath.dirname(final)) != ntpath.normcase(ntpath.dirname(expected)):
                    raise ValueError('Windows cache blocked: final path mismatch')
                expanded = ct.create_unicode_buffer(32768)
                size = self._check(self.api.GetLongPathNameW(expected, expanded, len(expanded)))
                if size >= len(expanded) or ntpath.normcase(ntpath.normpath(expanded.value)) != ntpath.normcase(final):
                    raise ValueError('Windows cache blocked: final path mismatch')
        return final

    def read(self, name):
        path = self.root + '\\' + name
        try:
            handle = self._open(path, 0x80000000, 3)
        except OSError as exc:
            if exc.winerror == 2:
                return None
            raise
        try:
            self._validate(handle, expected=path)
            buffer = self.ct.create_string_buffer(s.MAX_BYTES + 1)
            count = self.w.DWORD()
            self._check(self.api.ReadFile(handle, buffer, len(buffer), self.ct.byref(count), None))
            return buffer.raw[:count.value]
        finally:
            self._check(self.api.CloseHandle(handle))

    def save(self, name, payload):
        if not name or ntpath.basename(name) != name or any(ch in name for ch in '\\/:') or name in ('.', '..'):
            raise ValueError('Windows cache blocked: simple publication name required')
        previous = self.read(name)
        if previous is not None:
            if previous != payload:
                raise ValueError('Windows cache blocked: conflicting immutable entry')
            return
        ct, w = self.ct, self.w
        path = self.root + '\\.chunk-' + secrets.token_hex(16)
        handle = self._open(path, 0x40000000 | 0x10000 | 0x80, 1)  # CREATE_NEW, WRITE|DELETE|READ_ATTRIBUTES
        published = False
        try:
            self._validate(handle, expected=path)
            count = w.DWORD()
            self._check(self.api.WriteFile(handle, payload, len(payload), ct.byref(count), None))
            if count.value != len(payload):
                raise OSError('Windows cache blocked: short write')
            self._check(self.api.FlushFileBuffers(handle))
            # Native FileRenameInformation accepts a bare name with NULL root
            # as a rename within the source directory. The Win32 wrapper instead
            # resolves relative paths against cwd. Full-path renames internally
            # open the target directory for WRITE, conflicting with our pins.
            # See ntifs FILE_RENAME_INFORMATION (RootDirectory and Remarks).
            target = name
            class Rename(ct.Structure):
                _fields_ = [('replace', w.BYTE), ('root', w.HANDLE),
                            ('length', w.DWORD), ('name', w.WCHAR * (len(target.encode('utf-16-le')) // 2 + 1))]
            rename = Rename()
            rename.name, rename.length = target, len(target.encode('utf-16-le'))
            # FileRenameInformation, ReplaceIfExists=False. A competing entry, including
            # a symlink, fails; the validated temporary handle never closes first.
            class IoStatus(ct.Structure):
                _fields_ = [('status', ct.c_void_p), ('information', ct.c_size_t)]
            status_block = IoStatus()
            status = self.nt.NtSetInformationFile(handle, ct.byref(status_block), ct.byref(rename), ct.sizeof(rename), 10)
            if status < 0:
                raise ct.WinError(self.nt.RtlNtStatusToDosError(status))
            published = True
        finally:
            try:
                if not published:
                    delete = w.BOOL(True)
                    self._check(self.api.SetFileInformationByHandle(handle, 4, ct.byref(delete), ct.sizeof(delete)))
            finally:
                self._check(self.api.CloseHandle(handle))

    def close(self):
        error = None
        while self.handles:
            try:
                self._check(self.api.CloseHandle(self.handles.pop()))
            except OSError as exc:
                error = error or exc
        if error is not None:
            raise error


def check_pinned_io(root):
    """Probe the same pinned backend used by cache reads and publications."""
    if os.name == 'nt':
        backend = _WindowsCache(root)
        backend.close()
    else:
        fd = _root_fd(root)
        os.close(fd)


def _root_fd(root):
    # Pin every directory with nofollow, so replacement/symlink races cannot
    # redirect subsequent reads/writes outside the directory already opened.
    if not all(hasattr(os, flag) for flag in ('O_DIRECTORY', 'O_NOFOLLOW')):
        raise NotImplementedError('safe pinned directory IO unavailable')
    path = Path(root).absolute()
    if '..' in path.parts:
        raise ValueError('root traversal forbidden')
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:]:
            child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except BaseException:
        os.close(fd)
        raise


def save_completed_chunk(root, spec, value):
    """Atomic sibling publication; Windows entries are immutable, POSIX replaces."""
    spec = _spec(spec)
    payload = s._json(_completed(value, spec))
    if os.name == 'nt':
        cache = _WindowsCache(root)
        try:
            cache.save(spec['key'] + '.json', payload)
        finally:
            cache.close()
        return
    fd, temporary = _root_fd(root), None
    try:
        name = spec['key'] + '.json'
        try:
            info = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError('regular cache file required')
        except FileNotFoundError:
            pass
        # Random filename only; all IO uses pinned directory fd.
        temporary = '.chunk-' + secrets.token_hex(16)
        out = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
        with os.fdopen(out, 'wb') as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, name, src_dir_fd=fd, dst_dir_fd=fd)
    finally:
        if temporary:
            try:
                os.unlink(temporary, dir_fd=fd)
            except FileNotFoundError:
                pass
        os.close(fd)


def load_completed_chunk(root, spec):
    """Return None only for absent key. Corrupt/stale entries raise, never hit."""
    spec = _spec(spec)
    if os.name == 'nt':
        cache = _WindowsCache(root)
        try:
            payload = cache.read(spec['key'] + '.json')
        finally:
            cache.close()
        if payload is None:
            return None
    else:
        fd = _root_fd(root)
        try:
            try:
                inp = os.open(spec['key'] + '.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
            except FileNotFoundError:
                return None
            with os.fdopen(inp, 'rb') as stream:
                if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                    raise ValueError('regular cache file required')
                payload = stream.read(s.MAX_BYTES + 1)
        finally:
            os.close(fd)
    if len(payload) > s.MAX_BYTES:
        raise ValueError('cache cap exceeded')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    try:
        value = json.loads(payload, object_pairs_hook=pairs)
        return _completed(value, spec)
    except (RecursionError, UnicodeError) as exc:
        raise ValueError('invalid cache JSON') from exc


def resume_report(specs, completed, *, cancelled=False):
    """Pure caller report; missing includes interrupted chunks, never launches IO."""
    if type(specs) is not list or type(completed) is not list or len(specs) > MAX_CHUNKS or len(completed) > MAX_CHUNKS:
        raise ValueError('bounded chunk arrays required')
    wanted = {item['key']: _spec(item) for item in specs}
    if len(wanted) != len(specs):
        raise ValueError('duplicate planned chunk')
    done = set()
    for item in completed:
        key = item['spec']['key']
        if key not in wanted or key in done:
            raise ValueError('unexpected/duplicate completed chunk')
        _completed(item, wanted[key])
        done.add(key)
    return dict(state='cancelled' if cancelled else ('completed' if len(done) == len(wanted) else 'partial'),
                completed=[key for key in wanted if key in done],
                missing=[key for key in wanted if key not in done])


def merge_completed(existing_session, chunkresults, *, expected_session_hash):
    """Explicit merge_attempt: preserve edits/confirmations; no auto replacement."""
    current = s.validate_session(existing_session)
    if current['snapshot_hash'] != expected_session_hash:
        raise ValueError('stale session')
    if type(chunkresults) is not list or len(chunkresults) > MAX_CHUNKS:
        raise ValueError('bounded completed chunks required')
    records, seen = [], set()
    for item in chunkresults:
        spec = _spec(item['spec'])
        _completed(item, spec)
        if spec['source_sha256'] != current['source']['media_sha256'] or spec['duration'] != current['source']['duration']:
            raise ValueError('source mismatch')
        for raw in _records(spec, item['raw_records']):
            if raw['record_id'] in seen:
                raise ValueError('duplicate chunk record')
            seen.add(raw['record_id'])
            records.append(raw)
            if len(records) > 1000:
                raise ValueError('record cap exceeded')
    return s.merge_attempt(current, records, state='extracted', expected_session_hash=expected_session_hash)
