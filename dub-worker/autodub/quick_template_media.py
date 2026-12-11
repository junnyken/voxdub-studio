"""Bounded private-copy inspection; no renderer or export authorization.

CFR30 frames are counted from actual FFmpeg decode/filter output, not duration
metadata. PCM WAV sample counts are checked against a complete decode.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import time
import wave
from fractions import Fraction

from autodub import template_studio as ts
from autodub import template_media as tm
from autodub.quick_template import _project


def _copy_checked(source, target, asset, budget):
    deadline = min(budget.deadline, time.monotonic() + budget.stage_s)
    digest, count = hashlib.sha256(), 0
    with source.open('rb') as src, target.open('xb') as dst:
        while True:
            budget.check()
            if time.monotonic() >= deadline:
                tm.fail('Asset copy stage time budget exceeded')
            chunk = src.read(1024 * 1024)
            if not chunk:
                break
            count += len(chunk)
            if count > asset['size'] or count > 256 * 1024 * 1024:
                tm.fail('Asset exceeds declared size/256 MiB limit')
            digest.update(chunk)
            dst.write(chunk)
    if count != asset['size'] or digest.hexdigest() != asset['sha256']:
        tm.fail('Asset changed during private copy')
    # Reopen/re-hash private bytes independently under the same stage budget.
    private = hashlib.sha256()
    with target.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            budget.check()
            if time.monotonic() >= deadline:
                tm.fail('Private hash stage time budget exceeded')
            private.update(chunk)
    if private.hexdigest() != asset['sha256']:
        tm.fail('Private copy hash mismatch')


def inspect_quick_assets(project, *, asset_root, ffmpeg_path='ffmpeg',
                         ffprobe_path='ffprobe', total_timeout_s=240,
                         stage_timeout_s=90):
    budget = tm.Budget(total_timeout_s, stage_timeout_s)
    p, _ = _project(project, asset_root, check_assets=False)
    ffmpeg, ffprobe = tm.tool_path(ffmpeg_path), tm.tool_path(ffprobe_path)
    versions = {key: budget.run([tool, '-version']).decode('utf-8', 'replace').splitlines()[0]
                for key, tool in (('ffmpeg', ffmpeg), ('ffprobe', ffprobe))}
    evidence = {}
    root = Path(asset_root).resolve(strict=True)
    if not root.is_dir():
        tm.fail('Asset root must be a directory')
    extensions = {'image': {'.png', '.jpg', '.jpeg'}, 'video': {'.mp4'}, 'voice': {'.wav'}}
    with tempfile.TemporaryDirectory(prefix='voxdub-quick-inspect-') as work:
        if shutil.disk_usage(work).free < sum(a['size'] for a in p['assets'].values()) + 16 * 1024 * 1024:
            tm.fail('Insufficient private-copy disk budget')
        for key, asset in p['assets'].items():
            budget.check()
            source = ts._asset_file(root, asset['path'], '$.assets.' + key)
            if source.suffix.lower() not in extensions[asset['kind']]:
                tm.fail('Asset extension outside allowlist: ' + key)
            path = Path(work) / (key + source.suffix.lower())
            _copy_checked(source, path, asset, budget)
            kind = asset['kind']
            # Force the allowlisted demuxer: renamed playlists must never cause
            # network access or read arbitrary local references during probing.
            input_options = ['-protocol_whitelist', 'file,pipe', '-f',
                             {'video': 'mov', 'image': 'image2', 'voice': 'wav'}[kind]]
            if kind == 'image':
                input_options += ['-pattern_type', 'none']
            if kind == 'video':
                input_options += ['-enable_drefs', '0']
            raw_probe = budget.run([ffprobe, '-v', 'error'] + input_options +
                                   ['-show_streams', '-show_format', '-of', 'json', str(path)])
            try:
                info = json.loads(raw_probe)
                if not info.get('streams'):
                    tm.fail('No media streams: ' + key)
            except (ValueError, TypeError) as exc:
                tm.fail('Invalid probe: ' + key + ': ' + str(exc))
            # Never retain machine-private paths in portable inspection evidence.
            info.get('format', {}).pop('filename', None)
            streams = info['streams']
            kind = asset['kind']
            e = dict(sha256=asset['sha256'], kind=kind, width=0, height=0, probe=info)
            decode_deadline = min(budget.deadline, time.monotonic() + budget.stage_s)
            if kind == 'image':
                from PIL import Image
                try:
                    with Image.open(path) as image:
                        if image.format not in ('PNG', 'JPEG') or image.width * image.height > 24000000 or min(image.size) < 1 or getattr(image, 'n_frames', 1) != 1:
                            tm.fail('Unsupported/oversized/animated image: ' + key)
                        image.load()
                        e.update(width=image.width, height=image.height)
                except (OSError, ValueError) as exc:
                    tm.fail('Image decode failed: ' + str(exc))
            elif kind == 'video':
                video = [s for s in streams if s.get('codec_type') == 'video']
                if len(video) != 1 or video[0].get('codec_name') != 'h264' or 'mp4' not in info.get('format', {}).get('format_name', ''):
                    tm.fail('Actual MP4/H264 required: ' + key)
                v = video[0]
                if not (0 < v.get('width', 0) <= 4096 and 0 < v.get('height', 0) <= 4096):
                    tm.fail('Video dimensions exceed limits: ' + key)
                try:
                    fps = Fraction(v['avg_frame_rate'])
                    if not 0 < fps <= 120:
                        raise ValueError()
                except (KeyError, ValueError, ZeroDivisionError):
                    tm.fail('Invalid/unsupported video fps: ' + key)
                raw = budget.run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1'] + input_options + ['-i', str(path),
                                  '-map', '0:v:0', '-an', '-vf', 'fps=30', '-threads', '1',
                                  '-progress', 'pipe:1', '-nostats', '-f', 'null', '-'])
                counts = [int(line.split('=', 1)[1]) for line in raw.decode().splitlines() if line.startswith('frame=')]
                if not counts or counts[-1] < 1:
                    tm.fail('Video has no decoded CFR30 frames: ' + key)
                e.update(width=v['width'], height=v['height'], usable_frames_30=counts[-1])
            else:
                if len(streams) != 1 or streams[0].get('codec_type') != 'audio' or not streams[0].get('codec_name', '').startswith('pcm_') or info.get('format', {}).get('format_name') != 'wav':
                    tm.fail('Actual WAV/PCM required: ' + key)
                try:
                    with wave.open(str(path), 'rb') as wav:
                        samples, rate = wav.getnframes(), wav.getframerate()
                        expected = samples * wav.getnchannels() * wav.getsampwidth()
                        got = 0
                        while True:
                            budget.check()
                            if time.monotonic() >= decode_deadline:
                                tm.fail('WAV read stage time budget exceeded: ' + key)
                            data = wav.readframes(65536)
                            if not data: break
                            got += len(data)
                        if got != expected or samples < 1 or not 0 < rate <= 384000:
                            tm.fail('Truncated/invalid PCM WAV: ' + key)
                        e.update(audio_samples=samples, sample_rate=rate)
                except (wave.Error, EOFError) as exc:
                    tm.fail('Unsupported PCM WAV: ' + str(exc))
            if time.monotonic() >= decode_deadline:
                tm.fail('In-process decode stage time budget exceeded: ' + key)
            if kind != 'video':
                budget.run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1'] + input_options + ['-i', str(path), '-f', 'null', '-'])
            budget.check()
            evidence[key] = e
    return dict(schema_version='voxdub.quick-media-evidence.v1', project_sha256=ts._hash(project),
                assets=evidence, tool_versions=versions)
