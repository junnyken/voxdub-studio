"""Local contract fixtures only; no inference, network, media, or installations."""
import copy
import os
import ctypes
from ctypes import wintypes
from types import SimpleNamespace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from autodub import guided_script_cache as c
from autodub import guided_script_session as s


def spec(interval=None, **changes):
    args = dict(duration=65, interval=interval or [0, 30], kind='transcript',
                engine='faster-whisper', model='local-snapshot', engine_version='1',
                options={'model_sha256': 'b' * 64, 'beam_size': 5},
                sampling={'sample_rate': 16000}, clock='relative',
                offset=(interval or [0, 30])[0])
    args.update(changes)
    return c.chunk_key('a' * 64, **args)


def raw(key, text='raw words', start=1, end=2):
    return dict(record_id='adapter-id', source_sha256=key['source_sha256'],
                type=key['kind'], start=start, end=end, original_text=text,
                quality='unreviewed', engine=key['engine'], model=key['model'],
                engine_version=key['engine_version'], options=key['options'],
                options_hash=s._hash(key['options']))


def completed(key, text='raw words'):
    return c.completed_chunk(key, [raw(key, text)], state='extracted',
                             provenance={'worker_completed': True})


def empty():
    source = c._source(spec())
    return s.create_session(source, [])


class CacheTests(unittest.TestCase):
    def test_plan_boundaries_and_validation(self):
        self.assertEqual(c.compile_chunks(65), [[0, 30], [30, 60], [60, 65]])
        for duration, seconds in [(0, 30), (65, 0), (True, 30), (float('nan'), 30), (86400, .01)]:
            with self.assertRaises(ValueError):
                c.compile_chunks(duration, seconds)

    def test_completed_partial_empty_and_caps(self):
        key = spec()
        for state in ['partial', 'cancelled', 'timed_out', 'failed']:
            with self.assertRaises(ValueError):
                c.completed_chunk(key, [raw(key)], state=state, provenance={})
        self.assertEqual(c.completed_chunk(key, [], state='extracted', provenance={})['raw_records'], [])
        for records in [[raw(key)] * 1001, [dict(raw(key), quality='reviewed')]]:
            with self.assertRaises(ValueError):
                c.completed_chunk(key, records, state='extracted', provenance={})
        with self.assertRaises(ValueError):
            c.completed_chunk(key, [], state='extracted', provenance={'oversized': 'x' * 65537})

    def test_roundtrip_tamper_reused_key_and_stale_configuration(self):
        key, value = spec(), completed(spec())
        with tempfile.TemporaryDirectory() as root:
            c.save_completed_chunk(root, key, value)
            self.assertEqual(c.load_completed_chunk(root, key), value)
            self.assertEqual(value['raw_records'][0], raw(key))
            for changed in [spec(model='other'), spec(engine_version='2'),
                            spec(options={'model_sha256': 'c' * 64}),
                            spec(sampling={'sample_rate': 8000}), spec([30, 60])]:
                self.assertIsNone(c.load_completed_chunk(root, changed))
            other = copy.deepcopy(key)
            other['source_sha256'] = 'd' * 64
            with self.assertRaises(ValueError):
                c.load_completed_chunk(root, other)
            with self.assertRaises(ValueError):
                c.save_completed_chunk(root, spec([30, 60]), value)
            path = Path(root) / (key['key'] + '.json')
            tampered = copy.deepcopy(value)
            tampered['raw_records'][0]['original_text'] = 'tamper'
            path.write_text(json.dumps(tampered))
            with self.assertRaises(ValueError):
                c.load_completed_chunk(root, key)
            path.write_bytes(b'x' * (s.MAX_BYTES + 1))
            with self.assertRaises(ValueError):
                c.load_completed_chunk(root, key)

    @unittest.skipIf(os.name == 'nt', 'POSIX replacement and symlink contract')
    def test_safe_roots_paths_and_atomic_failure(self):
        key, value = spec(), completed(spec())
        with tempfile.TemporaryDirectory() as root:
            base = Path(root)
            safe = base / 'cache'
            safe.mkdir()
            c.save_completed_chunk(safe, key, value)
            with patch.object(c.os, 'replace', side_effect=OSError('simulated')):
                with self.assertRaises(OSError):
                    c.save_completed_chunk(safe, key, completed(key, 'new'))
            self.assertEqual(c.load_completed_chunk(safe, key), value)
            self.assertEqual(len(list(safe.iterdir())), 1)
            (base / 'link').symlink_to(safe, target_is_directory=True)
            for operation in [lambda: c.load_completed_chunk(base / 'link', key),
                              lambda: c.save_completed_chunk(base / 'link', key, value),
                              lambda: c.load_completed_chunk(safe / '..' / 'cache', key)]:
                with self.assertRaises((ValueError, OSError)):
                    operation()
            file = safe / (key['key'] + '.json')
            file.unlink()
            external = base / 'external'
            external.write_text('preserved')
            file.symlink_to(external)
            for operation in [lambda: c.load_completed_chunk(safe, key),
                              lambda: c.save_completed_chunk(safe, key, value)]:
                with self.assertRaises((ValueError, OSError)):
                    operation()
            self.assertEqual(external.read_text(), 'preserved')
            malicious = copy.deepcopy(key)
            malicious['key'] = '../external'
            with self.assertRaises(ValueError):
                c.load_completed_chunk(safe, malicious)

    def test_interrupted_report_stable_ids_and_clock_transform(self):
        keys = [spec(i) for i in c.compile_chunks(65)]
        first, last = completed(keys[0]), completed(keys[2])
        report = c.resume_report(keys, [last, first], cancelled=True)
        self.assertEqual(report['missing'], [keys[1]['key']])
        self.assertEqual(report['state'], 'cancelled')
        original = empty()
        forward, _ = c.merge_completed(original, [first, last], expected_session_hash=original['snapshot_hash'])
        backward, _ = c.merge_completed(original, [last, first], expected_session_hash=original['snapshot_hash'])
        self.assertEqual({r['raw']['record_id'] for r in forward['records']},
                         {r['raw']['record_id'] for r in backward['records']})
        self.assertEqual(forward['records'][1]['raw']['start'], 61)
        resumed, report = c.merge_completed(forward, [completed(keys[1]), last], expected_session_hash=forward['snapshot_hash'])
        self.assertEqual(len(report['new']), 1)
        self.assertEqual(len(report['unchanged']), 1)
        self.assertEqual(len(resumed['records']), 3)
        self.assertEqual(c.resume_report(keys, [completed(k) for k in keys])['state'], 'completed')
        with self.assertRaises(ValueError):
            spec([30, 60], offset=0)
        absolute = spec([30, 60], clock='absolute', offset=0)
        with self.assertRaises(ValueError):
            completed(absolute)  # relative-looking timestamps cannot be guessed
        c.completed_chunk(absolute, [raw(absolute, start=31, end=32)], state='extracted', provenance={})

    def test_manual_correction_conflict_and_no_confirmation_activation(self):
        key = spec()
        current = empty()
        current, _ = c.merge_completed(current, [completed(key)], expected_session_hash=current['snapshot_hash'])
        rid = current['records'][0]['raw']['record_id']
        rev = current['records'][0]['revisions'][-1]
        current = s.revise_record(current, rid, 'human correction', expected_revision=0, expected_hash=rev['hash'])
        before = copy.deepcopy(current)
        merged, report = c.merge_completed(current, [completed(key, 'rerun differs')], expected_session_hash=current['snapshot_hash'])
        self.assertEqual(report['conflicts'], [rid])
        self.assertEqual(merged['records'], before['records'])
        self.assertFalse(merged['active_confirmations'])
        self.assertEqual(current, before)
        identical, unchanged = c.merge_completed(current, [completed(key)], expected_session_hash=current['snapshot_hash'])
        self.assertEqual(unchanged['unchanged'], [rid])
        self.assertEqual(identical['records'], before['records'])
        with self.assertRaises(ValueError):
            c.completed_chunk(key, current['records'], state='extracted', provenance={})
        with self.assertRaises(ValueError):
            c.merge_completed(merged, [], expected_session_hash=current['snapshot_hash'])
        other = copy.deepcopy(key)
        args = {k: v for k, v in other.items() if k not in ('key', 'schema', 'session_schema', 'method', 'source_sha256')}
        other = c.chunk_key('e' * 64, **args)
        with self.assertRaises(ValueError):
            c.merge_completed(current, [completed(other)], expected_session_hash=current['snapshot_hash'])



class Win32Fake:
    """Contract double only: these tests provide no native Windows evidence."""
    def __init__(self):
        self.paths, self.attributes, self.closed, self.calls = {}, {}, [], []
        self.data, self.fail, self.last_error = b'payload', None, 5
        for name in ('CreateFileW', 'CloseHandle', 'GetFileInformationByHandleEx',
                     'GetFinalPathNameByHandleW', 'GetLongPathNameW', 'GetDriveTypeW', 'ReadFile',
                     'WriteFile', 'FlushFileBuffers', 'SetFileInformationByHandle',
                     'NtSetInformationFile', 'RtlNtStatusToDosError'):
            setattr(self, name, self.function(name))

    def function(self, name):
        def call(*args):
            self.calls.append((name, args))
            if name == self.fail:
                if name == 'NtSetInformationFile':
                    return -1073741757  # STATUS_SHARING_VIOLATION
                return ctypes.c_void_p(-1).value if name == 'CreateFileW' else 0
            if name == 'CreateFileW':
                handle = len(self.paths) + 1
                self.paths[handle] = args[0]
                return handle
            if name == 'CloseHandle':
                self.closed.append(args[0])
            elif name == 'GetDriveTypeW':
                return 3
            elif name == 'GetFileInformationByHandleEx':
                default = 0 if self.paths[args[0]].endswith('.json') or '.chunk-' in self.paths[args[0]] else 0x10
                ctypes.cast(args[2], ctypes.POINTER(wintypes.DWORD))[0] = self.attributes.get(args[0], default)
            elif name == 'GetFinalPathNameByHandleW':
                path = self.paths[args[0]]
                if len(path) == 7:  # Extended drive root -> stable volume GUID.
                    path = '\\\\?\\Volume{mock}\\'
                args[1].value = path
                return len(args[1].value)
            elif name == 'GetLongPathNameW':
                args[1].value = args[0]
                return len(args[0])
            elif name == 'ReadFile':
                data = self.data[:args[2]]
                ctypes.memmove(args[1], data, len(data))
                args[3]._obj.value = len(data)
            elif name == 'WriteFile':
                args[3]._obj.value = args[2]
            elif name == 'NtSetInformationFile':
                return 0
            elif name == 'RtlNtStatusToDosError':
                return self.last_error
            return 1
        return call


class WindowsCapabilityTests(unittest.TestCase):
    def backend(self, fake):
        return patch.object(ctypes, 'WinDLL', return_value=fake, create=True)

    def error(self, code):
        error = OSError('mock Windows API blocked')
        error.winerror = code
        return error

    def test_walk_pins_all_ancestors_and_rejects_reparse_or_alias(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\parent\cache')
        opens = [args for name, args in fake.calls if name == 'CreateFileW']
        self.assertEqual(len(opens), 3)
        # Every directory, including the volume root, needs real data/list access.
        self.assertTrue(all(args[1] & 0x1 for args in opens))
        self.assertTrue(all(args[1] == 0x81 for args in opens))
        self.assertTrue(all(args[2] == 1 and args[5] == 0x02200000 for args in opens))
        self.assertFalse(fake.closed)
        self.assertTrue(all(args[3] == 1 for name, args in fake.calls
                            if name == 'GetFinalPathNameByHandleW'))
        self.assertIn('Volume{mock}', cache.root)
        fake.attributes[3] = 0x410
        with self.assertRaises(ValueError):
            cache._validate(3, directory=True)
        with self.assertRaises(ValueError):
            cache._validate(2, directory=True, expected=r'C:\elsewhere')
        cache.close()
        self.assertEqual(fake.closed, [3, 2, 1])
        fake = Win32Fake()
        fake.attributes[2] = 0x410
        with self.backend(fake), self.assertRaises(ValueError):
            c._WindowsCache(r'C:\junction\cache')
        self.assertEqual(fake.closed, [2, 1])

    def test_api_guid_paths_normalize_separators_and_case_without_aliasing(self):
        fake = Win32Fake()
        guid = r'\\?\Volume{12345678-1234-1234-1234-123456789abc}'
        original = fake.GetFinalPathNameByHandleW

        def final_path(handle, buffer, size, flags):
            original(handle, buffer, size, flags)
            # API-shaped volume root with an extra trailing separator, followed
            # by normalized child paths; the old string comparison rejects it.
            path = fake.paths[handle]
            if path == '\\\\?\\C:\\':
                buffer.value = guid + '\\\\'
            else:
                buffer.value = path.replace('Volume{12345678', 'volume{12345678').replace('Parent', 'parent')
                buffer.value = buffer.value.replace('\\\\Cache', '\\Cache')
            return len(buffer.value)

        fake.GetFinalPathNameByHandleW = final_path
        with self.backend(fake):
            backend = c._WindowsCache('C:/Parent/Cache')
        self.addCleanup(backend.close)
        self.assertEqual(backend.root, guid.replace('Volume', 'volume') + r'\parent\Cache')
        for expected in (guid + r'\PARENT/Cache', guid.upper() + r'\parent\cache'):
            backend._validate(3, directory=True, expected=expected)
        for expected in (guid.replace('123456789abc', '123456789abd') + r'\parent\Cache',
                         guid + r'\parent\Cache-other', r'C:\Parent\Cache'):
            with self.assertRaisesRegex(ValueError, 'final path mismatch'):
                backend._validate(3, directory=True, expected=expected)

    def test_locked_short_alias_expands_to_same_handle_long_path(self):
        fake = Win32Fake()
        original = fake.GetFinalPathNameByHandleW
        def final_path(handle, buffer, size, flags):
            original(handle, buffer, size, flags)
            buffer.value = buffer.value.replace('RUNNER~1', 'runneradmin')
            return len(buffer.value)
        def long_path(path, buffer, size):
            fake.calls.append(('GetLongPathNameW', (path,)))
            buffer.value = path.replace('RUNNER~1', 'runneradmin')
            return len(buffer.value)
        fake.GetFinalPathNameByHandleW = final_path
        fake.GetLongPathNameW = long_path
        with self.backend(fake):
            backend = c._WindowsCache(r'C:\Users\RUNNER~1\cache')
        self.addCleanup(backend.close)
        self.assertEqual(fake.paths[3], r'\\?\Volume{mock}\Users\RUNNER~1')
        self.assertEqual(backend.root, r'\\?\Volume{mock}\Users\runneradmin\cache')
        self.assertEqual(len([x for x in fake.calls if x[0] == 'GetLongPathNameW']), 1)
        # A same-parent arbitrary name is not an alias, and other parents or
        # volumes must fail before asking Windows to expand anything.
        for expected in (r'\\?\Volume{mock}\Users\differentpath',
                         r'\\?\Volume{mock}\Other\RUNNER~1',
                         r'\\?\Volume{other}\Users\RUNNER~1'):
            with self.assertRaisesRegex(ValueError, 'final path mismatch'):
                backend._validate(3, directory=True, expected=expected)
        fake.attributes[3] = 0x410
        with self.assertRaisesRegex(ValueError, 'reparse point'):
            backend._validate(3, directory=True,
                              expected=r'\\?\Volume{mock}\Users\RUNNER~1')

    def test_capability_probe_uses_windows_backend_and_propagates_failure(self):
        with patch.object(c.os, 'name', 'nt'), patch.object(c, '_WindowsCache') as backend, patch.object(
                c, '_root_fd', side_effect=AssertionError('POSIX backend called')):
            c.check_pinned_io('root')
            backend.assert_called_once_with('root')
            backend.return_value.close.assert_called_once_with()
            backend.side_effect = OSError('blocked')
            with self.assertRaises(OSError):
                c.check_pinned_io('root')

    def test_rejects_unsafe_roots_before_open(self):
        for root in (r'C:\parent\..\cache', r'\\server\share\cache',
                     r'\\?\C:\cache', r'C:cache', r'C:\cache:ads', r'C:\cache.'):
            fake = Win32Fake()
            with self.backend(fake), self.assertRaises(ValueError):
                c._WindowsCache(root)
            self.assertFalse(any(name == 'CreateFileW' for name, _ in fake.calls))

    def test_read_validates_file_and_api_failure_never_falls_back(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\cache')
        self.assertEqual(cache.read('a' * 64 + '.json'), b'payload')
        fake.attributes[4] = 0x400
        with self.assertRaises(ValueError):
            cache.read('a' * 64 + '.json')
        self.assertIn(4, fake.closed)
        fake.fail = 'CreateFileW'
        with patch.object(ctypes, 'get_last_error', return_value=5, create=True), patch.object(
                ctypes, 'WinError', side_effect=self.error, create=True):
            with self.assertRaises(OSError):
                cache.read('a' * 64 + '.json')
        cache.close()

    def test_publication_flushes_and_renames_open_handle_without_replace(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\cache')
        with patch.object(cache, 'read', return_value=None):
            cache.save('a' * 64 + '.json', b'payload')
        calls = [name for name, _ in fake.calls]
        self.assertLess(calls.index('FlushFileBuffers'), calls.index('NtSetInformationFile'))
        rename = next(args for name, args in fake.calls if name == 'NtSetInformationFile')
        self.assertEqual(rename[4], 10)
        self.assertEqual(rename[2]._obj.replace, 0)
        self.assertIsNone(rename[2]._obj.root)
        self.assertEqual(rename[2]._obj.name, 'a' * 64 + '.json')
        self.assertEqual(rename[2]._obj.length, len(('a' * 64 + '.json').encode('utf-16-le')))
        self.assertEqual(fake.closed, [rename[0]])
        self.assertFalse(any(name == 'SetFileInformationByHandle' for name, _ in fake.calls))
        with patch.object(cache, 'read', return_value=b'payload'):
            cache.save('a' * 64 + '.json', b'payload')
            with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
                cache.save('a' * 64 + '.json', b'changed')
        cache.close()

    def test_native_rename_failure_preserves_error_and_cleans_up(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\cache')
        fake.fail, fake.last_error = 'NtSetInformationFile', 32
        with patch.object(cache, 'read', return_value=None), patch.object(
                ctypes, 'WinError', side_effect=self.error, create=True):
            with self.assertRaises(OSError) as caught:
                cache.save('a' * 64 + '.json', b'payload')
        self.assertEqual(caught.exception.winerror, 32)
        rename = next(args for name, args in fake.calls if name == 'NtSetInformationFile')
        self.assertIn(rename[0], fake.closed)
        self.assertEqual([args[1] for name, args in fake.calls
                          if name == 'SetFileInformationByHandle'], [4])
        cache.close()

    def test_failed_publication_deletes_by_handle_and_closes(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\cache')
        fake.fail = 'FlushFileBuffers'
        with patch.object(cache, 'read', return_value=None), patch.object(
                ctypes, 'get_last_error', return_value=5, create=True), patch.object(
                ctypes, 'WinError', side_effect=self.error, create=True):
            with self.assertRaises(OSError):
                cache.save('a' * 64 + '.json', b'payload')
        dispositions = [args for name, args in fake.calls if name == 'SetFileInformationByHandle']
        self.assertEqual([args[1] for args in dispositions], [4])
        self.assertIn(dispositions[0][0], fake.closed)
        cache.close()

    def test_missing_only_accepts_file_not_found_and_rename_race_fails(self):
        fake = Win32Fake()
        with self.backend(fake):
            cache = c._WindowsCache(r'C:\cache')
        with patch.object(cache, '_open', side_effect=self.error(2)):
            self.assertIsNone(cache.read('a' * 64 + '.json'))
        with patch.object(cache, '_open', side_effect=self.error(3)):
            with self.assertRaises(OSError):
                cache.read('a' * 64 + '.json')
        fake.fail = 'NtSetInformationFile'  # Destination appeared after the absence check.
        fake.last_error = 183
        with patch.object(cache, 'read', return_value=None), patch.object(
                ctypes, 'get_last_error', return_value=183, create=True), patch.object(
                ctypes, 'WinError', side_effect=self.error, create=True):
            with self.assertRaises(OSError):
                cache.save('a' * 64 + '.json', b'payload')
        self.assertEqual([args[1] for name, args in fake.calls
                          if name == 'SetFileInformationByHandle'], [4])
        cache.close()

    def test_public_windows_dispatch_preserves_validation_and_cleanup(self):
        key, value = spec(), completed(spec())
        with patch.object(c.os, 'name', 'nt'), patch.object(c, '_WindowsCache') as backend:
            cache = backend.return_value
            cache.read.return_value = s._json(value)
            self.assertEqual(c.load_completed_chunk('unused', key), value)
            c.save_completed_chunk('unused', key, value)
            cache.save.assert_called_once_with(key['key'] + '.json', s._json(value))
            cache.read.return_value = b'{"schema":1,"schema":2}'
            with self.assertRaisesRegex(ValueError, 'duplicate JSON key'):
                c.load_completed_chunk('unused', key)
            cache.read.side_effect = OSError('blocked')
            with self.assertRaises(OSError):
                c.load_completed_chunk('unused', key)
            self.assertEqual(cache.close.call_count, 4)


@unittest.skipUnless(os.name == 'nt', 'requires actual Win32; no Linux proof')
class WindowsNativeCacheTests(unittest.TestCase):
    def test_native_publication_uses_source_directory_with_unrelated_cwd(self):
        key, value = spec(), completed(spec())
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as cwd:
            previous = os.getcwd()
            cache = c._WindowsCache(root)
            try:
                os.chdir(cwd)
                cache.save(key['key'] + '.json', s._json(value))
                self.assertEqual(cache.read(key['key'] + '.json'), s._json(value))
                self.assertEqual(list(Path(cwd).iterdir()), [])
                with self.assertRaises(OSError):
                    os.rename(root, root + '-retarget')
                handle = cache.api.CreateFileW(root, 0x40000000, 7, None, 3, 0x02200000, None)
                if handle != ctypes.c_void_p(-1).value:
                    cache.api.CloseHandle(handle)
                    self.fail('directory WRITE handle bypassed pin after publication')
            finally:
                os.chdir(previous)
                cache.close()

    def test_native_short_path_roundtrip(self):
        # Request actual 8.3 aliases, including any short TEMP ancestors.
        with tempfile.TemporaryDirectory(prefix='guided cache long name ') as root:
            api = ctypes.WinDLL('kernel32', use_last_error=True)
            api.GetShortPathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
            api.GetShortPathNameW.restype = wintypes.DWORD
            buffer = ctypes.create_unicode_buffer(32768)
            length = api.GetShortPathNameW(root, buffer, len(buffer))
            self.assertTrue(0 < length < len(buffer))
            # Volumes may disable alias creation; still exercise the actual API
            # result without skipping or pretending a synthetic alias exists.
            key, value = spec(), completed(spec())
            c.save_completed_chunk(buffer.value, key, value)
            self.assertEqual(c.load_completed_chunk(root, key), value)
            self.assertEqual(c.load_completed_chunk(buffer.value, key), value)

    def test_native_roundtrip_immutable_conflict_and_directory_locks(self):
        key, value = spec(), completed(spec())
        with tempfile.TemporaryDirectory() as root:
            c.save_completed_chunk(root, key, value)
            c.save_completed_chunk(root, key, value)
            self.assertEqual(c.load_completed_chunk(root, key), value)
            self.assertIsNone(c.load_completed_chunk(root, spec([30, 60])))
            with self.assertRaisesRegex(ValueError, 'conflicting immutable'):
                c.save_completed_chunk(root, key, completed(key, 'changed'))
            cache = c._WindowsCache(root)
            try:
                with self.assertRaises(OSError):
                    os.rename(root, root + '-retarget')
                handle = cache.api.CreateFileW(str(root), 0x40000000, 7, None, 3, 0x02200000, None)
                if handle != ctypes.c_void_p(-1).value:
                    cache.api.CloseHandle(handle)
                    self.fail('directory WRITE handle bypassed pin')
            finally:
                cache.close()
            self.assertEqual(c.load_completed_chunk(root, key), value)
            self.assertEqual(len(list(Path(root).iterdir())), 1)
            cache = c._WindowsCache(root)
            try:
                other = spec([30, 60])
                with patch.object(cache.api, 'FlushFileBuffers', return_value=0), patch.object(
                        ctypes, 'get_last_error', return_value=5):
                    with self.assertRaises(OSError):
                        cache.save(other['key'] + '.json', s._json(completed(other)))
            finally:
                cache.close()
            self.assertEqual(len(list(Path(root).iterdir())), 1)


if __name__ == '__main__':
    unittest.main()
