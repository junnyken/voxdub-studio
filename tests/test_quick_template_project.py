"""QT3 core lifecycle only: deterministic local fixtures, no GUI/provider calls."""
import copy
import hashlib
import json
import os
from pathlib import Path
import wave
import subprocess

import pytest
from PIL import Image

from autodub import template_media as tm
from autodub import quick_template as qt
from autodub import quick_template_project as lifecycle
from autodub.quick_template_project import QuickTemplateProject as Draft


def fixture(root, *, wav=False, video=False):
    Image.new('RGB', (120, 200), (30, 80, 140)).save(root / 'original.png')
    p = dict(schema_version='voxdub.quick-project.v1', revision=0,
             profile=dict(id='product-clean', version=1, sha256=qt.PROFILE_HASHES['product-clean']),
             media=['one'], assets={}, text={}, brand={},
             edits={'one': {'duration_frames': 6}}, audio={'mode': 'none'})
    def add(key, name, kind):
        data = (root / name).read_bytes()
        p['assets'][key] = dict(path=name, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                               kind=kind, declaration=dict(source='local test generator', owner='test author',
                               license='test fixture owned', consent=True, ai_origin=False))
    add('one', 'original.png', 'image')
    if video:
        subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                        'color=c=red:s=120x200:r=30:d=0.2', '-c:v', 'libx264',
                        '-threads', '1', '-pix_fmt', 'yuv420p', str(root / 'original.mp4')],
                       check=True, capture_output=True, timeout=20)
        add('clip', 'original.mp4', 'video')
        p['media'].append('clip'); p['edits']['clip'] = {'duration_frames': 6}
    if wav:
        with wave.open(str(root / 'original.wav'), 'wb') as w:
            w.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            w.writeframes(b'\x00\x01' * 800)
        add('voice', 'original.wav', 'voice')
        p['audio'] = {'mode': 'wav', 'asset': 'voice'}
    return p


@pytest.fixture
def draft(tmp_path):
    d = Draft.create(fixture(tmp_path), asset_root=tmp_path)
    yield d
    if not d._closed:
        d.cleanup()


def test_save_load_relative_preserves_selection_text_wav_rights(tmp_path):
    p = fixture(tmp_path, wav=True)
    # Ordered media intentionally differs from canonical asset object order.
    p['assets']['two'] = copy.deepcopy(p['assets']['one'])
    p['media'] = ['two', 'one']
    p['edits']['two'] = {'duration_frames': 6, 'fit': 'cover', 'focal_x': .2}
    p['text'] = {'headline': 'Xin chào'}
    originals = {f.name: f.read_bytes() for f in tmp_path.iterdir()}
    d = Draft.create(p, asset_root=tmp_path)
    try:
        saved = d.save_as(tmp_path / 'saved')
        m = json.loads(saved.read_text())
        assert m['stage'] == 'compiled'
        assert set(m) == {'schema_version', 'stage', 'project', 'project_sha256', 'plan', 'plan_sha256'}
        assert all(not Path(a['path']).is_absolute() for a in m['project']['assets'].values())
        reopened = Draft.load(saved)
        try:
            for key in ('media', 'text', 'edits', 'audio', 'brand', 'profile'):
                assert reopened.project[key] == p[key]
            for key in p['assets']:
                assert reopened.project['assets'][key]['declaration'] == p['assets'][key]['declaration']
            assert reopened.receipt is None
            with pytest.raises(ValueError, match='missing or stale'):
                reopened.mark_reviewed()
            reopened.save_as(tmp_path / 'again')
        finally:
            reopened.cleanup()
    finally:
        d.cleanup()
    assert all((tmp_path / name).read_bytes() == data for name, data in originals.items())


def test_real_render_review_export_edit_reopen_tamper(tmp_path, monkeypatch):
    p = fixture(tmp_path, wav=True, video=True)
    original = (tmp_path / 'original.png').read_bytes()
    d = Draft.create(p, asset_root=tmp_path)
    try:
        r = d.render()
        assert r['revision'] == 0 and r['result']['total_frames'] == 12
        assert r['project_sha256'] == lifecycle.ts._hash(d.project)
        assert r['plan_sha256'] == r['result']['plan_sha256']
        assert r['output']['size'] == Path(r['result']['output']).stat().st_size
        assert r['result']['font']['sha256']
        assert r['result']['assets']['tool_versions']['ffmpeg']
        with pytest.raises(ValueError, match='review required'):
            d.export(tmp_path / 'export.mp4')
        d.mark_reviewed()
        with pytest.raises(ValueError, match='aliases'):
            d.export(tmp_path / 'original.mp4')
        with pytest.raises(ValueError, match='aliases'):
            d.export(Path(r['result']['output']))
        (tmp_path / 'alias.mp4').symlink_to(tmp_path / 'original.mp4')
        with pytest.raises(tm.TemplateMediaError, match='Symlink'):
            d.export(tmp_path / 'alias.mp4')
        out = d.export(tmp_path / 'export.mp4')
        assert out.read_bytes() == Path(r['result']['output']).read_bytes()
        assert hashlib.sha256(out.read_bytes()).hexdigest() == r['output']['sha256']
        with pytest.raises(FileExistsError):
            d.export(out)
        real_link = lifecycle.os.link
        raced = tmp_path / 'raced.mp4'
        def racing_link(source, destination):
            Path(destination).write_bytes(b'concurrent user file')
            return real_link(source, destination)
        with monkeypatch.context() as m:
            m.setattr(lifecycle.os, 'link', racing_link)
            with pytest.raises(FileExistsError):
                d.export(raced)
        assert raced.read_bytes() == b'concurrent user file'
        assert not list(tmp_path.glob('.quick-export-*'))
        snap = d.save_as(tmp_path / 'saved')
        reopened = Draft.load(snap)
        try:
            assert reopened.receipt is None
            with pytest.raises(ValueError):
                reopened.export(tmp_path / 'reopened.mp4')
        finally:
            reopened.cleanup()
        # A forged detached receipt cannot change internal approval/binding.
        r['output']['sha256'] = '0' * 64
        assert d.receipt['output']['sha256'] != r['output']['sha256']
        Path(d.receipt['result']['output']).write_bytes(b'tampered')
        with pytest.raises(ValueError):
            d.export(tmp_path / 'tampered.mp4')
        assert d.receipt is None and d._review is None
        assert not (tmp_path / 'tampered.mp4').exists()
        # Editing invalidates a prior binding even when assets remain the same.
        d._receipt = {'old': True}; d._review = 'old'
        changed = d.project; changed['text'] = {'cta': 'Hôm nay'}
        d.edit(changed)
        assert d.project['revision'] == 1 and d.receipt is None and d._review is None
    finally:
        d.cleanup()
    assert (tmp_path / 'original.png').read_bytes() == original


@pytest.mark.parametrize('mutation', ['asset', 'hash', 'version', 'approval', 'traversal', 'duplicate', 'compiler'])
def test_load_rejects_tamper_preserves_saved_bytes(tmp_path, draft, mutation):
    path = draft.save_as(tmp_path / 'saved')
    value = json.loads(path.read_text())
    if mutation == 'asset':
        (path.parent / value['project']['assets']['one']['path']).write_bytes(b'wrong')
    elif mutation == 'hash':
        value['project_sha256'] = '0' * 64
    elif mutation == 'version':
        value['schema_version'] = 'voxdub.quick-snapshot.v99'
    elif mutation == 'compiler':
        value['plan']['compiler_sha256'] = '0' * 64
        value['plan_sha256'] = lifecycle.ts._hash(value['plan'])
    elif mutation == 'approval':
        value['human_reviewed'] = True
    elif mutation == 'traversal':
        value['project']['assets']['one']['path'] = '../original.png'
        value['project_sha256'] = lifecycle.ts._hash(value['project'])
    if mutation != 'asset':
        path.write_text(json.dumps(value))
    if mutation == 'duplicate':
        path.write_text('{"stage":"compiled",' + path.read_text()[1:])
    before = path.read_bytes()
    with pytest.raises((ValueError, OSError, tm.TemplateMediaError)):
        Draft.load(path)
    assert path.read_bytes() == before


@pytest.mark.parametrize('kind', ['symlink', 'parent_symlink', 'hardlink', 'size', 'rights', 'absolute'])
def test_import_defenses(tmp_path, kind):
    p = fixture(tmp_path)
    a = p['assets']['one']
    if kind == 'symlink':
        (tmp_path / 'link.png').symlink_to(tmp_path / 'original.png'); a['path'] = 'link.png'
    elif kind == 'parent_symlink':
        (tmp_path / 'link').symlink_to(tmp_path, target_is_directory=True); a['path'] = 'link/original.png'
    elif kind == 'hardlink':
        os.link(tmp_path / 'original.png', tmp_path / 'hard.png'); a['path'] = 'hard.png'
    elif kind == 'size':
        a['size'] += 1
    elif kind == 'rights':
        a['declaration']['consent'] = False
    else:
        a['path'] = str(tmp_path / 'original.png')
    with pytest.raises((ValueError, OSError, tm.TemplateMediaError)):
        Draft.create(p, asset_root=tmp_path)
    assert (tmp_path / 'original.png').exists()


def test_save_no_clobber_and_failure_recovery(tmp_path, draft, monkeypatch):
    existing = tmp_path / 'existing'; existing.mkdir(); (existing / 'user').write_text('keep')
    with pytest.raises(FileExistsError):
        draft.save_as(existing)
    assert (existing / 'user').read_text() == 'keep'
    original_transfer = lifecycle._transfer
    def fail_copy(source, target=None, **kwargs):
        if target is not None:
            target.write_bytes(b'partial')
            if kwargs.get('on_create'):
                kwargs['on_create'](target)
            raise OSError('simulated disk failure')
        return original_transfer(source, target, **kwargs)
    with monkeypatch.context() as m:
        m.setattr(lifecycle, '_transfer', fail_copy)
        with pytest.raises(OSError, match='disk failure'):
            draft.save_as(tmp_path / 'failed')
    assert not (tmp_path / 'failed').exists()
    assert draft.save_as(tmp_path / 'retry').is_file()


def test_disk_preflight_and_failed_edit(tmp_path, draft, monkeypatch):
    p = draft.project
    bad = draft.project; bad['media'] = []
    with pytest.raises(ValueError):
        draft.edit(bad)
    assert draft.project == p
    import shutil
    with monkeypatch.context() as m:
        m.setattr(shutil, 'disk_usage', lambda _: type('Usage', (), {'free': 0})())
        with pytest.raises((ValueError, tm.TemplateMediaError), match='disk budget'):
            draft.save_as(tmp_path / 'lowdisk')
    assert not (tmp_path / 'lowdisk').exists()


def test_cleanup_boundaries(tmp_path, draft):
    root = draft.asset_root
    source = tmp_path / 'source'; source.write_text('keep')
    link = root / 'foreign'; link.symlink_to(source)
    with pytest.raises(OSError):
        draft.cleanup()  # unknown entry prevents rmdir; never follows/deletes it
    assert source.read_text() == 'keep' and link.is_symlink()
    link.unlink()
    draft.cleanup(); draft.cleanup()
    assert not root.exists() and source.exists()


def test_cleanup_refuses_replaced_root(tmp_path, draft):
    root = draft.asset_root
    moved = root.with_name(root.name + '-moved')
    root.rename(moved)
    root.symlink_to(tmp_path, target_is_directory=True)
    try:
        with pytest.raises(ValueError):
            draft.cleanup()
        assert tmp_path.is_dir()
    finally:
        root.unlink(); moved.rename(root)


def test_private_asset_tamper_resets_review(draft):
    draft._receipt = {'old': True}; draft._review = 'old'
    asset = draft.asset_root / draft.project['assets']['one']['path']
    asset.write_bytes(b'tamper')
    with pytest.raises(ValueError):
        draft.mark_reviewed()
    assert draft.receipt is None and draft._review is None


def test_import_partial_failure_cleans_owned_temp(tmp_path, monkeypatch):
    p = fixture(tmp_path)
    roots = []
    original_mkdtemp = lifecycle.tempfile.mkdtemp
    def capture(**kwargs):
        name = original_mkdtemp(**kwargs); roots.append(Path(name)); return name
    def fail(source, target=None, **kwargs):
        if target is not None:
            target.write_bytes(b'partial')
            if kwargs.get('on_create'):
                kwargs['on_create'](target)
        raise OSError('copy failed')
    with monkeypatch.context() as m:
        m.setattr(lifecycle.tempfile, 'mkdtemp', capture)
        m.setattr(lifecycle, '_transfer', fail)
        with pytest.raises(OSError, match='copy failed'):
            Draft.create(p, asset_root=tmp_path)
    assert roots and all(not root.exists() for root in roots)
    assert (tmp_path / 'original.png').exists()


def test_saved_hardlink_rejected_before_decode(tmp_path, draft, monkeypatch):
    path = draft.save_as(tmp_path / 'saved')
    asset = path.parent / draft.project['assets']['one']['path']
    os.link(asset, tmp_path / 'outside.png')
    def forbidden(*args, **kwargs):
        pytest.fail('decoder must not inspect hardlinked saved inputs')
    monkeypatch.setattr(lifecycle.qm, 'inspect_quick_assets', forbidden)
    with pytest.raises(ValueError, match='hardlinked'):
        Draft.load(path)


def test_render_failure_clears_previous_receipt(draft, monkeypatch):
    draft._receipt = {'old': True}; draft._review = 'old'
    def fail(*args, **kwargs):
        raise OSError('renderer failed')
    monkeypatch.setattr(lifecycle.qr, 'render_quick_plan', fail)
    with pytest.raises(OSError, match='renderer failed'):
        draft.render()
    assert draft.receipt is None and draft._review is None


def test_copy_detects_source_change_and_deadline(tmp_path, monkeypatch):
    source = tmp_path / 'data'; source.write_bytes(b'bounded data')
    with pytest.raises(ValueError, match='hash/size'):
        lifecycle._transfer(source, tmp_path / 'copy', expected={'size': 12, 'sha256': '0' * 64})
    assert source.read_bytes() == b'bounded data'
    ticks = iter([0, 100])
    monkeypatch.setattr(lifecycle.time, 'monotonic', lambda: next(ticks))
    with pytest.raises(ValueError, match='deadline'):
        lifecycle._transfer(source)


def test_cleanup_refuses_substituted_owned_file(tmp_path, draft):
    asset = draft.asset_root / draft.project['assets']['one']['path']
    held = tmp_path / 'held.png'
    asset.rename(held)
    asset.write_text('user replacement')
    try:
        with pytest.raises(ValueError, match='replaced'):
            draft.cleanup()
        assert asset.read_text() == 'user replacement'
    finally:
        asset.unlink(); held.rename(asset)


@pytest.mark.parametrize('changed_authority', [None, 'handle', 'path'])
def test_transfer_ctime_is_compared_within_authority(tmp_path, monkeypatch, changed_authority):
    from types import SimpleNamespace

    source = tmp_path / 'data'
    data = b'stable Windows fixture'
    source.write_bytes(data)
    real_fstat = lifecycle.os.fstat
    real_regular = lifecycle._regular
    calls = {'handle': 0, 'path': 0}

    def snapshot(info, authority):
        calls[authority] += 1
        fields = {name: getattr(info, name) for name in
                  ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_nlink')}
        # Reproduce Windows 3.12: each authority is stable but ctime differs.
        fields['st_ctime_ns'] = 100 if authority == 'path' else 200
        if changed_authority == authority and calls[authority] == 2:
            fields['st_ctime_ns'] += 1
        return SimpleNamespace(**fields)

    monkeypatch.setattr(lifecycle.os, 'fstat', lambda fd: snapshot(real_fstat(fd), 'handle'))
    monkeypatch.setattr(lifecycle, '_regular', lambda path: snapshot(real_regular(path), 'path'))
    target = tmp_path / 'copy'
    if changed_authority:
        message = 'Source changed' if changed_authority == 'handle' else 'Source path changed'
        with pytest.raises(ValueError, match=message):
            lifecycle._transfer(source, target)
    else:
        assert lifecycle._transfer(source, target) == {
            'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        assert target.read_bytes() == data
    assert source.read_bytes() == data


@pytest.mark.parametrize('field', ['st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_nlink'])
def test_transfer_rejects_cross_authority_stable_field_change(tmp_path, monkeypatch, field):
    from types import SimpleNamespace

    source = tmp_path / 'data'
    source.write_bytes(b'bounded data')
    real_fstat = lifecycle.os.fstat

    def changed(fd):
        info = real_fstat(fd)
        fields = {name: getattr(info, name) for name in
                  ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_nlink', 'st_ctime_ns')}
        fields[field] += 1
        return SimpleNamespace(**fields)

    monkeypatch.setattr(lifecycle.os, 'fstat', changed)
    with pytest.raises(ValueError, match='Source replaced before copy'):
        lifecycle._transfer(source, tmp_path / 'copy')
    assert not (tmp_path / 'copy').exists()
