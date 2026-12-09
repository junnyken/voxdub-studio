"""Local QT3 lifecycle, without UI or persisted human approval.

A session owns a private temporary directory. Portable snapshots are closed,
compiled manifests plus relative verified assets; they are never review receipts.
The synchronous render method is the only receipt issuer. mark_reviewed is an
explicit caller/user action boundary, not evidence that a player showed frames.
"""
from __future__ import annotations

import hashlib
from contextvars import ContextVar
from functools import wraps
import json
import os
from pathlib import Path
import stat
import tempfile
import time

from autodub import quick_template as qt, quick_template_media as qm
from autodub import quick_template_renderer as qr, template_media as tm
from autodub import template_studio as ts

SCHEMA = 'voxdub.quick-snapshot.v1'
MAX_FILE = 256 * 1024 * 1024
MAX_MANIFEST = 4 * 1024 * 1024


_OPERATION = ContextVar('quick_project_budget', default=None)


def _bounded(function):
    @wraps(function)
    def run(*args, **kwargs):
        if _OPERATION.get() is not None:
            return function(*args, **kwargs)
        token = _OPERATION.set(tm.Budget(240, 90))
        try:
            return function(*args, **kwargs)
        finally:
            _OPERATION.reset(token)
    return run


def _remaining():
    budget = _OPERATION.get()
    if budget is None:
        return 240
    budget.check()
    return max(.000001, budget.deadline - time.monotonic())


def _path(path):
    return qr._safe_path(Path(path).absolute())


def _directory_stamp(path):
    path = _path(path)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError('Directory required')
    return info.st_dev, info.st_ino


def _same_directory(path, identity):
    if _directory_stamp(path) != identity:
        raise ValueError('Directory replaced; cleanup/publication refused')


def _regular(path):
    path = _path(path)
    info = path.stat(follow_symlinks=False)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Regular non-hardlinked file required')
    return info


def _register(path, registry):
    info = path.lstat()
    registry.append((path, info.st_dev, info.st_ino))


def _remove_registered(registry):
    # Refuse substituted files even inside an owned directory.
    for path, device, inode in reversed(registry):
        if not path.exists() and not path.is_symlink():
            continue
        info = path.lstat()
        if path.is_symlink() or (info.st_dev, info.st_ino) != (device, inode):
            raise ValueError('Owned file replaced; cleanup refused')
        _path(path)
        path.unlink()


def _transfer(source, target=None, *, expected=None, limit=MAX_FILE, on_create=None):
    """Bounded no-follow copy/hash, checking the opened inode before and after."""
    # Windows stat and fstat can report different ctime values for one file.
    # Compare ctime only within each authority; stable fields bind both views.
    def stable(info):
        return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink)

    source = _path(source)
    before = _regular(source)
    if not 0 < before.st_size <= limit:
        raise ValueError('File size budget exceeded')
    if expected is not None and before.st_size != expected['size']:
        raise ValueError('File size mismatch')
    deadline = time.monotonic() + min(90, _remaining())
    digest, count = hashlib.sha256(), 0
    fd = os.open(source, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
    dest = None
    try:
        with os.fdopen(fd, 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if stable(opened) != stable(before):
                raise ValueError('Source replaced before copy')
            if target is not None:
                target = _path(target)
                dest = target.open('xb')
                if on_create is not None:
                    on_create(target)
            while True:
                if time.monotonic() > deadline:
                    raise ValueError('Copy/hash deadline exceeded')
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    break
                count += len(chunk)
                if count > limit or count > before.st_size:
                    raise ValueError('Source grew during copy')
                digest.update(chunk)
                if dest:
                    dest.write(chunk)
            after = os.fstat(stream.fileno())
            if stable(after) != stable(opened) or after.st_ctime_ns != opened.st_ctime_ns:
                raise ValueError('Source changed during copy')
            current = _regular(source)
            if stable(current) != stable(before) or current.st_ctime_ns != before.st_ctime_ns:
                raise ValueError('Source path changed during copy')
        value = dict(size=count, sha256=digest.hexdigest())
        if count != before.st_size or (expected is not None and value != expected):
            raise ValueError('File hash/size mismatch')
        if dest:
            dest.flush(); os.fsync(dest.fileno())
        return value
    finally:
        if dest:
            dest.close()


def _reserve(parent, size):
    import shutil
    if shutil.disk_usage(parent).free < size + 32 * 1024 * 1024:
        raise ValueError('Insufficient copy disk budget')


def _closed(value, keys):
    if type(value) is not dict or set(value) != set(keys):
        raise ValueError('Unsupported or non-closed snapshot; originals preserved')


def _json(path):
    _regular(path)
    if path.stat().st_size > MAX_MANIFEST:
        raise ValueError('Manifest size budget exceeded')
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('Duplicate manifest key')
            result[key] = value
        return result
    with path.open('rb') as stream:
        return json.loads(stream.read(MAX_MANIFEST + 1), object_pairs_hook=pairs)


class QuickTemplateProject:
    """Private local draft; project/receipt properties return detached JSON copies.

    Use create to import an explicit complete quick project and its declarations.
    edit replaces that project against the session's existing private assets.
    A different asset selection can be imported through create, preserving sources.
    No arbitrary directory is accepted by cleanup.
    """

    def __init__(self):
        raise TypeError('Use create() or load()')

    @classmethod
    @_bounded
    def create(cls, project, *, asset_root):
        """Import verified copies; caller must supply rights, hashes and selection."""
        root = _path(asset_root)
        p, _ = qt._project(project, root, check_assets=False)
        obj = object.__new__(cls)
        # Canonicalize the app-created root once: Windows TEMP can use an 8.3
        # alias while resolved children use the long path. Keep the identity
        # checks below; do not weaken asset containment to string-prefix checks.
        obj._root = Path(tempfile.mkdtemp(prefix='voxdub-quick-draft-')).resolve(strict=True)
        obj._identity = obj._root.stat().st_ino, obj._root.stat().st_dev
        obj._owned = []
        obj._closed = False
        obj._receipt = obj._review = None
        obj._sources = []
        try:
            _reserve(obj._root, sum(a['size'] for a in p['assets'].values()))
            for key, asset in p['assets'].items():
                source = ts._asset_file(root, asset['path'], '$.assets')
                obj._sources.append(source.absolute())
                name = f'{key}{source.suffix.lower()}'
                target = obj._root / name
                expected = {k: asset[k] for k in ('size', 'sha256')}
                _transfer(source, target, expected=expected,
                          on_create=lambda path: _register(path, obj._owned))
                _transfer(target, expected=expected)
                asset['path'] = name
            obj._project = p
            obj._compile()
            return obj
        except BaseException:
            obj.cleanup()
            raise

    def _alive(self):
        if self._closed or self._root.is_symlink() or not self._root.is_dir():
            raise ValueError('Draft closed or directory replaced')
        info = self._root.stat()
        if (info.st_ino, info.st_dev) != self._identity:
            raise ValueError('Draft directory replaced')
        _path(self._root)

    @property
    def asset_root(self):
        """Private asset root for inspection; callers must not mutate it."""
        self._alive()
        return self._root

    @property
    def project(self):
        return ts._copy(self._project)

    @property
    def receipt(self):
        return ts._copy(self._receipt)

    def _compile(self):
        self._alive()
        for asset in self._project['assets'].values():
            path = ts._asset_file(self._root, asset['path'], '$.assets')
            _transfer(path, expected={k: asset[k] for k in ('size', 'sha256')})
        evidence = qm.inspect_quick_assets(self._project, asset_root=self._root,
                                           total_timeout_s=_remaining())
        return qt.compile_quick_project(self._project, asset_root=self._root,
                                        media_evidence=evidence)

    @_bounded
    def edit(self, project):
        """Validate replacement atomically; increment revision and invalidate review."""
        self._alive()
        p = ts._copy(project)
        p['revision'] = self._project['revision'] + 1
        old = self._project
        try:
            self._project = p
            self._compile()
        except BaseException:
            self._project = old
            raise
        self._receipt = self._review = None

    @_bounded
    def save_as(self, directory):
        """Publish assets then atomic closed manifest into a NEW directory only.

        Existing directories are never overwritten. On failure any partial new
        directory is removed using its tracked files only; this draft survives.
        """
        plan = self._compile()
        directory = _path(directory)
        if directory.exists():
            raise FileExistsError(directory)
        _reserve(directory.parent, sum(a['size'] for a in self._project['assets'].values()))
        directory.mkdir(mode=0o700)
        identity = _directory_stamp(directory)
        tracked = []
        try:
            for asset in self._project['assets'].values():
                target = directory / asset['path']
                _same_directory(directory, identity)
                _transfer(self._root / asset['path'], target,
                          expected={k: asset[k] for k in ('size', 'sha256')},
                          on_create=lambda path: _register(path, tracked))
                _transfer(target, expected={k: asset[k] for k in ('size', 'sha256')})
            manifest = dict(schema_version=SCHEMA, stage='compiled',
                            project=self.project, project_sha256=ts._hash(self._project),
                            plan=plan, plan_sha256=ts._hash(plan))
            pending = directory / '.manifest.pending'
            data = ts.canonical_json(manifest)
            if len(data) > MAX_MANIFEST:
                raise ValueError('Manifest size budget exceeded')
            _same_directory(directory, identity)
            with pending.open('xb') as stream:
                _register(pending, tracked)
                stream.write(data); stream.flush(); os.fsync(stream.fileno())
            manifest_path = directory / 'manifest.json'
            # Hard-link publication is atomic and fails if another writer won.
            _same_directory(directory, identity)
            os.link(pending, manifest_path)
            _register(manifest_path, tracked)
            pending.unlink()
            return manifest_path
        except BaseException:
            _same_directory(directory, identity)
            _remove_registered(tracked)
            directory.rmdir()
            raise

    @classmethod
    @_bounded
    def load(cls, manifest_path):
        """Reinspect/recompile portable relative assets; never restore acceptance."""
        path = _path(manifest_path)
        value = _json(path)
        _closed(value, ('schema_version', 'stage', 'project', 'project_sha256', 'plan', 'plan_sha256'))
        if value['schema_version'] != SCHEMA or value['stage'] != 'compiled':
            raise ValueError('Unsupported snapshot version/stage; keep original for recovery')
        p = value['project']
        if ts._hash(p) != value['project_sha256'] or ts._hash(value['plan']) != value['plan_sha256']:
            raise ValueError('Snapshot hash mismatch')
        # Reject link/path/size tamper before any decoder opens saved inputs.
        qt._project(p, path.parent, check_assets=False)
        for asset in p['assets'].values():
            source = ts._asset_file(path.parent, asset['path'], '$.assets')
            _transfer(source, expected={k: asset[k] for k in ('size', 'sha256')})
        # Validate at the saved root BEFORE relocating names in create().
        evidence = qm.inspect_quick_assets(p, asset_root=path.parent, total_timeout_s=_remaining())
        plan = qt.compile_quick_project(p, asset_root=path.parent, media_evidence=evidence)
        if ts.canonical_json(plan) != ts.canonical_json(value['plan']):
            raise ValueError('Compiler/profile/asset changed; original snapshot preserved')
        return cls.create(p, asset_root=path.parent)

    @_bounded
    def render(self):
        """Run production renderer and issue an in-memory revision-bound receipt."""
        self._receipt = self._review = None
        plan = self._compile()
        output = self._root / ('render-' + os.urandom(12).hex() + '.mp4')
        result = qr.render_quick_plan(plan, output, asset_root=self._root, project=self.project,
                                      total_timeout_s=_remaining())
        _register(output, self._owned)
        if ts._hash(self._compile()) != ts._hash(plan):
            raise ValueError('Stale render completion')
        binding = _transfer(output)
        if binding['sha256'] != result['output_sha256'] or result['plan_sha256'] != ts._hash(plan):
            raise ValueError('Renderer result mismatch')
        self._receipt = dict(revision=self._project['revision'], project_sha256=ts._hash(self._project),
                             plan_sha256=ts._hash(plan), output=binding, result=result)
        return self.receipt

    def _verified(self):
        try:
            plan = self._compile()
            r = self._receipt
            if not r or r['revision'] != self._project['revision'] or r['project_sha256'] != ts._hash(self._project) or r['plan_sha256'] != ts._hash(plan):
                raise ValueError('Render missing or stale')
            _transfer(Path(r['result']['output']), expected=r['output'])
            _, font = tm.font_evidence()
            if font != r['result']['font']:
                raise ValueError('Font evidence changed')
            return r
        except BaseException:
            self._review = self._receipt = None
            raise

    @_bounded
    def mark_reviewed(self):
        """Explicit user action acknowledgment; does NOT attest playback/Qt viewing."""
        r = self._verified()
        self._review = ts._hash(r)

    @_bounded
    def export(self, destination):
        """Copy exact reviewed bytes atomically; no overwrite policy is supported."""
        r = self._verified()
        if self._review != ts._hash(r):
            raise ValueError('Explicit user review required')
        destination = _path(destination)
        if destination.suffix.lower() != '.mp4':
            raise ValueError('Export requires MP4')
        # Includes original import locations and current private inputs/output.
        for source in self._sources + [self._root / a['path'] for a in self._project['assets'].values()] + [Path(r['result']['output'])]:
            if destination == source or (destination.exists() and source.exists() and os.path.samefile(destination, source)):
                raise ValueError('Export aliases source or private artifact')
        if destination.exists():
            raise FileExistsError(destination)
        _reserve(destination.parent, r['output']['size'])
        parent_identity = _directory_stamp(destination.parent)
        fd, name = tempfile.mkstemp(prefix='.quick-export-', dir=destination.parent)
        os.close(fd)
        pending = Path(name)
        pending.unlink()
        tracked = []
        try:
            _transfer(Path(r['result']['output']), pending, expected=r['output'],
                      on_create=lambda path: _register(path, tracked))
            self._verified()
            _transfer(pending, expected=r['output'])
            _same_directory(destination.parent, parent_identity)
            os.link(pending, destination)  # atomic no-clobber publication
        finally:
            _same_directory(destination.parent, parent_identity)
            _remove_registered(tracked)
        return destination

    def cleanup(self):
        """Delete only registered app-owned files; refuse replaced roots/symlinks.

        Unknown files/directories are never recursively deleted. Close only after
        synchronous operations finish; no background workers exist in this API.
        """
        if self._closed:
            return
        self._alive()
        _remove_registered(self._owned)
        self._root.rmdir()
        self._closed = True
        self._receipt = self._review = None
