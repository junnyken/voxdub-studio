"""T2 real media integration. No mocked probe/decode success evidence.

Run only after the main T1 regression process exits. Full 1080x1920/30 canvas,
1-second timelines keep CPU bounded. No network/model/AI or external fixtures.
"""
import copy
import hashlib
from pathlib import Path
import shutil
import subprocess
import wave

import pytest
from PIL import Image

from autodub import template_media as media
from autodub import template_studio as ts
from storyboard_renderer import render_template_plan


@pytest.fixture
def real_tools():
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        pytest.skip('Real FFmpeg/ffprobe required')


def make_plan(root, name='announcement', voice_seconds=None, video=False, logo=False):
    template = ts.load_template(name)
    assets, bindings = {}, {}
    for slot in template['slots']:
        key, kind = slot['id'], slot['kind']
        if kind == 'text':
            bindings[key] = "Tiếng Việt: 'khuyến mãi'\nHôm nay 100%"
            continue
        if kind == 'voice' and voice_seconds is None:
            continue
        if kind == 'logo' and not logo:
            continue
        actual_kind = 'image' if kind == 'media' else kind
        if kind == 'media' and video:
            actual_kind = 'video'
        suffix = {'image': '.png', 'logo': '.png', 'voice': '.wav', 'video': '.mp4'}[actual_kind]
        path = root / (key + suffix)
        if actual_kind == 'voice':
            with wave.open(str(path), 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(16000)
                wav.writeframes(b'\x00\x01' * int(16000 * voice_seconds))
        elif actual_kind == 'video':
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                            'color=c=red:s=96x64:r=30:d=1', '-c:v', 'libx264',
                            '-threads', '1', '-pix_fmt', 'yuv420p', str(path)], check=True, timeout=15)
        else:
            Image.new('RGBA' if actual_kind == 'logo' else 'RGB', (96, 64),
                      (255, 0, 0, 128) if actual_kind == 'logo' else (255, 0, 0)).save(path)
        bindings[key] = key
        data = path.read_bytes()
        assets[key] = {'path': path.name, 'sha256': hashlib.sha256(data).hexdigest(),
                       'size': len(data), 'kind': actual_kind,
                       'declaration': {'source': 'test-generated', 'owner': 'test',
                                       'license': 'test fixture', 'consent': True, 'ai_origin': False}}
    project = {'schema_version': 'voxdub.template-project.v1',
               'template': {'id': name, 'version': 1, 'sha256': hashlib.sha256(
                   (ts.TEMPLATE_DIR / (name + '.json')).read_bytes()).hexdigest()},
               'duration_seconds': 1, 'bindings': bindings, 'assets': assets,
               'brand': {'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'},
               'voice': {'snapshot_version': 1, 'mode': 'none'} if voice_seconds is None else
                        {'snapshot_version': 1, 'mode': 'file', 'asset': 'voice'}}
    return project, ts.compile_project(project, root)


def rehash(project, root, key):
    data = (root / project['assets'][key]['path']).read_bytes()
    project['assets'][key].update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
    return ts.compile_project(project, root)


def test_project_adapter_real_render(tmp_path, real_tools):
    project, _ = make_plan(tmp_path, 'announcement')
    result = ts.render_project(project, str(tmp_path / 'adapter.mp4'), asset_root=tmp_path)
    assert result['status'] == 'ready_for_review'
    assert result['requires_human_review']
    assert result['total_frames'] == 30


@pytest.mark.parametrize('name', ['announcement', 'product-focus', 'service-steps'])
def test_real_layouts_preserve_frames(tmp_path, real_tools, name):
    _, plan = make_plan(tmp_path, name, logo=True)
    result = render_template_plan(plan, str(tmp_path / 'out.mp4'), asset_root=str(tmp_path))
    assert result['total_frames'] == 30
    assert result['requires_human_review'] is True
    assert result['font']['sha256']
    assert result['output_probe']['streams'][0]['width'] == 1080
    assert not list(tmp_path.glob('.template-render-*'))


@pytest.mark.parametrize('voice_seconds', [.25, 1.0])
def test_actual_video_voice_padding_not_shortest(tmp_path, real_tools, voice_seconds):
    _, plan = make_plan(tmp_path, voice_seconds=voice_seconds, video=True)
    result = render_template_plan(plan, str(tmp_path/'out.mp4'), asset_root=str(tmp_path))
    assert result['duration_s'] == 1
    assert result['voice_policy'] == 'reject-longer-pad-shorter-with-silence-v1'
    audio = next(s for s in result['output_probe']['streams'] if s['codec_type'] == 'audio')
    assert abs(float(audio['duration']) - 1) < .05


def test_long_voice_rejected_old_output_preserved(tmp_path, real_tools):
    _, plan = make_plan(tmp_path, voice_seconds=1.1)
    out = tmp_path/'out.mp4'
    out.write_bytes(b'old-output')
    with pytest.raises(media.TemplateMediaError, match='Voice longer'):
        render_template_plan(plan, str(out), asset_root=str(tmp_path))
    assert out.read_bytes() == b'old-output'
    assert not list(tmp_path.glob('.template-render-*'))


@pytest.mark.parametrize('fault', ['hash', 'truncated', 'fake_image', 'opaque_logo', 'ai', 'short_video', 'bad_codec'])
def test_real_media_preflight_rejects(tmp_path, real_tools, fault):
    project, plan = make_plan(tmp_path, video=fault in ('short_video', 'bad_codec'), logo=fault == 'opaque_logo')
    path = tmp_path / project['assets']['media1']['path']
    if fault == 'hash':
        path.write_bytes(b'changed')
    elif fault in ('truncated', 'fake_image'):
        path.write_bytes(path.read_bytes()[:40] if fault == 'truncated' else b'not an image')
        plan = rehash(project, tmp_path, 'media1')
    elif fault == 'opaque_logo':
        Image.new('RGB', (40, 40), 'blue').save(tmp_path/'logo.png')
        plan = rehash(project, tmp_path, 'logo')
    elif fault == 'ai':
        project['assets']['media1']['declaration']['ai_origin'] = True
        project['assets']['media1']['declaration']['review_evidence'] = 'unverified claim'
        plan = ts.compile_project(project, tmp_path)
    else:
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        'color=s=96x64:r=30:d=' + ('0.1' if fault == 'short_video' else '1'),
                        '-c:v', 'libx264' if fault == 'short_video' else 'mpeg4',
                        '-threads', '1', str(path)], check=True, timeout=15)
        plan = rehash(project, tmp_path, 'media1')
    with pytest.raises(media.TemplateMediaError):
        render_template_plan(plan, str(tmp_path/'out.mp4'), asset_root=str(tmp_path))
    assert not (tmp_path/'out.mp4').exists()
    assert not list(tmp_path.glob('.template-render-*'))


@pytest.mark.parametrize('mutation', ['nan', 'frames', 'canvas', 'unknown', 'text', 'path'])
def test_plan_tampering_fail_closed(tmp_path, mutation):
    _, plan = make_plan(tmp_path)
    if mutation == 'nan':
        plan['total_frames'] = float('nan')
    elif mutation == 'frames':
        plan['scenes'][0]['duration_frames'] = 99
    elif mutation == 'canvas':
        plan['canvas']['width'] = 64
    elif mutation == 'unknown':
        plan['filter'] = 'arbitrary'
    elif mutation == 'text':
        plan['scenes'][0]['text']['unknown'] = 'inject'
    else:
        plan['assets']['media1']['path'] = '../outside.png'
    with pytest.raises(media.TemplateMediaError):
        media.validate_plan(plan, tmp_path)


def test_missing_tool_and_time_budget(tmp_path):
    _, plan = make_plan(tmp_path)
    with pytest.raises(media.TemplateMediaError, match='Missing tool'):
        render_template_plan(plan, str(tmp_path/'out.mp4'), asset_root=str(tmp_path),
                             ffmpeg_path='nonexistent-template-ffmpeg')
    for value in (0, float('nan'), float('inf'), True):
        with pytest.raises(media.TemplateMediaError):
            media.Budget(value)


def test_actual_font_metrics_unicode_and_overflow():
    font, evidence = media.font_evidence()
    lines, _ = media.wrap_text("Tiếng Việt: '100%'\nHôm nay", font, 904, 3, 280)
    assert len(lines) == 2
    assert evidence['mapping'] in ('windows-segoe-ui', 'bundled-barlow-condensed-v1')
    for text in ('W'*80, '\U0010ffff', 'bad\x00text', '\n'.join(['line']*6)):
        with pytest.raises(media.TemplateMediaError):
            media.wrap_text(text, font, 904, 5, 450)


def test_safe_area_and_nonoverlap():
    def overlaps(a, b):
        return a[0] < b[0]+b[2] and b[0] < a[0]+a[2] and a[1] < b[1]+b[3] and b[1] < a[1]+a[3]
    for layout in media.LAYOUTS.values():
        boxes = list(layout.values()) + [media.LOGO_BOX]
        for x, y, w, h, *_ in boxes:
            assert x >= 1080*.08 and y >= 1920*.08
            assert x+w <= 1080*.92 and y+h <= 1920*.92
        for i, box in enumerate(boxes):
            assert all(not overlaps(box, other) for other in boxes[i+1:])


def test_timeout_kills_child():
    import sys
    import time
    start = time.monotonic()
    with pytest.raises(media.TemplateMediaError, match='time budget'):
        media.Budget(2, .05).run([sys.executable, '-c', 'import time; time.sleep(10)'])
    assert time.monotonic() - start < 3


def test_atomic_promotion_failure_preserves_old_file(tmp_path, real_tools, monkeypatch):
    import os
    _, plan = make_plan(tmp_path)
    out = tmp_path/'out.mp4'
    out.write_bytes(b'old')
    def denied(*args):
        raise OSError('promotion denied')
    monkeypatch.setattr(os, 'replace', denied)
    with pytest.raises(OSError, match='promotion denied'):
        render_template_plan(plan, str(out), asset_root=str(tmp_path))
    assert out.read_bytes() == b'old'
    assert not list(tmp_path.glob('.template-render-*'))


def test_output_cannot_overwrite_source(tmp_path, real_tools):
    _, plan = make_plan(tmp_path, video=True)
    out = tmp_path/'media1.mp4'
    before = out.read_bytes()
    with pytest.raises(media.TemplateMediaError, match='aliases'):
        render_template_plan(plan, str(out), asset_root=str(tmp_path))
    assert out.read_bytes() == before
