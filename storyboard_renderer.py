"""Render a reviewable multi-scene storyboard from approved local assets.

The renderer never discovers or reuses partner benchmark media. Every scene
must explicitly reference an asset under the approved Mắt Bão asset root.
"""
from __future__ import annotations

import json
import math
import os
import subprocess
from pathlib import Path
from typing import Any


class StoryboardRenderError(RuntimeError):
    pass


def _approved_asset(path: str, asset_root: str) -> str:
    root = Path(asset_root).resolve()
    candidate = Path(path).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise StoryboardRenderError(f"Asset nằm ngoài thư mục được duyệt: {path}") from exc
    if not candidate.is_file():
        raise StoryboardRenderError(f"Thiếu asset storyboard: {candidate}")
    return str(candidate)


def validate_storyboard_assets(storyboard: dict[str, Any], asset_root: str) -> list[str]:
    errors = []
    for scene in storyboard.get("scenes") or []:
        asset = scene.get("asset") or scene.get("source_video")
        if asset:
            try:
                _approved_asset(asset, asset_root)
            except StoryboardRenderError as exc:
                errors.append(str(exc))
        elif scene.get("source_assets_required"):
            errors.append(f"{scene.get('scene_id', '?')} yêu cầu asset nhưng chưa khai báo")
    return errors


# [ĐỀ XUẤT — chờ duyệt] Shared validation error copy.
INVALID_TIMING = "{scene} duration/clip không hợp lệ"


def validate_storyboard_timing(board: dict[str, Any]) -> None:
    """Shared editor/renderer validation, before saving or creating outputs."""
    scenes = board.get("scenes") or []
    if not scenes:
        raise StoryboardRenderError("Storyboard không có scenes")
    for index, scene in enumerate(scenes, 1):
        try:
            duration = float(scene.get("duration_s", 0))
            start = float(scene.get("clip_start_s") or 0)
            end = scene.get("clip_end_s")
            end = float(end) if end is not None else None
            valid = (math.isfinite(duration) and duration > 0
                     and math.isfinite(start) and start >= 0
                     and (end is None or (math.isfinite(end) and end > start)))
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            raise StoryboardRenderError(INVALID_TIMING.format(scene=scene.get("scene_id", index)))


def render_storyboard(storyboard_path: str, output_path: str, *, asset_root: str,
                      voice_path: str | None = None, width: int = 1080,
                      height: int = 1080, ffmpeg_path: str = "ffmpeg",
                      timeout_s: float | None = None) -> dict[str, Any]:
    run_options = {"timeout": timeout_s} if timeout_s is not None else {}
    with open(storyboard_path, encoding="utf-8") as handle:
        payload = json.load(handle)
    board = payload.get("storyboard") or payload
    validate_storyboard_timing(board)
    errors = validate_storyboard_assets(board, asset_root)
    if errors:
        raise StoryboardRenderError("; ".join(errors))
    scenes = board.get("scenes") or []
    if not scenes:
        raise StoryboardRenderError("Storyboard không có scenes")
    work = Path(output_path).resolve().parent / (Path(output_path).stem + ".scenes")
    work.mkdir(parents=True, exist_ok=True)
    clips: list[Path] = []
    for index, scene in enumerate(scenes, 1):
        source = scene.get("asset") or scene.get("source_video")
        if not source:
            raise StoryboardRenderError(f"{scene.get('scene_id', index)} thiếu asset/source_video")
        source = _approved_asset(source, asset_root)
        clip = work / f"{index:03d}.mp4"
        duration = float(scene.get("duration_s") or 0)
        if duration <= 0:
            raise StoryboardRenderError(f"{scene.get('scene_id', index)} duration không hợp lệ")
        start = float(scene.get("clip_start_s") or 0)
        vf = (f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
              f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,format=yuv420p")
        subprocess.run([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", str(start), "-i", source, "-t", str(duration),
                        "-map", "0:v:0", "-vf", vf, "-an", "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                        str(clip)], check=True, **run_options)
        clips.append(clip)
    concat = work / "concat.txt"
    concat.write_text("".join(f"file '{p}'\n" for p in clips), encoding="utf-8")
    visual = work / "visual.mp4"
    subprocess.run([ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                    "-safe", "0", "-i", str(concat), "-c:v", "libx264",
                    "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                    str(visual)], check=True, **run_options)
    if voice_path:
        voice_candidate = Path(voice_path).resolve()
        if voice_candidate.is_file():
            voice_for_command = str(voice_candidate)
        else:
            voice_for_command = _approved_asset(voice_path, asset_root)
    else:
        voice_for_command = None
    command = [ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y", "-i", str(visual)]
    if voice_for_command:
        command += ["-i", voice_for_command]
    command += ["-map", "0:v:0"]
    if voice_for_command:
        command += ["-map", "1:a:0"]
    command += ["-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", output_path]
    subprocess.run(command, check=True, **run_options)
    return {
        "schema": "voxdub.storyboard-render-result.v1",
        "status": "ready_for_review",
        "output": str(Path(output_path).resolve()),
        "voice_path": str(Path(voice_path).resolve()) if voice_path else None,
        "scenes": len(scenes),
        "duration_s": sum(float(s.get("duration_s") or 0) for s in scenes),
        "requires_human_review": True,
    }


def render_template_plan(plan: dict[str, Any], output_path: str, *, asset_root: str,
                         ffmpeg_path: str = 'ffmpeg', ffprobe_path: str = 'ffprobe',
                         total_timeout_s: float = 240, stage_timeout_s: float = 90,
                         quick_project: dict | None = None) -> dict[str, Any]:
    """Additive v1 template handler using closed shared scene primitives.

    Adapter must compile/validate project first. This boundary independently checks
    canonical T1 plan, root/hash and actual media. No legacy dispatch changes.
    Short voice is explicitly silence-padded to timeline; no -shortest or TTS.
    Output is replaced only after full decode, frame/dimension/fps/duration checks.
    """
    import tempfile
    from fractions import Fraction
    from autodub import template_media as media

    if plan.get('schema_version') == 'voxdub.template-plan.v2':
        from autodub.quick_template_renderer import render_quick_plan
        return render_quick_plan(plan, output_path, asset_root=asset_root,
                                 project=quick_project, ffmpeg_path=ffmpeg_path,
                                 ffprobe_path=ffprobe_path, total_timeout_s=total_timeout_s,
                                 stage_timeout_s=stage_timeout_s)

    budget = media.Budget(total_timeout_s, stage_timeout_s)
    ffmpeg, ffprobe = media.tool_path(ffmpeg_path), media.tool_path(ffprobe_path)
    output = Path(output_path).absolute()
    if output.suffix.lower() != '.mp4' or not output.parent.is_dir() or output.is_symlink():
        media.fail('Output must be a local MP4 in an existing directory, not symlink')
    # Never overwrite an input, including hardlink aliases.
    media.validate_plan(plan, asset_root)
    for asset in plan['assets'].values():
        source = Path(asset_root) / asset['path']
        if output.resolve() == source.resolve() or (output.exists() and os.path.samefile(output, source)):
            media.fail('Output aliases an input asset')
    with tempfile.TemporaryDirectory(prefix='.template-render-', dir=output.parent) as directory:
        work = Path(directory)
        plan, paths, evidence, font, font_info = media.preflight(
            plan, asset_root, ffmpeg, ffprobe, budget, work)
        clips = []
        color = {'indigo': '0x6366f1', 'purple': '0x8b5cf6'}[plan['brand']['color_id']]
        for scene in plan['scenes']:
            budget.check()
            index = scene['index']
            overlay = work / f'overlay{index}.png'
            media.overlay_image(scene, plan, paths, font, overlay)
            source = paths[scene['media_asset']]
            kind = plan['assets'][scene['media_asset']]['kind']
            clip = work / f'clip{index}.mp4'
            args = [ffmpeg, '-hide_banner', '-v', 'error', '-xerror', '-y', '-threads', '1']
            if kind == 'image':
                args += ['-loop', '1', '-framerate', '30']
            args += ['-i', source.name, '-loop', '1', '-framerate', '30', '-i', overlay.name]
            x, y, width, height = media.LAYOUTS[plan['layout_id']]['media']
            # Only closed integer rectangles/palette enter filters, never user text.
            filters = (f'[0:v]fps=30,scale={width}:{height}:force_original_aspect_ratio=decrease,'
                       f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color},setsar=1,'
                       f'pad=1080:1920:{x}:{y}:color={color}[base];'
                       '[base][1:v]overlay=0:0,format=yuv420p[out]')
            args += ['-filter_complex_threads', '1', '-filter_complex', filters,
                     '-map', '[out]', '-an', '-frames:v', str(scene['duration_frames']),
                     '-r', '30', '-c:v', 'libx264', '-threads', '1', '-preset', 'veryfast',
                     '-crf', '23', clip.name]
            budget.run(args, cwd=work)
            clips.append(clip)
        (work / 'concat.txt').write_text(''.join(f"file '{p.name}'\n" for p in clips), encoding='utf-8')
        candidate = work / 'result.mp4'
        args = [ffmpeg, '-v', 'error', '-xerror', '-y', '-f', 'concat', '-safe', '1', '-i', 'concat.txt']
        voice = plan['voice']
        if voice['mode'] == 'file':
            args += ['-i', paths[voice['asset']].name, '-map', '0:v:0', '-map', '1:a:0',
                     '-af', 'apad', '-c:a', 'aac', '-b:a', '128k', '-t', str(plan['total_frames']/30)]
        else:
            args += ['-map', '0:v:0', '-an']
        args += ['-c:v', 'copy', '-movflags', '+faststart', candidate.name]
        budget.run(args, cwd=work)
        actual = media.probe(candidate, ffprobe, budget, count=True)
        video = [s for s in actual['streams'] if s['codec_type'] == 'video']
        if len(video) != 1:
            media.fail('Output video stream count mismatch')
        stream = video[0]
        if (stream.get('codec_name') != 'h264' or stream.get('width') != 1080
                or stream.get('height') != 1920 or Fraction(stream.get('avg_frame_rate', '0')) != 30
                or int(stream.get('nb_read_frames', -1)) != plan['total_frames']
                or abs(media.duration(stream) - plan['total_frames']/30) > 1/30):
            media.fail('Output frame/canvas/fps/duration verification failed')
        audio = [s for s in actual['streams'] if s['codec_type'] == 'audio']
        if voice['mode'] == 'file':
            if len(audio) != 1 or abs(media.duration(audio[0]) - plan['total_frames']/30) > .05:
                media.fail('Output voice duration verification failed')
        elif audio:
            media.fail('Unexpected output audio')
        budget.run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1', '-i', str(candidate), '-f', 'null', '-'])
        budget.check()
        os.replace(candidate, output)
    return {'schema': 'voxdub.template-render-result.v1', 'status': 'ready_for_review',
            'output': str(output), 'plan_sha256': media.ts._hash(plan),
            'duration_s': plan['total_frames']/30, 'total_frames': plan['total_frames'],
            'font': font_info, 'assets': evidence, 'output_probe': actual,
            'voice_policy': 'reject-longer-pad-shorter-with-silence-v1',
            'requires_human_review': True}
