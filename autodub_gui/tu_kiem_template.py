"""Headless candidate preparation; only frozen Windows runs constitute T4 evidence."""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import marshal
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import threading
import time
import wave

FLAG = '--tu-kiem-template'


def file_record(path):
    path = Path(path).resolve(strict=True)
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return {'path': str(path), 'sha256': digest.hexdigest()}


def exercise(root, evidence=None):
    """Real local preparation, never synthesizes frozen/Windows certification."""
    from PIL import Image
    from autodub import template_studio as ts, template_media as media
    import storyboard_renderer

    evidence = evidence if evidence is not None else {}
    deadline = time.monotonic() + 235
    def remaining(limit=30):
        seconds = min(limit, deadline - time.monotonic())
        if seconds <= 0:
            raise TimeoutError('Candidate budget exhausted')
        return seconds
    def require(condition, message):
        if not condition:
            raise RuntimeError(message)
    root = Path(root).resolve()
    root.mkdir(parents=True, exist_ok=True)
    evidence.update(stage='resources', ui_interactive=False, human_review=False,
                    preparation_only=not (sys.platform == 'win32' and getattr(sys, 'frozen', False)))
    evidence['modules'] = {}
    for module in (ts, media, storyboard_renderer):
        path = Path(module.__file__).resolve()
        record = file_record(path) if path.is_file() else {
            'path': str(path), 'hash_kind': 'loader-code-marshal',
            'sha256': hashlib.sha256(marshal.dumps(module.__loader__.get_code(module.__name__))).hexdigest()}
        evidence['modules'][module.__name__] = record
    templates = ts.list_templates()
    require({t['id'] for t in templates} == {'announcement', 'product-focus', 'service-steps'}, 'Original template set changed')
    evidence['resources'] = [file_record(ts.SCHEMA_DIR / name) for name in ('template.v1.json', 'template-project.v1.json')]
    evidence['resources'] += [file_record(ts.TEMPLATE_DIR / (t['id'] + '.json')) for t in templates]
    _, font = media.font_evidence()
    font_path = (Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts/segoeui.ttf'
                 if font['mapping'] == 'windows-segoe-ui' else Path(media.__file__).resolve().parent.parent / 'fonts/BarlowCondensed-Regular.ttf')
    evidence['font'] = {**font, **file_record(font_path)}
    tools = {name: str(Path(shutil.which(name) or '').resolve()) for name in ('ffmpeg', 'ffprobe')}
    require(all(Path(p).is_file() for p in tools.values()), 'Missing media tools')
    require(Path(tools['ffmpeg']).parent == Path(tools['ffprobe']).parent, 'Media tools must be one installation')
    evidence['tools'] = {name: {**file_record(path), 'version': subprocess.check_output(
        [path, '-version'], timeout=remaining()).decode('utf-8', 'replace')} for name, path in tools.items()}
    evidence['templates'] = []
    for template in templates:
        remaining()
        name = template['id']
        evidence['stage'] = name + ':fixtures'
        project_root = root / name
        assets_root = project_root / 'assets'
        assets_root.mkdir(parents=True, exist_ok=True)
        assets, bindings = {}, {}
        for slot in template['slots']:
            key, kind = slot['id'], slot['kind']
            if kind == 'text':
                bindings[key] = 'Tiếng Việt hôm nay'
                continue
            kind = 'image' if kind == 'media' else kind
            path = assets_root / (key + ('.wav' if kind == 'voice' else '.png'))
            if kind == 'voice':
                with wave.open(str(path), 'wb') as wav:
                    wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
                    wav.writeframes(b''.join(struct.pack('<h', int(5000 * math.sin(2 * math.pi * 440 * n / 16000))) for n in range(8000)))
            else:
                Image.new('RGBA' if kind == 'logo' else 'RGB', (96, 64),
                          (240, 80, 20, 128) if kind == 'logo' else (20, 80, 180)).save(path)
            assets[key] = {'path': path.name, 'kind': kind, 'size': path.stat().st_size,
                           'sha256': file_record(path)['sha256'], 'declaration': {
                               'source': 'locally generated', 'owner': 'candidate diagnostic',
                               'license': 'verification fixture', 'consent': True, 'ai_origin': False}}
            bindings[key] = key
        project = {'schema_version': 'voxdub.template-project.v1', 'template': {
            'id': name, 'version': 1, 'sha256': file_record(ts.TEMPLATE_DIR / (name + '.json'))['sha256']},
            'duration_seconds': 1, 'assets': assets, 'bindings': bindings,
            'brand': {'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'},
            'voice': {'snapshot_version': 1, 'mode': 'file', 'asset': 'voice'} if 'voice' in bindings else {'snapshot_version': 1, 'mode': 'none'}}
        evidence['stage'] = name + ':snapshot'
        plan = ts.compile_project(project, assets_root)
        snapshot_path = project_root / 'project.json'
        snapshot = ts.save_snapshot(project, snapshot_path, assets_root)
        require(ts.load_snapshot(snapshot_path, assets_root) == snapshot, 'Snapshot roundtrip mismatch')
        negatives = {}
        for case, code in (('unknown_version', 'UNSUPPORTED_VALUE'), ('stale_asset', 'ASSET_CHANGED'), ('outside_path', 'UNSAFE_PATH')):
            bad = copy.deepcopy(project)
            if case == 'unknown_version':
                bad['template']['version'] = 999
            else:
                asset = next(iter(bad['assets'].values()))
                asset['sha256' if case == 'stale_asset' else 'path'] = '0' * 64 if case == 'stale_asset' else '../outside.png'
            try:
                ts.compile_project(bad, assets_root)
            except ts.TemplateStudioError as exc:
                require(exc.code == code, 'Unexpected negative failure: ' + str(exc))
                negatives[case] = {'rejected': True, 'code': exc.code}
            else:
                raise RuntimeError('Negative accepted: ' + case)
        output = project_root / 'preview.mp4'
        output.unlink(missing_ok=True)
        kwargs = {'asset_root': str(assets_root), 'ffmpeg_path': tools['ffmpeg'], 'ffprobe_path': tools['ffprobe'],
                  'total_timeout_s': remaining(60), 'stage_timeout_s': remaining(30)}
        record = {'id': name, 'plan_hash': ts._hash(plan), 'renderer_kwargs': kwargs, 'negatives': negatives}
        evidence['templates'].append(record)
        evidence['stage'] = name + ':render'
        result = ts.render_project(project, str(output), **kwargs)
        record['result'] = result
        video, = [s for s in result['output_probe']['streams'] if s['codec_type'] == 'video']
        require((video['width'], video['height'], int(video['nb_read_frames'])) == (1080, 1920, 30), 'Output geometry/frame mismatch')
        require(video['avg_frame_rate'] == '30/1' and abs(float(result['output_probe']['format']['duration']) - 1) < .08, 'Output timing mismatch')
        audio = [s for s in result['output_probe']['streams'] if s['codec_type'] == 'audio']
        require(len(audio) == (1 if 'voice' in bindings else 0), 'Audio stream mismatch')
        if audio:
            pcm = subprocess.check_output([tools['ffmpeg'], '-v', 'error', '-i', str(output), '-map', '0:a:0',
                                           '-f', 's16le', '-ac', '1', '-'], timeout=remaining())
            peak = max((abs(v[0]) for v in struct.iter_unpack('<h', pcm)), default=0)
            require(peak > 100, 'Missing audible tone')
            record['audio_peak'] = peak
        require(result['plan_sha256'] == snapshot['plan_sha256'] == record['plan_hash'], 'Plan hash mismatch')
        require(all(result['font'].get(key) == font[key] for key in ('font_id', 'mapping', 'sha256'))
                and result['requires_human_review'] is True and result['status'] == 'ready_for_review', 'Review/font mismatch')
        # Integrity copy only: this is not the GUI export or human approval flow.
        record['output'] = file_record(output)
        destination = project_root / 'integrity-copy.mp4'
        shutil.copyfile(output, destination)
        record['integrity_copy'] = file_record(destination)
        require(record['output']['sha256'] == record['integrity_copy']['sha256'], 'Copy integrity failure')
        frame = subprocess.check_output([tools['ffmpeg'], '-v', 'error', '-i', str(output), '-frames:v', '1',
                                         '-vf', 'scale=16:16', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], timeout=remaining())
        require(len(frame) == 16 * 16 * 3 and max(frame) > 0, 'Missing decoded frame')
        record['frame'] = {'size': len(frame), 'sha256': hashlib.sha256(frame).hexdigest()}
        require(ts.load_snapshot(snapshot_path, assets_root) == snapshot, 'Post-render snapshot changed')
    evidence['stage'] = 'complete'
    return evidence


def chay(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument(FLAG, action='store_true')
    parser.add_argument('--bang-chung', required=True)
    args = parser.parse_args(argv)
    root = Path(args.bang_chung).resolve()
    root.mkdir(parents=True, exist_ok=True)
    result_path = root / 'result.json'
    result_path.unlink(missing_ok=True)
    evidence = {'ok': False, 'stage': 'platform', 'frozen': bool(getattr(sys, 'frozen', False)),
                'platform': sys.platform, 'executable': sys.executable, 'meipass': getattr(sys, '_MEIPASS', None)}
    def write():
        result_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding='utf-8')
    def expired():
        evidence.update(ok=False, exception='Outer 240-second budget exhausted')
        write()
        os._exit(4)
    timer = threading.Timer(240, expired)
    timer.daemon = True
    timer.start()
    try:
        if sys.platform != 'win32' or not evidence['frozen']:
            raise RuntimeError('Requires frozen Windows executable; no source fallback')
        evidence['executable_record'] = file_record(sys.executable)
        from autodub_gui import _frozen
        _frozen.init()
        exercise(root, evidence)
        evidence['ok'] = True
    except Exception as exc:
        evidence.update(exception_type=type(exc).__name__, exception=str(exc))
    finally:
        timer.cancel()
        write()
    return 0 if evidence['ok'] else 4
