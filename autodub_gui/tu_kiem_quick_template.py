"""Offline QUICK runtime/resource smoke; never human or GUI acceptance.

CLI requires a frozen Windows executable. exercise() is also available for clearly
labelled source verification, without pytest, settings, providers or demo assets.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import marshal
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import wave

FLAG = '--tu-kiem-quick-template'


def file_record(path):
    path = Path(path).resolve(strict=True)
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return dict(path=str(path), size=path.stat().st_size, sha256=digest.hexdigest())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def rejected(action, error, contains=None):
    try:
        action()
    except error as exc:
        if contains:
            require(contains in str(exc), 'Unexpected rejection: ' + str(exc))
        return dict(rejected=True, exception_type=type(exc).__name__, message=str(exc))
    raise RuntimeError('Unsafe operation accepted')


def exercise(root, evidence):
    """Use a NEW owned evidence directory; bounded genuine compiler/lifecycle/render."""
    from PIL import Image, ImageDraw
    from autodub import quick_template as qt, quick_template_media as qm
    from autodub import quick_template_renderer as qr, quick_template_project as qp
    from autodub import template_studio as ts, template_media as tm

    root = Path(root)
    deadline = time.monotonic() + 300
    def remaining():
        value = deadline - time.monotonic()
        require(value > 0, 'Total 300-second smoke budget exhausted')
        return min(30, value)
    def run(args):
        record = dict(argv=[str(x) for x in args], exit_code=None, timed_out=False)
        evidence.setdefault('commands', []).append(record)
        try:
            result = subprocess.run(record['argv'], capture_output=True, timeout=remaining())
        except subprocess.TimeoutExpired:
            record['timed_out'] = True
            raise
        record['exit_code'] = result.returncode
        record['stderr'] = result.stderr.decode('utf-8', 'replace')[-4000:]
        require(result.returncode == 0, 'Tool failed: ' + str(record))
        return result.stdout

    evidence.update(stage='resources', human_review=False, human_listening=False,
                    gui_playback_tested=False, windows_uat_verified=False,
                    budget=dict(total_cooperative_seconds=300, direct_stage_seconds=30,
                                lifecycle_renderer_stage_ceiling_seconds=90))
    evidence['modules'] = {}
    for module in (qt, qm, qr, qp, ts, tm, sys.modules[__name__]):
        path = Path(module.__file__)
        if path.is_file():
            record = file_record(path)
        else:
            code = module.__loader__.get_code(module.__name__)
            record = dict(path=str(path), hash_kind='loader-code-marshal',
                          sha256=hashlib.sha256(marshal.dumps(code)).hexdigest())
        evidence['modules'][module.__name__] = record
    evidence['resources'] = [file_record(ts.SCHEMA_DIR / name) for name in
                             ('quick-profile.v1.json', 'quick-project.v1.json', 'template-plan.v2.json')]
    evidence['resources'] += [file_record(ts._ROOT / 'templates' / 'quick' / (name + '.json'))
                              for name in qt.PROFILE_HASHES]
    from PIL import ImageFont
    bundled_font = ts._ROOT / "fonts" / "BarlowCondensed-Regular.ttf"
    bundled = file_record(bundled_font)
    require(bundled["sha256"] == "dd8271eb0ced7add028539113155a99000c1e62dee2dc48a1b2765c00f4862ab", "Bundled font hash mismatch")
    ImageFont.truetype(str(bundled_font), 52).getmask("Tiếng Việt")
    evidence["bundled_font"] = bundled
    _, font = tm.font_evidence()
    evidence['font'] = font
    tools = {}
    evidence['tools'] = tools
    for name in ('ffmpeg', 'ffprobe'):
        path = shutil.which(name)
        require(path is not None, 'Missing required local tool: ' + name)
        tools[name] = file_record(path)
        tools[name]['version'] = run([path, '-version']).decode('utf-8', 'replace').splitlines()[0]
    ffmpeg = tools['ffmpeg']['path']
    assets = root / 'owned-media'; assets.mkdir()
    image = Image.new('RGB', (120, 200), (30, 80, 140))
    ImageDraw.Draw(image).rectangle((10, 20, 50, 140), fill=(240, 170, 40))
    image.save(assets / 'ảnh.png')
    run([ffmpeg, '-v', 'error', '-nostdin', '-f', 'lavfi', '-i',
         'testsrc2=s=120x200:r=30:d=0.4', '-an', '-c:v', 'libx264',
         '-threads', '1', '-filter_threads', '1', '-pix_fmt', 'yuv420p', str(assets / 'clip.mp4')])
    with wave.open(str(assets / 'tone.wav'), 'wb') as wav:
        wav.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b''.join(struct.pack('<h', 2000 if i % 20 < 10 else -2000) for i in range(800)))
    source_records = [file_record(path) for path in sorted(assets.iterdir())]
    evidence.update(sources=source_records, profiles=[])
    # Inherit one shared lifecycle budget rather than renewing 240s for each call.
    budget = tm.Budget(max(.001, deadline-time.monotonic()), 30)
    token = qp._OPERATION.set(budget)
    try:
        for name, profile_hash in qt.PROFILE_HASHES.items():
            remaining()
            evidence['stage'] = name
            p = dict(schema_version='voxdub.quick-project.v1', revision=0,
                     profile=dict(id=name, version=1, sha256=profile_hash),
                     media=['image', 'clip'], assets={}, text={'headline': 'Kiểm tra tiếng Việt'},
                     brand={}, edits={key: {'duration_frames': 6} for key in ('image', 'clip')},
                     audio={'mode': 'wav', 'asset': 'voice'})
            for key, filename, kind in (('image', 'ảnh.png', 'image'), ('clip', 'clip.mp4', 'video'), ('voice', 'tone.wav', 'voice')):
                info = file_record(assets / filename)
                p['assets'][key] = dict(path=filename, size=info['size'], sha256=info['sha256'], kind=kind,
                    declaration=dict(source='local deterministic smoke generator', owner='smoke fixture author',
                                     license='owned test media', consent=True, ai_origin=False))
            inspected = qm.inspect_quick_assets(p, asset_root=assets, total_timeout_s=remaining(), stage_timeout_s=30)
            plan = qt.compile_quick_project(p, asset_root=assets, media_evidence=inspected)
            record = dict(id=name, plan_sha256=ts._hash(plan), total_frames=plan['total_frames'], negatives={})
            evidence['profiles'].append(record)
            expected_codes = dict(missing_rights='RIGHTS_REQUIRED', unknown_profile='UNSUPPORTED_VALUE',
                                  hash_tamper='ASSET_CHANGED', stale='STALE_EVIDENCE')
            for case, expected_code in expected_codes.items():
                bad = copy.deepcopy(p)
                if case == 'missing_rights': bad['assets']['image']['declaration']['consent'] = False
                elif case == 'unknown_profile': bad['profile']['id'] = 'unknown'
                elif case == 'hash_tamper': bad['assets']['image']['sha256'] = '0' * 64
                else: bad['revision'] += 1
                record['negatives'][case] = rejected(
                    lambda: qt.compile_quick_project(bad, asset_root=assets, media_evidence=inspected), ts.TemplateStudioError, expected_code)
            draft = qp.QuickTemplateProject.create(p, asset_root=assets)
            try:
                snapshot = draft.save_as(root / (name + '-snapshot'))
                reopened = qp.QuickTemplateProject.load(snapshot)
                try:
                    require(reopened.receipt is None, 'Snapshot restored review receipt')
                    record['reopen_export_blocked'] = rejected(lambda: reopened.export(root / 'reopened.mp4'), ValueError, 'missing or stale')
                finally:
                    reopened.cleanup()
                receipt = draft.render()
                record['receipt'] = receipt
                result = receipt['result']
                require(result['total_frames'] == plan['total_frames'] == 12, 'Frame count mismatch')
                require(result['font'] == font, 'Font binding mismatch')
                record['unreviewed_export_blocked'] = rejected(lambda: draft.export(root / (name + '-export.mp4')), ValueError, 'review required')
                require(not (root / (name + '-export.mp4')).exists(), 'Blocked export wrote bytes')
                output = Path(result['output'])
                # Retain an integrity copy for decoding; never call this a lifecycle export.
                retained = root / (name + '-runtime.mp4')
                with output.open('rb') as src, retained.open('xb') as dst:
                    shutil.copyfileobj(src, dst)
                record['integrity_copy'] = file_record(retained)
                require(record['integrity_copy']['sha256'] == receipt['output']['sha256'], 'Output hash mismatch')
                probe = json.loads(run([tools['ffprobe']['path'], '-v', 'error', '-count_frames', '-show_streams', '-of', 'json', str(retained)]))
                video, = [s for s in probe['streams'] if s['codec_type'] == 'video']
                require((video['width'], video['height'], int(video['nb_read_frames']), video['avg_frame_rate']) == (1080, 1920, 12, '30/1'), 'Decoded geometry/timing mismatch')
                record['decode_probe'] = probe
                frames = run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1', '-i', str(retained), '-an',
                              '-vf', 'scale=16:16', '-filter_threads', '1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'])
                require(len(frames) == 12*16*16*3 and max(frames) > 0, 'Full frame decode failed')
                record['decoded_frames'] = dict(count=12, bytes=len(frames), sha256=hashlib.sha256(frames).hexdigest())
                pcm = run([ffmpeg, '-v', 'error', '-xerror', '-threads', '1', '-i', str(retained), '-vn', '-ac', '1', '-f', 's16le', '-'])
                peak = max((abs(v[0]) for v in struct.iter_unpack('<h', pcm)), default=0)
                require(peak > 100, 'Decoded tone missing')
                record['decoded_audio'] = dict(bytes=len(pcm), peak=peak, sha256=hashlib.sha256(pcm).hexdigest())
                changed = draft.project; changed['text'] = {'cta': 'Đã thay đổi'}
                draft.edit(changed)
                require(draft.receipt is None, 'Edit retained stale receipt')
                record['stale_export_blocked'] = rejected(lambda: draft.export(root / 'stale.mp4'), ValueError, 'missing or stale')
                require(not (root / 'stale.mp4').exists(), 'Stale export wrote bytes')
            finally:
                draft.cleanup()
            require([file_record(Path(r['path'])) for r in source_records] == source_records, 'Owned sources changed')
    finally:
        qp._OPERATION.reset(token)
    evidence['stage'] = 'complete'


def chay(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(FLAG, action='store_true', required=True)
    parser.add_argument('--bang-chung', required=True)
    args = parser.parse_args(argv)
    root = Path(args.bang_chung).absolute()
    # Do not resolve away symlinks, reuse directories or create missing parents.
    if not Path(args.bang_chung).is_absolute() or any(p.is_symlink() for p in (root, *root.parents)):
        return 2
    try:
        root.mkdir(exist_ok=False)
    except OSError:
        return 2
    evidence = dict(ok=False, stage='platform', frozen=bool(getattr(sys, 'frozen', False)),
                    platform=sys.platform, executable=sys.executable, human_review=False,
                    human_listening=False, gui_playback_tested=False, windows_uat_verified=False,
                    review_acknowledgement='none; export must remain blocked',
                    evidence_kind='packaged-runtime-resource-smoke', profiles=[])
    started = time.monotonic()
    code = 4
    try:
        require(sys.platform == 'win32' and evidence['frozen'], 'Requires frozen Windows executable; no source fallback')
        evidence['executable_record'] = file_record(sys.executable)
        # Process-local offline guard, including unexpected future Python calls.
        # Local FFmpeg inputs use the renderer's file/pipe protocol allowlist.
        def offline(event, arguments):
            if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto'):
                raise RuntimeError('Offline QUICK smoke: network disabled')
        sys.addaudithook(offline)
        from autodub_gui import _frozen
        _frozen.init()
        exercise(root, evidence)
        evidence['ok'] = True
        code = 0
    except Exception as exc:
        evidence.update(exception_type=type(exc).__name__, exception=str(exc))
    evidence.update(exit_code=code, elapsed_seconds=round(time.monotonic()-started, 3))
    try:
        with (root / 'result.json').open('x', encoding='utf-8') as stream:
            json.dump(evidence, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    except OSError:
        return 4
    return code


if __name__ == '__main__':
    raise SystemExit(chay(sys.argv[1:]))
