"""Trusted, bounded v2 executor. Requires the exact project, never caller probes.

Each scene owns its outgoing handles; T=sum(scene frames)-sum(overlaps).
Private copies are re-inspected and canonically recompiled before execution.
"""
from __future__ import annotations

import hashlib
import math
import struct
import os
from pathlib import Path
import shutil
import tempfile
import time
from fractions import Fraction

from autodub import template_media as tm, template_studio as ts
from autodub import quick_template as qt, quick_template_media as qm


def _safe_path(path):
    path = Path(path).absolute()
    if any(p.is_symlink() for p in (path, *path.parents)):
        tm.fail('Symlink path forbidden')
    return path


def _output_guard(output, sources):
    _safe_path(output)
    if output.exists() and (not output.is_file() or output.stat().st_nlink != 1):
        tm.fail('Output must be a regular non-hardlinked file')
    for source in sources:
        if output.resolve() == source.resolve() or (output.exists() and os.path.samefile(output, source)):
            tm.fail('Output aliases input')


def _stamp(path):
    if not path.exists():
        return None
    s = path.stat()
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns


def _title(text, font, path):
    from PIL import Image, ImageDraw
    image = Image.new('RGBA', (1080, 1920))
    draw = ImageDraw.Draw(image)
    # Fixed trusted treatment: 16px at 270px playback, with local 94% dark
    # plates. No source-dependent contrast, caller styling, or full-frame scrim.
    font = font.font_variant(size=64)
    for key, value in text.items():
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        lines, spacing = tm.wrap_text(value, font, 848, 3, 288)
        y = 184 if key == 'headline' else 1464
        boxes = [draw.textbbox((116, y+i*spacing), line, font=font, anchor='lt')
                 for i, line in enumerate(lines) if line]
        if not boxes:
            continue
        bounds = (min(b[0] for b in boxes)-28, min(b[1] for b in boxes)-24,
                  max(b[2] for b in boxes)+28, max(b[3] for b in boxes)+24)
        if bounds[0] < 88 or bounds[2] > 992 or bounds[1] < 154 or bounds[3] > 1766:
            tm.fail('Text ink exceeds safe area')
        draw.rounded_rectangle(bounds, radius=22, fill=(18, 24, 31, 240))
        for i, line in enumerate(lines):
            draw.text((116, y+i*spacing), line, font=font, fill='white', anchor='lt')
    image.save(path)


def _float_peak(path, decoded, ffmpeg, budget, *, max_bytes=256*1024*1024):
    """Native float decode avoids concealing overload through integer saturation.

    File-size ceiling, reserved disk and the shared Budget bound this decode.
    Reaching the ceiling is failure, never a truncated peak measurement.
    """
    deadline = min(budget.deadline, time.monotonic() + budget.stage_s)
    budget.run([ffmpeg, '-v', 'error', '-xerror', '-y', '-threads', '1',
                '-i', str(path), '-map', '0:a:0', '-vn', '-c:a', 'pcm_f32le',
                '-threads', '1', '-fs', str(max_bytes + 4), '-f', 'f32le', str(decoded)])
    size = decoded.stat().st_size
    if not size or size > max_bytes or size % 4:
        tm.fail('Float audio decode exceeds budget or is empty/incomplete')
    peak = 0.0
    with decoded.open('rb') as stream:
        while chunk := stream.read(65536):
            budget.check()
            if time.monotonic() >= deadline:
                tm.fail('Float audio scan stage time budget exceeded')
            for (value,) in struct.iter_unpack('<f', chunk):
                if not math.isfinite(value):
                    tm.fail('Nonfinite decoded float audio')
                peak = max(peak, abs(value))
    decoded.unlink()
    return peak


def render_quick_plan(plan, output_path, *, asset_root, project=None,
                      ffmpeg_path='ffmpeg', ffprobe_path='ffprobe',
                      total_timeout_s=240, stage_timeout_s=90):
    if project is None:
        tm.fail('v2 rendering requires quick_project for independent reinspection/recompile')
    budget = tm.Budget(total_timeout_s, stage_timeout_s)
    p, profile = qt._project(project, asset_root, check_assets=False)
    ts._validate(plan, qt._schema('template-plan.v2.json'))
    ffmpeg, ffprobe = tm.tool_path(ffmpeg_path), tm.tool_path(ffprobe_path)
    root = _safe_path(asset_root).resolve(strict=True)
    output = _safe_path(output_path)
    if output.suffix.lower() != '.mp4' or not output.parent.is_dir():
        tm.fail('Output must be MP4 in an existing directory')
    sources = [ts._asset_file(root, a['path'], '$.assets') for a in p['assets'].values()]
    if any(s.stat().st_nlink != 1 for s in sources):
        tm.fail('Hardlinked inputs forbidden')
    _output_guard(output, sources)
    initial = _stamp(output)
    # Conservative copy + scene/output reserve, bounded at the schema's 60 seconds.
    reserve = sum(a['size'] for a in p['assets'].values()) + plan['total_frames'] * 200000 + 288*1024*1024
    if shutil.disk_usage(output.parent).free < reserve:
        tm.fail('Insufficient render disk budget')
    with tempfile.TemporaryDirectory(prefix='.quick-render-', dir=output.parent) as directory:
        work = Path(directory)
        private = work / 'assets'; private.mkdir()
        paths = {}
        for key, asset in p['assets'].items():
            target = private / asset['path']; target.parent.mkdir(parents=True, exist_ok=True)
            # Shared paths may be referenced by more than one media ID.
            if target.exists():
                if hashlib.sha256(target.read_bytes()).hexdigest() != asset['sha256']:
                    tm.fail('Conflicting private asset')
            else:
                qm._copy_checked(ts._asset_file(root, asset['path'], '$.assets'), target, asset, budget)
            paths[key] = target
        evidence = qm.inspect_quick_assets(project, asset_root=private, ffmpeg_path=ffmpeg,
                    ffprobe_path=ffprobe, total_timeout_s=max(.000001, budget.deadline-time.monotonic()),
                    stage_timeout_s=stage_timeout_s)
        trusted = qt.validate_quick_plan(plan, project, asset_root=private, media_evidence=evidence)
        budget.check()
        font, font_info = tm.font_evidence()
        clips = []
        for i, scene in enumerate(trusted['scenes']):
            asset = trusted['assets'][scene['media_asset']]
            source = paths[scene['media_asset']]
            # Rehash the exact private bytes immediately before the decoder opens them.
            qm._copy_checked(source, work / f'input{i}{source.suffix}', asset, budget)
            source = work / f'input{i}{source.suffix}'
            n = scene['duration_frames']
            args = [ffmpeg, '-v', 'error', '-xerror', '-y', '-threads', '1',
                    '-protocol_whitelist', 'file,pipe']
            if asset['kind'] == 'image':
                args += ['-f', 'image2', '-pattern_type', 'none', '-loop', '1', '-framerate', '30']
            else:
                args += ['-f', 'mov', '-enable_drefs', '0']
            args += ['-i', source.name]
            filters = f'fps=30,trim=start_frame={scene["source_in_frame"]}:end_frame={scene["source_in_frame"]+n},setpts=PTS-STARTPTS,'
            # Autorotation precedes the graph: dar reflects rotated geometry
            # and SAR. No caller-supplied filter expressions are interpolated.
            contain = scene['fit'] == 'contain'
            width, height = (1016, 1808) if contain and asset['kind'] == 'image' else (1080, 1920)
            if contain:
                filters += (f"scale=w='if(gt(dar,{width}/{height}),{width},max(2,2*trunc({height}*dar/2)))':"
                            f"h='if(gt(dar,{width}/{height}),max(2,2*trunc({width}/dar/2)),{height})',setsar=1,"
                            'pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x171923,')
            else:
                # Crop in source coordinates before scaling: even extreme SAR
                # cannot create an unbounded intermediate working canvas.
                filters += ("crop=w='if(gt(dar,1080/1920),max(2,2*trunc(ih*1080/1920/sar/2)),iw)':"
                            "h='if(gt(dar,1080/1920),ih,max(2,2*trunc(iw*sar*1920/1080/2)))':"
                            f'x=(iw-ow)*{scene["focal_x"]}:y=(ih-oh)*{scene["focal_y"]},'
                            'scale=1080:1920,setsar=1,')
            if asset['kind'] == 'image':
                progress = f'on/{max(1,n-1)}'
                zoom = f'1+0.06*({progress})' if scene['motion']['direction'] == 'forward' else f'1.06-0.06*({progress})'
                filters += f"zoompan=z='{zoom}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1080x1920:fps=30,"
            filters += 'setsar=1,format=yuv420p'
            graph = f'[0:v]{filters}[out]'
            clip = work / f'clip{i}.mp4'
            args += ['-filter_complex_threads', '1', '-filter_complex', graph, '-map', '[out]',
                     '-an', '-frames:v', str(n), '-c:v', 'libx264', '-threads', '1',
                     '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', clip.name]
            budget.run(args, cwd=work); clips.append(clip)
        args = [ffmpeg, '-v', 'error', '-xerror', '-y', '-threads', '1']
        for clip in clips:
            args += ['-i', clip.name]
        graph = []; label = '0:v'; elapsed = trusted['scenes'][0]['duration_frames']
        for i in range(1,len(clips)):
            overlap = trusted['scenes'][i-1]['overlap_out_frames']
            out = f'join{i}'
            if overlap:
                transition = {'dissolve':'fade', 'slideleft':'slideleft', 'fade':'fade'}[profile['transition']]
                graph.append(f'[{label}][{i}:v]xfade=transition={transition}:duration={overlap/30}:offset={(elapsed-overlap)/30}[{out}]')
            else:
                graph.append(f'[{label}][{i}:v]concat=n=2:v=1:a=0[{out}]')
            elapsed += trusted['scenes'][i]['duration_frames'] - overlap
            label = out
        if elapsed != trusted['total_frames']:
            tm.fail('Overlap algebra mismatch')
        tail = 'format=yuv420p'
        # Scene text is the compiler's repeated global project text. Composite it
        # once, after all scene motion/joins, so transitions cannot move or ghost it.
        graph.append(f'[{label}]{tail}[visual]')
        text = trusted['scenes'][0]['text']
        if text:
            overlay = work / 'title.png'
            _title(text, font, overlay)
            args += ['-loop', '1', '-framerate', '30', '-i', overlay.name]
            fade_frames = min(8, max(1, elapsed // 4))
            title_filter = 'format=rgba'
            if profile['id'] != 'announcement-story':
                title_filter += (
                    f',fade=t=in:start_frame=0:nb_frames={fade_frames}:alpha=1'
                    f',fade=t=out:start_frame={elapsed-fade_frames}:nb_frames={fade_frames}:alpha=1')
            graph.append(f'[{len(clips)}:v]{title_filter}[title]')
            graph.append('[visual][title]overlay=0:0:shortest=1:format=auto,format=yuv420p[composite]')
        else:
            graph.append('[visual]null[composite]')
        # Announcement fades the complete film (including its global text), once.
        finish = 'null'
        if profile['id'] == 'announcement-story':
            fade_frames = min(8, max(1, elapsed // 4))
            finish = (f'fade=t=in:start_frame=0:nb_frames={fade_frames},'
                      f'fade=t=out:start_frame={elapsed-fade_frames}:nb_frames={fade_frames}')
        graph.append(f'[composite]{finish}[out]')
        audio = trusted['audio']
        if audio['mode'] == 'wav':
            source_peak = _float_peak(paths[audio['asset']], work/'source.f32', ffmpeg, budget)
            # Unity for quiet PCM; louder PCM targets -6.0206 dBFS sample peak.
            gain = min(1.0, 0.5/source_peak) if source_peak else 1.0
            args += ['-i', str(paths[audio['asset']]), '-map', f'{len(clips) + bool(text)}:a:0',
                     '-af', f'volume={gain:.17g},apad', '-c:a', 'aac', '-b:a', '128k']
        else:
            args += ['-an']
        candidate = work/'result.mp4'
        args += ['-filter_complex_threads', '1', '-filter_complex', ';'.join(graph),
                 '-map', '[out]', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast',
                 '-crf', '20', '-pix_fmt', 'yuv420p', '-r', '30', '-t', str(elapsed/30),
                 '-movflags', '+faststart', candidate.name]
        budget.run(args, cwd=work)
        actual = tm.probe(candidate, ffprobe, budget, count=True)
        videos = [s for s in actual['streams'] if s['codec_type']=='video']
        audios = [s for s in actual['streams'] if s['codec_type']=='audio']
        if len(videos)!=1:
            tm.fail('Output video stream mismatch')
        v=videos[0]
        if (v.get('codec_name')!='h264' or v.get('pix_fmt')!='yuv420p' or
            (v.get('width'),v.get('height'))!=(1080,1920) or
            Fraction(v.get('avg_frame_rate','0'))!=30 or int(v.get('nb_read_frames',-1))!=elapsed or
            abs(tm.duration(v)-elapsed/30)>1/30):
            tm.fail('Output frame/canvas/codec verification failed')
        if audio['mode']=='wav':
            if len(audios)!=1 or audios[0].get('codec_name')!='aac' or abs(tm.duration(audios[0])-elapsed/30)>.05:
                tm.fail('Output AAC duration mismatch')
            encoded_peak = _float_peak(candidate, work/'encoded.f32', ffmpeg, budget)
            if encoded_peak >= 1.0:
                tm.fail('Output AAC decoded float peak exceeds full scale')
        elif audios:
            tm.fail('Unexpected output audio')
        budget.run([ffmpeg,'-v','error','-xerror','-threads','1','-i',str(candidate),'-f','null','-'])
        digest=hashlib.sha256(candidate.read_bytes()).hexdigest()
        _output_guard(output,sources)
        if _stamp(output)!=initial:
            tm.fail('Output changed during render')
        budget.check(); os.replace(candidate,output)
    return dict(schema='voxdub.template-render-result.v2',status='ready_for_review',
                requires_human_review=True, output=str(output), output_sha256=digest,
                plan_sha256=ts._hash(trusted),total_frames=elapsed,duration_s=elapsed/30,
                font=font_info,assets=evidence,output_probe=actual)
