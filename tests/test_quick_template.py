"""QT1a: real inspection fixtures and explicitly synthetic compiler evidence."""
import copy
import hashlib
from pathlib import Path
import shutil
import subprocess
import wave

import pytest
from PIL import Image

from autodub import quick_template as qt
from autodub import quick_template_media as qm
from autodub import template_studio as ts
from autodub.template_media import TemplateMediaError


@pytest.fixture
def project(tmp_path):
    Image.new('RGB', (64, 96), 'blue').save(tmp_path / 'one.png')
    def asset(name, kind):
        raw = (tmp_path / name).read_bytes()
        return dict(path=name, sha256=hashlib.sha256(raw).hexdigest(), size=len(raw), kind=kind,
                    declaration=dict(source='local fixture', owner='test author', license='owned', consent=True, ai_origin=False))
    p = dict(schema_version='voxdub.quick-project.v1', revision=0,
             profile=dict(id='product-clean', version=1, sha256=qt.PROFILE_SHA256),
             media=['one'], assets={'one': asset('one.png', 'image')}, text={}, brand={}, edits={}, audio={'mode': 'none'})
    return p, tmp_path, asset


def synthetic(p, frames=120, samples=48000):
    """Compiler-only synthetic values; never represented as real inspection."""
    assets = {}
    for key, a in p['assets'].items():
        e = dict(sha256=a['sha256'], kind=a['kind'], width=64, height=96, probe={})
        if a['kind'] == 'video': e['usable_frames_30'] = frames
        if a['kind'] == 'voice': e.update(width=0, height=0, audio_samples=samples, sample_rate=48000)
        assets[key] = e
    return dict(schema_version='voxdub.quick-media-evidence.v1', project_sha256=ts._hash(p),
                assets=assets, tool_versions=dict(ffmpeg='synthetic', ffprobe='synthetic'))


def compile(p, root, **kw):
    return qt.compile_quick_project(p, asset_root=root, media_evidence=synthetic(p, **kw))


def test_one_eight_nine_and_determinism(project):
    p, root, _ = project
    one = compile(p, root)
    assert one['total_frames'] == 120 and one['scenes'][0]['text'] == {}
    assert qt.validate_quick_plan(one, p, asset_root=root, media_evidence=synthetic(p)) == one
    assert compile(p, root) == one
    for i in range(1, 8):
        key = f'm{i}'; p['media'].append(key); p['assets'][key] = copy.deepcopy(p['assets']['one'])
    plan = compile(p, root)
    assert plan['total_frames'] == 960
    assert sum(s['duration_frames'] - s['overlap_out_frames'] for s in plan['scenes']) == 960
    assert plan['scenes'][-1]['start_frame'] + plan['scenes'][-1]['duration_frames'] == 960
    p['media'].reverse()
    assert ts._hash(compile(p, root)) != ts._hash(plan)
    p['media'].append('ninth')
    with pytest.raises(ts.TemplateStudioError): compile(p, root)


@pytest.mark.parametrize('mutation', [
    lambda p: p.update(extra=True), lambda p: p.update(revision=True),
    lambda p: p.update(schema_version='unknown'), lambda p: p['profile'].update(version=2),
    lambda p: p['profile'].update(sha256='0'*64),
    lambda p: p['edits'].update(one={'duration_frames': True}),
    lambda p: p['edits'].update(one={'fit': 'cover', 'focal_x': float('nan')}),
    lambda p: p['edits'].update(one={'focal_x': .2}),
    lambda p: p['edits'].update(one={'effect': 'exec'}),
    lambda p: p['assets']['one']['declaration'].update(consent=False),
    lambda p: p['assets']['one']['declaration'].update(ai_origin=True),
    lambda p: p['assets']['one']['declaration'].pop('owner'),
    lambda p: p['media'].append('one'),
    lambda p: p['audio'].update(asset='one'),
    lambda p: p['edits'].update(one={'trim_in_frames': 1}),
    lambda p: p['edits'].update(unknown={}),
])
def test_closed_and_rights_failures(project, mutation):
    p, root, _ = project; mutation(p)
    with pytest.raises(ts.TemplateStudioError): compile(p, root)


@pytest.mark.parametrize('text', [{}, {'headline': '  ', 'cta': None}, {'headline': '\n'}])
def test_blank_optional(project, text):
    p, root, _ = project; p['text'] = text
    assert compile(p, root)['scenes'][0]['text'] == {}


def test_unicode_and_overflow(project):
    p, root, _ = project; p['text'] = {'headline': 'Tiếng Việt'}
    assert compile(p, root)['scenes'][0]['text']['headline'] == 'Tiếng Việt'
    for value in ('x'*81, '\U0010ffff', 'W'*80):
        p['text'] = {'headline': value}
        with pytest.raises((ts.TemplateStudioError, TemplateMediaError)): compile(p, root)


@pytest.mark.parametrize('path', ['../one.png', '/tmp/one.png', 'https://example/a.png', 'a\\one.png'])
def test_paths(project, path):
    p, root, _ = project; p['assets']['one']['path'] = path
    with pytest.raises(ts.TemplateStudioError): compile(p, root)


def test_symlink_and_hash_change(project):
    p, root, _ = project
    (root/'link.png').symlink_to(root/'one.png'); p['assets']['one']['path'] = 'link.png'
    with pytest.raises(ts.TemplateStudioError): compile(p, root)
    p['assets']['one']['path'] = 'one.png'; (root/'one.png').write_bytes(b'changed')
    with pytest.raises(ts.TemplateStudioError): compile(p, root)
    with pytest.raises(TemplateMediaError): qm.inspect_quick_assets(p, asset_root=root)


def video_synthetic(p, root, asset):
    (root/'clip.mp4').write_bytes(b'synthetic compiler fixture, not decoded')
    p['assets']['clip'] = asset('clip.mp4', 'video'); p['media'] = ['clip', 'one']


def test_overlap_handles_trim_and_explicit(project):
    p, root, asset = project; video_synthetic(p, root, asset)
    for frames, overlap in [(120, 0), (125, 5), (200, 12), (1, 0)]:
        plan = compile(p, root, frames=frames)
        scene = plan['scenes'][0]
        assert scene['overlap_out_frames'] == overlap
        assert scene['source_frames'] <= frames
    p['edits'] = {'clip': {'trim_in_frames': 20, 'duration_frames': 110}}
    with pytest.raises(ts.TemplateStudioError): compile(p, root, frames=120)
    p['edits']['clip']['duration_frames'] = 100
    assert compile(p, root, frames=120)['scenes'][0]['source_in_frame'] == 20
    p['edits']['clip']['trim_in_frames'] = 120
    with pytest.raises(ts.TemplateStudioError): compile(p, root, frames=120)


def test_cover_and_total_limit(project):
    p, root, _ = project; p['edits'] = {'one': {'fit': 'cover', 'focal_x': .1}}
    scene = compile(p, root)['scenes'][0]
    assert (scene['focal_x'], scene['focal_y']) == (.1, .5)
    p['media'].append('two'); p['assets']['two'] = copy.deepcopy(p['assets']['one'])
    p['edits'] = {'one': {'duration_frames': 1800}}
    with pytest.raises(ts.TemplateStudioError): compile(p, root)


def add_wav(p, root, asset, samples):
    with wave.open(str(root/'audio.wav'), 'wb') as out:
        out.setparams((1, 2, 48000, 0, 'NONE', 'not compressed'))
        out.writeframes(b'\x01\x01' * samples)
    p['assets']['audio'] = asset('audio.wav', 'voice'); p['audio'] = dict(mode='wav', asset='audio')


@pytest.mark.parametrize('samples,pad', [(48000, True), (192000, False), (192001, None)])
def test_real_wav_policy(project, samples, pad):
    p, root, asset = project; add_wav(p, root, asset, samples)
    e = qm.inspect_quick_assets(p, asset_root=root)
    assert e['assets']['audio']['audio_samples'] == samples
    if pad is None:
        with pytest.raises(ts.TemplateStudioError): qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    else:
        plan = qt.compile_quick_project(p, asset_root=root, media_evidence=e)
        assert plan['audio']['pad_silence'] is pad and plan['audio']['trim'] is False


def ffmpeg(args):
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('FFmpeg/ffprobe unavailable')
    subprocess.run(['ffmpeg', '-v', 'error', '-nostdin', '-y', '-threads', '1'] + args,
                   check=True, capture_output=True, timeout=30)


@pytest.mark.parametrize('vfr', [False, True])
def test_real_mixed_decode(project, vfr):
    p, root, asset = project
    args = ['-f', 'lavfi', '-i', 'testsrc2=size=64x96:rate=30:duration=0.4']
    if vfr: args += ['-vf', "select='not(eq(n,3)+eq(n,7))'", '-fps_mode', 'vfr']
    args += ['-c:v', 'libx264', '-threads', '1', str(root/'clip.mp4')]
    ffmpeg(args)
    p['media'].append('clip'); p['assets']['clip'] = asset('clip.mp4', 'video')
    e = qm.inspect_quick_assets(p, asset_root=root)
    assert 'usable_frames_30' not in e['assets']['one']
    assert e['assets']['clip']['usable_frames_30'] == 12
    assert 'filename' not in e['assets']['clip']['probe']['format']
    plan = qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    assert plan['total_frames'] == 132


def test_real_one_frame(project):
    p, root, asset = project
    ffmpeg(['-f', 'lavfi', '-i', 'color=size=64x96:rate=30', '-frames:v', '1', '-c:v', 'libx264', '-threads', '1', str(root/'clip.mp4')])
    p['media'] = ['clip']; p['assets'] = {'clip': asset('clip.mp4', 'video')}
    e = qm.inspect_quick_assets(p, asset_root=root)
    assert e['assets']['clip']['usable_frames_30'] == 1
    assert qt.compile_quick_project(p, asset_root=root, media_evidence=e)['total_frames'] == 1


def test_evidence_staleness_and_no_execution_boundary(project):
    p, root, _ = project; e = synthetic(p)
    plan = qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    plan['scenes'][0]['duration_frames'] += 1
    with pytest.raises(ts.TemplateStudioError): qt.validate_quick_plan(plan, p, asset_root=root, media_evidence=e)
    p['revision'] += 1
    with pytest.raises(ts.TemplateStudioError): qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    e = synthetic(p); e['assets']['one']['usable_frames_30'] = 30
    with pytest.raises(ts.TemplateStudioError): qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    # No execution entry point: caller evidence cannot invoke render/export in QT1a.
    assert not hasattr(qt, 'render_quick_project')


@pytest.mark.parametrize('value', [True, 0, -1, float('nan')])
def test_bad_budgets(project, value):
    p, root, _ = project
    with pytest.raises(TemplateMediaError): qm.inspect_quick_assets(p, asset_root=root, total_timeout_s=value)


def test_actual_format_and_truncation(project):
    p, root, asset = project
    (root/'fake.mp4').write_bytes((root/'one.png').read_bytes())
    p['media'] = ['fake']; p['assets'] = {'fake': asset('fake.mp4', 'video')}
    with pytest.raises(TemplateMediaError): qm.inspect_quick_assets(p, asset_root=root)
    p['media'] = ['one']; p['assets'] = {'one': asset('one.png', 'image')}
    add_wav(p, root, asset, 48000)
    (root/'audio.wav').write_bytes((root/'audio.wav').read_bytes()[:-100])
    p['assets']['audio'] = asset('audio.wav', 'voice')
    with pytest.raises(TemplateMediaError): qm.inspect_quick_assets(p, asset_root=root)


def test_inspection_timeout_and_disk_budget(project, monkeypatch):
    p, root, _ = project
    with pytest.raises(TemplateMediaError):
        qm.inspect_quick_assets(p, asset_root=root, total_timeout_s=1e-9)
    monkeypatch.setattr(qm.shutil, 'disk_usage', lambda _: type('Disk', (), {'free': 0})())
    with pytest.raises(TemplateMediaError, match='disk budget'):
        qm.inspect_quick_assets(p, asset_root=root)


def test_real_eight_images_inspect_and_stale_hash(project):
    p, root, _ = project
    for i in range(1, 8):
        key = f'm{i}'; p['media'].append(key); p['assets'][key] = copy.deepcopy(p['assets']['one'])
    e = qm.inspect_quick_assets(p, asset_root=root)
    plan = qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    assert len(e['assets']) == len(plan['scenes']) == 8
    assert qt.validate_quick_plan(plan, p, asset_root=root, media_evidence=e) == plan
    Image.new('RGB', (64, 96), 'red').save(root/'one.png')
    with pytest.raises(ts.TemplateStudioError):
        qt.validate_quick_plan(plan, p, asset_root=root, media_evidence=e)


def test_forged_video_evidence_is_compile_only(project):
    p, root, asset = project; video_synthetic(p, root, asset)
    # A caller can forge plausible counts, so canonical compilation cannot
    # authorize execution. Real inspection rejects these non-MP4 bytes.
    e = synthetic(p, frames=999)
    plan = qt.compile_quick_project(p, asset_root=root, media_evidence=e)
    assert qt.validate_quick_plan(plan, p, asset_root=root, media_evidence=e) == plan
    with pytest.raises(TemplateMediaError): qm.inspect_quick_assets(p, asset_root=root)
