"""Bounded local T2 media checks. Declarations are not rights/AI safety evidence.

Voice policy: reject longer than timeline; pad shorter with silence, never trim,
stretch or synthesize. Font ID maps to installed Windows Segoe UI, otherwise the
hash-pinned checked-in Barlow Condensed (Vietnamese cmap checked per input).
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unicodedata
from fractions import Fraction

from autodub import template_studio as ts


class TemplateMediaError(RuntimeError):
    pass


def fail(message):
    raise TemplateMediaError(message)


class Budget:
    def __init__(self, total_s=240, stage_s=90):
        if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
               for v in (total_s, stage_s)):
            fail('Invalid finite time budget')
        self.deadline = time.monotonic() + total_s
        self.stage_s = stage_s

    def check(self):
        if time.monotonic() >= self.deadline:
            fail('Total time budget exceeded')

    def run(self, args, cwd=None):
        self.check()
        deadline = min(self.deadline, time.monotonic() + self.stage_s)
        # Files avoid pipe deadlock; bounded polling kills excessive diagnostics.
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            try:
                proc = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                        stdout=out, stderr=err)
            except OSError as exc:
                fail(f'Tool unavailable: {exc}')
            try:
                while proc.poll() is None:
                    if time.monotonic() >= deadline:
                        fail('Subprocess time budget exceeded')
                    if os.fstat(out.fileno()).st_size > 1048576 or os.fstat(err.fileno()).st_size > 1048576:
                        fail('Subprocess diagnostic limit exceeded')
                    time.sleep(.025)
                out.seek(0)
                err.seek(0)
                data, diagnostic = out.read(1048577), err.read(8192)
                if len(data) > 1048576 or os.fstat(err.fileno()).st_size > 1048576:
                    fail('Subprocess diagnostic limit exceeded')
                if proc.returncode:
                    fail('Media command failed: ' + diagnostic.decode('utf-8', 'replace'))
                return data
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()


def tool_path(name):
    found = shutil.which(str(name))
    if not found:
        fail(f'Missing tool: {name}')
    return found


def probe(path, ffprobe, budget, *, count=False):
    args = [ffprobe, '-v', 'error']
    if count:
        args += ['-count_frames']
    raw = budget.run(args + ['-show_streams', '-show_format', '-of', 'json', str(path)])
    try:
        result = json.loads(raw)
        if not result.get('streams'):
            fail('No media streams')
        return result
    except (ValueError, TypeError) as exc:
        fail(f'Invalid probe result: {exc}')


def duration(stream):
    try:
        value = float(stream['duration'])
        if not math.isfinite(value) or value <= 0:
            raise ValueError()
        return value
    except (KeyError, TypeError, ValueError, OverflowError):
        fail('Missing/invalid actual stream duration')


def font_evidence():
    from PIL import ImageFont
    windows = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / 'segoeui.ttf'
    if os.name == 'nt' and windows.is_file():
        path = windows
        mapping = 'windows-segoe-ui'
    else:
        path = Path(__file__).resolve().parent.parent / 'fonts/BarlowCondensed-Regular.ttf'
        mapping = 'bundled-barlow-condensed-v1'
        if hashlib.sha256(path.read_bytes()).hexdigest() != 'dd8271eb0ced7add028539113155a99000c1e62dee2dc48a1b2765c00f4862ab':
            fail('Bundled font hash mismatch')
    font = ImageFont.truetype(str(path), 52)
    return font, {'font_id': 'system-segoe-ui-v1', 'mapping': mapping,
                  'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def wrap_text(text, font, width, max_lines, height):
    if not isinstance(text, str) or not text.strip() or len(text) > 160:
        fail('Invalid bounded text')
    text = unicodedata.normalize('NFC', text)
    missing = font.getmask('\U0010ffff')
    missing_signature = (missing.size, bytes(missing))
    for char in text:
        if char == '\n':
            continue
        if unicodedata.category(char).startswith('C'):
            fail('Unsupported control character')
        mask = font.getmask(char)
        if char != ' ' and (mask.size, bytes(mask)) == missing_signature:
            fail(f'Unsupported glyph U+{ord(char):04X}')
    lines = []
    for paragraph in text.split('\n'):
        line = ''
        for word in paragraph.split():
            if font.getlength(word) > width:
                fail('Text word exceeds box width')
            candidate = (line + ' ' + word).strip()
            if font.getlength(candidate) > width:
                lines.append(line)
                line = word
            else:
                line = candidate
        lines.append(line)
    ascent, descent = font.getmetrics()
    line_height = ascent + descent + 12
    if len(lines) > max_lines or len(lines) * line_height > height:
        fail('Text exceeds actual wrapped box bounds')
    return lines, line_height


# All coordinates inside ceil(8% canvas). Media/text/logo never overlap.
LAYOUTS = {
    'product-focus-v1': {'media': (88, 510, 904, 700),
                         'title': (88, 170, 904, 280, 3),
                         'cta': (88, 1260, 904, 340, 4)},
    'announcement-v1': {'media': (88, 510, 904, 700),
                        'title': (88, 170, 904, 280, 3),
                        'cta': (88, 1260, 904, 340, 4)},
    'service-steps-v1': {'media': (88, 170, 904, 900),
                         'step': (88, 1120, 904, 450, 5)},
}
LOGO_BOX = (792, 1620, 200, 140)


def validate_plan(plan, asset_root):
    """Reconstruct T1 project and require exact canonical compiler output."""
    try:
        template = ts.load_template(plan['template']['id'])
        bindings = {}
        for definition, scene in zip(template['scenes'], plan['scenes']):
            bindings[definition['media']] = scene['media_asset']
            bindings.update(scene['text'])
        if plan['logo_asset'] is not None:
            bindings['logo'] = plan['logo_asset']
        if plan['voice']['mode'] == 'file':
            bindings['voice'] = plan['voice']['asset']
        frames = plan['total_frames']
        if type(frames) is not int or frames % 30:
            fail('Plan requires whole-second T1 timeline')
        project = {'schema_version': 'voxdub.template-project.v1',
                   'template': plan['template'], 'duration_seconds': frames // 30,
                   'bindings': bindings, 'brand': plan['brand'], 'voice': plan['voice'],
                   'assets': plan['assets']}
        ts._validate(project, ts._read(ts.SCHEMA_DIR / 'template-project.v1.json'))
        for key, asset in project['assets'].items():
            path = ts._asset_file(Path(asset_root).resolve(), asset['path'], key)
            if path.stat().st_size > 256 * 1024 * 1024:
                fail('T2 asset exceeds 256 MiB limit')
        compiled = ts.compile_project(project, asset_root)
        if ts.canonical_json(compiled) != ts.canonical_json(plan):
            fail('Plan differs from validated compiler output')
        return compiled
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        fail(f'Invalid template plan: {exc}')


def preflight(plan, asset_root, ffmpeg, ffprobe, budget, work):
    from PIL import Image
    plan = validate_plan(plan, asset_root)
    font, font_info = font_evidence()
    paths, evidence = {}, {}
    for key, asset in plan['assets'].items():
        budget.check()
        declaration = asset['declaration']
        if declaration['ai_origin'] or not declaration['consent']:
            fail('AI-origin assets unsupported in T2; consent declaration required')
        original = ts._asset_file(Path(asset_root).resolve(), asset['path'], key)
        # Render only a private snapshot, rehash after copy (source can change).
        path = Path(work) / (key + original.suffix.lower())
        if original.stat().st_size > 256 * 1024 * 1024:
            fail('T2 asset exceeds 256 MiB limit')
        shutil.copyfile(original, path)
        if path.stat().st_size != asset['size'] or hashlib.sha256(path.read_bytes()).hexdigest() != asset['sha256']:
            fail('Asset changed during preflight')
        paths[key] = path
        kind = asset['kind']
        info = probe(path, ffprobe, budget)
        streams = info['streams']
        if kind in ('image', 'logo'):
            try:
                with Image.open(path) as image:
                    if image.format not in ('PNG', 'JPEG') or (kind == 'logo' and image.format != 'PNG'):
                        fail('Unsupported actual image format')
                    if image.width * image.height > 24000000 or min(image.size) < 1:
                        fail('Image dimensions exceed limits')
                    if getattr(image, 'n_frames', 1) != 1:
                        fail('Animated image unsupported')
                    image.load()
                    if kind == 'logo' and ('A' not in image.getbands() or image.getchannel('A').getextrema()[0] == 255):
                        fail('Logo requires actual PNG transparency')
            except (OSError, ValueError) as exc:
                fail(f'Image decode failed: {exc}')
        elif kind == 'video':
            video = [s for s in streams if s['codec_type'] == 'video']
            if len(video) != 1 or video[0]['codec_name'] != 'h264' or 'mp4' not in info['format']['format_name']:
                fail('Video requires actual MP4/H264')
            stream = video[0]
            if not (0 < stream['width'] <= 4096 and 0 < stream['height'] <= 4096):
                fail('Video dimensions exceed limits')
            try:
                fps = float(Fraction(stream['avg_frame_rate']))
            except (ValueError, ZeroDivisionError):
                fail('Invalid actual video fps')
            if not 0 < fps <= 120:
                fail('Video fps exceeds limits')
            needed = max(s['duration_frames'] / 30 for s in plan['scenes'] if s['media_asset'] == key)
            if duration(stream) + .000001 < needed:
                fail('Video shorter than planned scene; looping forbidden')
        elif kind == 'voice':
            if len(streams) != 1 or streams[0]['codec_type'] != 'audio' or not streams[0]['codec_name'].startswith('pcm_') or info['format']['format_name'] != 'wav':
                fail('Voice requires actual WAV/PCM')
            if duration(streams[0]) > plan['total_frames'] / 30:
                fail('Voice longer than timeline; trimming forbidden')
        budget.run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1', '-i', str(path),
                    '-f', 'null', '-'])
        evidence[key] = {'sha256': asset['sha256'], 'probe': info}
    return plan, paths, evidence, font, font_info


def overlay_image(scene, plan, paths, font, destination):
    """Raster text via actual metrics; input text never enters FFmpeg syntax."""
    from PIL import Image, ImageDraw
    image = Image.new('RGBA', (1080, 1920))
    draw = ImageDraw.Draw(image)
    layout = LAYOUTS[plan['layout_id']]
    for key, text in scene['text'].items():
        box = layout['step' if key.startswith('step') else key]
        x, y, width, height, limit = box
        lines, spacing = wrap_text(text, font, width, limit, height)
        # Bounded generated UTF-8 artifact retained only in private render dir.
        destination.with_suffix('.' + key + '.txt').write_text('\n'.join(lines), encoding='utf-8')
        for index, line in enumerate(lines):
            draw.text((x, y + index * spacing), line, font=font, fill='white', anchor='lt')
    if plan['logo_asset']:
        x, y, width, height = LOGO_BOX
        with Image.open(paths[plan['logo_asset']]) as logo:
            logo = logo.convert('RGBA')
            logo.thumbnail((width, height))
            image.alpha_composite(logo, (x + (width-logo.width)//2, y + (height-logo.height)//2))
    image.save(destination)
