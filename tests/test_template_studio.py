"""T1 declaration/compiler tests: fixture bytes are deliberately NOT media evidence."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from autodub import template_studio as ts


def project(tmp_path, name='product-focus', extras=False):
    template = ts.load_template(name)
    bindings, assets = {}, {}
    for slot in template['slots']:
        key, kind = slot['id'], slot['kind']
        if kind == 'text':
            bindings[key] = 'Tiếng Việt: \' thử\nNội dung'
            continue
        if not slot['required'] and not extras:
            continue
        suffix = '.wav' if kind == 'voice' else '.png'
        data = ('not-probed-' + key).encode()
        (tmp_path / (key + suffix)).write_bytes(data)
        bindings[key] = key
        assets[key] = {'path': key + suffix, 'sha256': hashlib.sha256(data).hexdigest(),
                       'kind': 'image' if kind == 'media' else kind,
                       'size': len(data), 'declaration': {'source': 'local', 'owner': 'tester',
                       'license': 'declared only', 'consent': True, 'ai_origin': False}}
    return {'schema_version': 'voxdub.template-project.v1',
            'template': {'id': name, 'version': 1, 'sha256': hashlib.sha256(
                (ts.TEMPLATE_DIR / (name + '.json')).read_bytes()).hexdigest()},
            'duration_seconds': 1, 'bindings': bindings, 'assets': assets,
            'brand': {'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'},
            'voice': {'snapshot_version': 1, 'mode': 'file', 'asset': 'voice'} if extras else
                     {'snapshot_version': 1, 'mode': 'none'}}


def rejected(code, fn):
    with pytest.raises(ts.TemplateStudioError) as exc:
        fn()
    assert exc.value.code == code
    assert exc.value.path
    return exc.value


@pytest.mark.parametrize('name', ['product-focus', 'service-steps', 'announcement'])
def test_compile_deterministic_order_and_roundtrip(tmp_path, name):
    p = project(tmp_path, name)
    plan = ts.compile_project(p, tmp_path)
    reverse = copy.deepcopy(p)
    reverse['bindings'] = dict(reversed(list(p['bindings'].items())))
    assert ts.canonical_json(plan) == ts.canonical_json(ts.compile_project(reverse, tmp_path))
    assert [s['media_asset'] for s in plan['scenes']] == ['media'+str(i+1) for i in range(len(plan['scenes']))]
    assert sum(s['duration_frames'] for s in plan['scenes']) == 30
    assert plan['scenes'][0]['start_frame'] == 0
    assert plan['media_evidence'] == 'unprobed-declarations'
    assert plan['schema_version'] == ts.PLAN_VERSION
    path = tmp_path / 'snapshot.json'
    saved = ts.save_snapshot(p, path, tmp_path)
    assert saved == ts.load_snapshot(path, tmp_path)
    p['brand']['color_id'] = 'purple'
    assert saved['project']['brand']['color_id'] == 'indigo'
    assert set(saved) == {'schema_version', 'project', 'plan', 'plan_sha256', 'stage', 'snapshot_sha256'}
    assert saved['stage'] == 'compiled'


def test_catalog_detached_and_frame_allocation(tmp_path):
    assert len(ts.list_templates()) == 3
    t = ts.load_template('product-focus')
    t['version'] = 100
    assert ts.load_template('product-focus')['version'] == 1
    p = project(tmp_path)
    for seconds in [1, 2, 59, 60]:
        p['duration_seconds'] = seconds
        plan = ts.compile_project(p, tmp_path)
        assert plan['total_frames'] == seconds * 30
        assert sum(s['duration_frames'] for s in plan['scenes']) == seconds * 30


@pytest.mark.parametrize(('key', 'value', 'code'), [
    ('schema_version', 'voxdub.template-project.v2', 'UNSUPPORTED_VALUE'),
    ('unknown', 'filter', 'UNKNOWN_FIELD'), ('duration_seconds', True, 'INVALID_TYPE'),
    ('duration_seconds', 1.5, 'INVALID_TYPE'), ('duration_seconds', 0, 'OUT_OF_RANGE'),
    ('duration_seconds', 61, 'OUT_OF_RANGE'), ('duration_seconds', 10**400, 'OUT_OF_RANGE'),
    ('duration_seconds', float('nan'), 'INVALID_TYPE'),
    ('duration_seconds', float('inf'), 'INVALID_TYPE'),
])
def test_invalid_top_fields(tmp_path, key, value, code):
    p = project(tmp_path)
    p[key] = value
    rejected(code, lambda: ts.compile_project(p, tmp_path))


@pytest.mark.parametrize(('target', 'key', 'value', 'code'), [
    ('template', 'version', True, 'UNSUPPORTED_VALUE'),
    ('template', 'version', 2, 'UNSUPPORTED_VALUE'),
    ('brand', 'snapshot_version', 2, 'UNSUPPORTED_VALUE'),
    ('brand', 'font_id', '/arbitrary.ttf', 'UNSUPPORTED_VALUE'),
    ('brand', 'filter', 'drawtext', 'UNKNOWN_FIELD'),
    ('voice', 'mode', 'tts', 'UNSUPPORTED_VALUE'),
    ('bindings', 'script', 'exec', 'UNKNOWN_SLOT'),
    ('bindings', 'title', True, 'INVALID_TYPE'),
    ('bindings', 'title', '  \n ', 'BLANK_TEXT'),
    ('bindings', 'title', 'a'*81, 'TEXT_OVERFLOW'),
    ('bindings', 'title', 'a\nb\nc\nd', 'TEXT_OVERFLOW'),
    ('bindings', 'cta', 'a'*121, 'TEXT_OVERFLOW'),
    ('bindings', 'logo', 'missing', 'MISSING_ASSET'),
])
def test_nested_rejections(tmp_path, target, key, value, code):
    p = project(tmp_path)
    p[target][key] = value
    rejected(code, lambda: ts.compile_project(p, tmp_path))


@pytest.mark.parametrize('path', ['../a.png', '/a.png', 'https://x/a.png', 'a/../b.png',
                                  './a.png', 'a//b.png', 'C:\\a.png', 'a\\b.png'])
def test_bad_paths(tmp_path, path):
    p = project(tmp_path)
    p['assets']['media1']['path'] = path
    rejected('UNSAFE_PATH', lambda: ts.compile_project(p, tmp_path))


def test_symlink_and_asset_changes(tmp_path):
    p = project(tmp_path)
    (tmp_path / 'link.png').symlink_to(tmp_path / 'media1.png')
    p['assets']['media1']['path'] = 'link.png'
    rejected('UNSAFE_PATH', lambda: ts.compile_project(p, tmp_path))
    p['assets']['media1']['path'] = 'media1.png'
    (tmp_path / 'media1.png').write_bytes(b'changed')
    rejected('ASSET_CHANGED', lambda: ts.compile_project(p, tmp_path))
    (tmp_path / 'media1.png').unlink()
    rejected('ASSET_PATH', lambda: ts.compile_project(p, tmp_path))


@pytest.mark.parametrize('value', [float('nan'), float('inf'), -1, 10**400, True])
def test_untrusted_metadata_numeric_limits(tmp_path, value):
    p = project(tmp_path)
    p['assets']['media1']['declared_metadata'] = {'duration': value}
    rejected('INVALID_TYPE' if value is True else 'OUT_OF_RANGE', lambda: ts.compile_project(p, tmp_path))


def test_metadata_never_probe_and_all_missing_capabilities(tmp_path):
    p = project(tmp_path, extras=True)
    p['assets']['media1']['declared_metadata'] = {'codec': 'h264', 'alpha': True}
    plan = ts.compile_project(p, tmp_path)
    assert plan['media_evidence'] == 'unprobed-declarations'
    assert plan['required_capabilities'] == sorted(ts.CAPABILITIES)
    output = tmp_path / 'out.mp4'
    exc = rejected('MISSING_RENDERER_CAPABILITIES', lambda: ts.prepare_render(p, output, asset_root=tmp_path))
    for capability in ts.CAPABILITIES:
        assert capability in exc.message
    assert not output.exists()
    path = tmp_path / 'p.json'
    snapshot = ts.save_snapshot(p, path, tmp_path)
    p['voice']['asset'] = 'different'
    assert snapshot['project']['voice']['asset'] == 'voice'


def test_tamper_stale_and_asset_reopen(tmp_path):
    p = project(tmp_path)
    path = tmp_path / 'p.json'
    snap = ts.save_snapshot(p, path, tmp_path)
    snap['project']['brand']['color_id'] = 'purple'
    path.write_text(json.dumps(snap))
    rejected('SNAPSHOT_TAMPERED', lambda: ts.load_snapshot(path, tmp_path))
    snap['snapshot_sha256'] = ts._hash({k: v for k, v in snap.items() if k != 'snapshot_sha256'})
    path.write_text(json.dumps(snap))
    rejected('STALE_COMPILE', lambda: ts.load_snapshot(path, tmp_path))
    ts.save_snapshot(p, path, tmp_path)
    (tmp_path / 'media1.png').write_bytes(b'different')
    rejected('ASSET_CHANGED', lambda: ts.load_snapshot(path, tmp_path))


@pytest.mark.parametrize('change', ['version', 'capability', 'unknown', 'bytes'])
def test_template_change_blocks_reopen(tmp_path, monkeypatch, change):
    p = project(tmp_path)
    path = tmp_path / 'p.json'
    ts.save_snapshot(p, path, tmp_path)
    directory = tmp_path / 'templates'
    directory.mkdir()
    t = ts.load_template('product-focus')
    if change == 'version':
        t['version'] = 2
    elif change == 'capability':
        t['required_capabilities'].append('arbitrary-filter')
    elif change == 'unknown':
        t['script'] = 'shell'
    (directory / 'product-focus.json').write_text(json.dumps(t))
    monkeypatch.setattr(ts, 'TEMPLATE_DIR', directory)
    rejected('TEMPLATE_CHANGED' if change == 'bytes' else 'INVALID_TEMPLATE',
             lambda: ts.load_snapshot(path, tmp_path))


def test_failed_atomic_save_keeps_previous(tmp_path, monkeypatch):
    p = project(tmp_path)
    path = tmp_path / 'p.json'
    ts.save_snapshot(p, path, tmp_path)
    prior = path.read_bytes()
    import os
    def fail(*args):
        raise OSError('replace failed')
    monkeypatch.setattr(os, 'replace', fail)
    p['duration_seconds'] = 2
    rejected('SAVE_FAILED', lambda: ts.save_snapshot(p, path, tmp_path))
    assert path.read_bytes() == prior
    assert ts.load_snapshot(path, tmp_path)['project']['duration_seconds'] == 1
    assert sorted(x.name for x in tmp_path.glob('*.json')) == ['p.json']


def test_missing_extra_wrong_assets_and_voice(tmp_path):
    p = project(tmp_path)
    del p['bindings']['media1']
    rejected('MISSING_SLOT', lambda: ts.compile_project(p, tmp_path))
    p = project(tmp_path)
    p['assets']['media1']['kind'] = 'video'
    rejected('ASSET_KIND', lambda: ts.compile_project(p, tmp_path))
    p = project(tmp_path)
    p['assets']['extra'] = copy.deepcopy(p['assets']['media1'])
    rejected('UNUSED_ASSET', lambda: ts.compile_project(p, tmp_path))
    p = project(tmp_path)
    p['voice']['asset'] = 'media1'
    rejected('VOICE_MISMATCH', lambda: ts.compile_project(p, tmp_path))
    p = project(tmp_path, 'service-steps')
    p['bindings']['step2'] = 'x'*161
    rejected('TEXT_OVERFLOW', lambda: ts.compile_project(p, tmp_path))


def test_json_nan_duplicate_and_unknown_snapshot(tmp_path):
    rejected('INVALID_JSON', lambda: ts.canonical_json({'a': float('nan')}))
    path = tmp_path / 'snapshot.json'
    path.write_text('{"a":1,"a":2}')
    rejected('DUPLICATE_KEY', lambda: ts.load_snapshot(path, tmp_path))
    path.write_text('{"a":NaN}')
    rejected('INVALID_JSON', lambda: ts.load_snapshot(path, tmp_path))
    path.write_text('{"stage":"exported"}')
    rejected('INVALID_SNAPSHOT', lambda: ts.load_snapshot(path, tmp_path))


@pytest.mark.parametrize(('key', 'value', 'code'), [
    ('size', True, 'INVALID_TYPE'), ('size', 0, 'OUT_OF_RANGE'),
    ('sha256', 'not-a-hash', 'INVALID_FORMAT'),
    ('probed_codec', 'h264', 'UNKNOWN_FIELD'),
    ('safe', True, 'UNKNOWN_FIELD'),
])
def test_asset_fields_fail_closed(tmp_path, key, value, code):
    p = project(tmp_path)
    p['assets']['media1'][key] = value
    rejected(code, lambda: ts.compile_project(p, tmp_path))


def test_outside_symlink_directory(tmp_path):
    root = tmp_path / 'assets'
    root.mkdir()
    p = project(root)
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'media1.png').write_bytes((root / 'media1.png').read_bytes())
    (root / 'linked').symlink_to(outside, target_is_directory=True)
    p['assets']['media1']['path'] = 'linked/media1.png'
    rejected('UNSAFE_PATH', lambda: ts.compile_project(p, root))


def test_compiler_version_changed_is_stale(tmp_path, monkeypatch):
    p = project(tmp_path)
    path = tmp_path / 'snapshot.json'
    ts.save_snapshot(p, path, tmp_path)
    monkeypatch.setattr(ts, 'COMPILER_VERSION', 'voxdub.template-compiler.v2')
    rejected('STALE_COMPILE', lambda: ts.load_snapshot(path, tmp_path))


def test_invalid_save_preserves_previous(tmp_path):
    p = project(tmp_path)
    path = tmp_path / 'snapshot.json'
    ts.save_snapshot(p, path, tmp_path)
    previous = path.read_bytes()
    p['brand']['snapshot_version'] = 2
    rejected('UNSUPPORTED_VALUE', lambda: ts.save_snapshot(p, path, tmp_path))
    assert path.read_bytes() == previous
