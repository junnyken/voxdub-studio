"""Additive quick compiler. Caller evidence is NOT permission to render/export.

QT1b must inspect private media again at its execution boundary. No renderer is
registered here; declarations are user assertions, never legal verification.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
import unicodedata

from autodub import template_studio as ts

COMPILER_VERSION = 'voxdub.quick-compiler.v1'
PROFILE_SHA256 = 'b576ca354066d8dc2916b5d1a4efce951922217be52db30c366302b6bf1aadf2'

PROFILE_HASHES = {'product-clean': PROFILE_SHA256, 'service-rhythm': '0e0c2764b06fef9c9534e1768f21a1e484fac5f3bb05390689c67ea69cdc8269', 'announcement-story': '735c5fcc896e4e2f134178046d4f473dbb173c86bf93d0162ec653a4533fe96b'}


def _error(code, field, message):
    ts._fail(code, field, message)


def _compiler_sha256():
    """v1 identity: SHA-256 of exact source bytes, not a bytecode digest.

    Frozen builds ship the same source as data. Verify it against loader code
    before trusting it; never manufacture a .py or substitute a constant hash.
    This identifies this module only, not its transitive dependencies or runtime.
    """
    try:
        loader = __spec__.loader
        code = loader.get_code(__name__)
        if code is None:
            raise ValueError('loader returned no compiler code')
        if getattr(sys, 'frozen', False):
            from autodub.utils import bundled_file
            raw = Path(bundled_file('autodub', 'quick_template.py')).resolve(strict=True).read_bytes()
        else:
            # get_data preserves exact bytes, including newlines, in zipimport.
            path = Path(__file__)
            raw = path.read_bytes() if path.is_file() else loader.get_data(__file__)
        expected = compile(raw, code.co_filename, 'exec', dont_inherit=True,
                           optimize=sys.flags.optimize)
        if expected != code:
            raise ValueError('compiler source does not match loader code')
    except (OSError, AttributeError, TypeError, ValueError, SyntaxError, ImportError) as exc:
        _error('COMPILER_IDENTITY_UNAVAILABLE', '$.compiler_sha256',
               'Cannot verify exact compiler source identity: ' + str(exc))
    return hashlib.sha256(raw).hexdigest()


def _schema(name):
    return ts._read(ts.SCHEMA_DIR / name)


def _project(project, asset_root, *, check_assets=True):
    ts.canonical_json(project)
    p = ts._copy(project)
    # null and blank text have no overlay; no fabricated placeholder text.
    if type(p) is dict and type(p.get('text')) is dict:
        p['text'] = {k: unicodedata.normalize('NFC', v) if type(v) is str else v
                     for k, v in p['text'].items()
                     if not (k in ('headline', 'cta') and
                             (v is None or (type(v) is str and not v.strip())))}
    ts._validate(p, _schema('quick-project.v1.json'))
    profile_id = p['profile']['id']
    raw = (ts._ROOT / ('templates/quick/' + profile_id + '.json')).read_bytes()
    profile = ts._read('product-clean', raw)
    ts._validate(profile, _schema('quick-profile.v1.json'))
    if hashlib.sha256(raw).hexdigest() != PROFILE_HASHES[profile_id] or p['profile']['sha256'] != PROFILE_HASHES[profile_id]:
        _error('PROFILE_CHANGED', '$.profile', 'Use the checked-in pinned profile')
    ids, assets = p['media'], p['assets']
    if len(set(ids)) != len(ids):
        _error('DUPLICATE_MEDIA', '$.media', 'Each media ID must be unique')
    if set(p['edits']) - set(ids):
        _error('UNKNOWN_MEDIA', '$.edits', 'Edits must reference selected media')
    used = set(ids)
    for key in ids:
        if key not in assets or assets[key]['kind'] not in ('image', 'video'):
            _error('ASSET_KIND', '$.media.' + key, 'Select image/video assets')
        edit = p['edits'].get(key, {})
        if ('focal_x' in edit or 'focal_y' in edit) and edit.get('fit', profile['fit']) != 'cover':
            _error('CROP_POLICY', '$.edits.' + key, 'Focal coordinates require explicit cover')
        if assets[key]['kind'] == 'image' and edit.get('trim_in_frames', 0):
            _error('IMAGE_TRIM', '$.edits.' + key, 'Images have no trim-in')
    audio = p['audio']
    if audio['mode'] == 'none' and 'asset' in audio:
        _error('AUDIO_POLICY', '$.audio', 'None mode cannot bind audio')
    if audio['mode'] == 'wav':
        key = audio.get('asset')
        if key not in assets or assets[key]['kind'] != 'voice':
            _error('AUDIO_POLICY', '$.audio.asset', 'Select a WAV voice asset')
        used.add(key)
    if used != set(assets):
        _error('UNUSED_ASSET', '$.assets', 'Only selected media and WAV supported in QT1a')
    for key, asset in assets.items():
        d = asset['declaration']
        if not d['consent'] or d['ai_origin'] or any(not d[x].strip() for x in ('source', 'owner', 'license')):
            _error('RIGHTS_REQUIRED', '$.assets.' + key + '.declaration', 'Supply rights declarations; AI-origin unsupported')
    if check_assets:
        # Reuse path policy, but bound reads: v1's hash helper reads until EOF
        # even if a growing file has exceeded its declared size.
        root = Path(asset_root).resolve(strict=True)
        extensions = {'image': {'.png', '.jpg', '.jpeg'}, 'video': {'.mp4'}, 'voice': {'.wav'}}
        for key, asset in assets.items():
            path = ts._asset_file(root, asset['path'], '$.assets.' + key)
            if path.suffix.lower() not in extensions[asset['kind']]:
                _error('UNSUPPORTED_ASSET', '$.assets.' + key, 'Extension outside allowlist')
            if path.stat().st_size != asset['size']:
                _error('ASSET_CHANGED', '$.assets.' + key, 'Reimport changed asset')
            digest, size = hashlib.sha256(), 0
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    size += len(chunk)
                    if size > asset['size']:
                        _error('ASSET_CHANGED', '$.assets.' + key, 'Asset grew during hash check')
                    digest.update(chunk)
            if size != asset['size'] or digest.hexdigest() != asset['sha256']:
                _error('ASSET_CHANGED', '$.assets.' + key, 'Reimport changed asset')
    return p, profile


def _evidence(project, evidence):
    if type(evidence) is not dict or set(evidence) != {'schema_version', 'project_sha256', 'assets', 'tool_versions'}:
        _error('INVALID_EVIDENCE', '$.media_evidence', 'Closed inspection evidence required')
    if evidence['schema_version'] != 'voxdub.quick-media-evidence.v1' or evidence['project_sha256'] != ts._hash(project):
        _error('STALE_EVIDENCE', '$.media_evidence', 'Inspect this exact project again')
    if type(evidence['tool_versions']) is not dict or set(evidence['tool_versions']) != {'ffmpeg', 'ffprobe'} or any(type(v) is not str or not v for v in evidence['tool_versions'].values()):
        _error('INVALID_EVIDENCE', '$.tool_versions', 'Tool versions required')
    if type(evidence['assets']) is not dict or set(evidence['assets']) != set(project['assets']):
        _error('INVALID_EVIDENCE', '$.assets', 'Evidence asset set mismatch')
    for key, asset in project['assets'].items():
        e = evidence['assets'][key]
        fields = {'sha256', 'kind', 'width', 'height', 'probe'}
        if asset['kind'] == 'video': fields.add('usable_frames_30')
        if asset['kind'] == 'voice': fields.update(('audio_samples', 'sample_rate'))
        if type(e) is not dict or set(e) != fields or e.get('sha256') != asset['sha256'] or e.get('kind') != asset['kind']:
            _error('INVALID_EVIDENCE', '$.assets.' + key, 'Evidence/hash/kind mismatch')
        for field in fields - {'sha256', 'kind', 'probe'}:
            value = e[field]
            minimum = 0 if asset['kind'] == 'voice' and field in ('width', 'height') else 1
            if type(value) is not int or not minimum <= value <= 1000000000:
                _error('INVALID_EVIDENCE', '$.assets.' + key + '.' + field, 'Bounded integer required')
        if type(e['probe']) is not dict:
            _error('INVALID_EVIDENCE', '$.assets.' + key, 'Probe object required')
    ts.canonical_json(evidence)


def compile_quick_project(project, *, asset_root, media_evidence):
    """Compile only: on-disk hashes plus caller evidence, never execution approval."""
    p, profile = _project(project, asset_root)
    _evidence(project, media_evidence)
    durations, available = [], []
    for key in p['media']:
        edit = p['edits'].get(key, {})
        frames = None
        if p['assets'][key]['kind'] == 'video':
            frames = media_evidence['assets'][key]['usable_frames_30'] - edit.get('trim_in_frames', 0)
            if frames < 1:
                _error('SOURCE_SHORT', '$.edits.' + key, 'Trim leaves no decoded frame')
        d = edit.get('duration_frames', min(profile['default_frames'], frames) if frames is not None else profile['default_frames'])
        if frames is not None and d > frames:
            _error('SOURCE_SHORT', '$.edits.' + key, 'Explicit duration exceeds decoded source; no looping/freezing')
        durations.append(d)
        available.append(frames)
    total = sum(durations)
    if total > 1800:
        _error('TIMELINE_LIMIT', '$.edits', 'Shorten timeline to 1800 frames')
    scenes, start, capabilities = [], 0, set()
    for i, key in enumerate(p['media']):
        edit, d = p['edits'].get(key, {}), durations[i]
        overlap = min(12, d // 4, durations[i+1] // 4) if i + 1 < len(durations) else 0
        if available[i] is not None:
            overlap = min(overlap, available[i] - d)
        image = p['assets'][key]['kind'] == 'image'
        capabilities.update(('image-loop', 'ken-burns') if image else ('video',))
        if overlap: capabilities.add({'dissolve': 'dissolve', 'slideleft': 'slide', 'fade': 'fade'}[profile['transition']])
        scene = dict(media_asset=key, start_frame=start, duration_frames=d + overlap,
                     source_in_frame=edit.get('trim_in_frames', 0), source_frames=d + overlap,
                     overlap_out_frames=overlap, fit=edit.get('fit', profile['fit']),
                     motion=dict(effect='ken-burns' if image else 'none', zoom=1.06 if image else 1,
                                 easing='linear', direction='forward' if i % 2 == 0 else 'reverse'), text=p['text'])
        if scene['fit'] == 'cover':
            scene.update(focal_x=edit.get('focal_x', .5), focal_y=edit.get('focal_y', .5))
        scenes.append(scene)
        start += d
    if p['text']:
        from autodub.template_media import font_evidence, wrap_text
        font, _ = font_evidence()
        for key, value in p['text'].items():
            wrap_text(value, font, 900, 3 if key == 'headline' else 4, 320)
        capabilities.update(('text', 'title-fade'))
    if profile['id'] == 'announcement-story':
        capabilities.add('fade')
    audio = dict(mode=p['audio']['mode'], source_video_audio='muted')
    if audio['mode'] == 'wav':
        key = p['audio']['asset']; e = media_evidence['assets'][key]
        if e['audio_samples'] * 30 > total * e['sample_rate']:
            _error('AUDIO_TOO_LONG', '$.audio.asset', 'Shorten WAV or lengthen scenes; no trimming/stretching')
        audio.update(asset=key, audio_samples=e['audio_samples'], sample_rate=e['sample_rate'],
                     pad_silence=e['audio_samples'] * 30 < total * e['sample_rate'], trim=False, codec='aac', bitrate='128k')
        capabilities.add('wav-audio')
    plan = dict(schema_version='voxdub.template-plan.v2', compiler_version=COMPILER_VERSION,
                compiler_sha256=_compiler_sha256(),
                project_sha256=ts._hash(project), profile=p['profile'], revision=p['revision'],
                canvas=dict(width=1080, height=1920, fps=30), scenes=scenes, total_frames=total,
                assets=p['assets'], brand={'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'} | p['brand'],
                audio=audio, required_capabilities=sorted(capabilities), media_evidence=ts._hash(media_evidence))
    ts._validate(plan, _schema('template-plan.v2.json'))
    return ts._copy(plan)


def validate_quick_plan(plan, project, *, asset_root, media_evidence):
    """Independent canonical recompile. Not an execution/media attestation gate."""
    ts._validate(plan, _schema('template-plan.v2.json'))
    expected = compile_quick_project(project, asset_root=asset_root, media_evidence=media_evidence)
    if ts.canonical_json(plan) != ts.canonical_json(expected):
        _error('STALE_PLAN', '$', 'Plan differs from independent compile')
    return expected
