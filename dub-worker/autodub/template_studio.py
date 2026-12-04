"""T1 local declarative compiler; not a renderer or media verifier.

API: project dictionaries follow schemas/template-project.v1.json; asset_root is
explicit and never persisted as an absolute machine path. Template SHA256 covers
exact source bytes, all other hashes cover canonical UTF-8 JSON. Metadata and
provenance are user declarations, NEVER probe/legal/AI-review evidence. Character
and newline limits are enforced here; glyph width, real wrapped lines, codec,
alpha, source/voice timing and resource budgets require T2 probe/render evidence.
Snapshots contain only a compile stage, with no render/export/review completion.
No TTS, copying/importing assets, downloading, shell commands or renderer dispatch.
"""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re

from autodub.utils import save_json_atomic

_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_DIR = _ROOT / 'templates' / 'original'
SCHEMA_DIR = _ROOT / 'schemas'
COMPILER_VERSION = 'voxdub.template-compiler.v1'
PLAN_VERSION = 'voxdub.template-plan.v1'
CAPABILITIES = frozenset({'image-loop', 'text', 'layout', 'logo', 'voice-timing'})
# No Studio capability has actual renderer evidence in T1. Caller claims cannot
# upgrade this registry. T2 must supply an audited adapter before enabling render.
ACTUAL_RENDERER_CAPABILITIES = frozenset()


class TemplateStudioError(ValueError):
    def __init__(self, code, path, message):
        self.code, self.path, self.message = code, path, message
        super().__init__(f'{code} at {path}: {message}')


def _fail(code, path, message):
    raise TemplateStudioError(code, path, message)


def canonical_json(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(',', ':'),
                          ensure_ascii=False, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError) as exc:
        _fail('INVALID_JSON', '$', str(exc))


def _hash(value):
    return hashlib.sha256(canonical_json(value)).hexdigest()


def _copy(value):
    return json.loads(canonical_json(value))


def _read(path, raw=None):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                _fail('DUPLICATE_KEY', key, 'Remove duplicate JSON key')
            result[key] = value
        return result
    try:
        return json.loads(Path(path).read_text(encoding='utf-8') if raw is None else raw.decode('utf-8'),
                          object_pairs_hook=pairs,
                          parse_constant=lambda x: _fail('INVALID_JSON', '$', x))
    except (OSError, ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, TemplateStudioError):
            raise
        _fail('READ_FAILED', str(path), str(exc))


def _validate(value, schema, path='$'):
    """Small strict evaluator for the checked-in schemas' closed JSON subset."""
    if 'oneOf' in schema:
        for variant in schema['oneOf']:
            if canonical_json(value) == canonical_json(variant['const']):
                return
        _fail('INVALID_TEMPLATE', path, 'Unsupported original template definition/version')
    if 'enum' in schema and not any(type(value) is type(v) and value == v for v in schema['enum']):
        _fail('UNSUPPORTED_VALUE', path, 'Unknown value/version/capability')
    kind = schema.get('type')
    valid = {'object': type(value) is dict, 'array': type(value) is list,
             'string': type(value) is str, 'integer': type(value) is int,
             'number': type(value) in (int, float), 'boolean': type(value) is bool}
    if kind and not valid[kind]:
        _fail('INVALID_TYPE', path, f'Expected {kind}')
    if kind in ('number', 'integer'):
        if (type(value) is float and not math.isfinite(value)) or not schema.get('minimum', value) <= value <= schema.get('maximum', value):
            _fail('OUT_OF_RANGE', path, 'Number must be finite and within limits')
    if kind == 'string':
        if not schema.get('minLength', 0) <= len(value) <= schema.get('maxLength', len(value)):
            _fail('INVALID_LENGTH', path, 'Text length outside limits')
        if 'pattern' in schema and not re.fullmatch(schema['pattern'], value):
            _fail('INVALID_FORMAT', path, 'Invalid string format')
    if kind == 'array':
        if not schema.get('minItems', 0) <= len(value) <= schema.get('maxItems', len(value)):
            _fail('INVALID_COUNT', path, 'Array size outside limits')
        for i, item in enumerate(value):
            _validate(item, schema['items'], f'{path}[{i}]')
    if kind == 'object':
        if len(value) > schema.get('maxProperties', len(value)):
            _fail('INVALID_COUNT', path, 'Too many fields')
        for key in schema.get('required', []):
            if key not in value:
                _fail('MISSING_FIELD', f'{path}.{key}', 'Required field')
        for key, item in value.items():
            if type(key) is not str:
                _fail('INVALID_TYPE', path, 'Object keys must be strings')
            rule = schema.get('properties', {}).get(key, schema.get('additionalProperties', False))
            if rule is False:
                _fail('UNKNOWN_FIELD', f'{path}.{key}', 'Remove unknown field')
            _validate(item, rule, f'{path}.{key}')


def list_templates():
    return [load_template(name) for name in ('product-focus', 'service-steps', 'announcement')]


def _template_source(template_id):
    if template_id not in ('product-focus', 'service-steps', 'announcement'):
        _fail('UNKNOWN_TEMPLATE', '$.template.id', 'Select an original template')
    path = TEMPLATE_DIR / f'{template_id}.json'
    try:
        raw = path.read_bytes()
    except OSError as exc:
        _fail('READ_FAILED', '$.template', str(exc))
    template = _read(path, raw)
    _validate(template, _read(SCHEMA_DIR / 'template.v1.json'), '$.template')
    return template, hashlib.sha256(raw).hexdigest()


def load_template(template_id):
    """Return a detached validated definition. Hash exact file bytes separately."""
    return _template_source(template_id)[0]


def _asset_file(root, relative, field):
    p = PurePosixPath(relative)
    if (p.is_absolute() or '\\' in relative or ':' in relative or
            any(part in ('', '.', '..') for part in relative.split('/'))):
        _fail('UNSAFE_PATH', field, 'Use a root-relative POSIX path without traversal')
    candidate = root
    for part in p.parts:
        candidate = candidate / part
        if candidate.is_symlink():
            _fail('UNSAFE_PATH', field, 'Symlinks are forbidden')
    try:
        candidate.resolve(strict=True).relative_to(root)
        if not candidate.is_file():
            raise ValueError('Not a regular file')
    except (OSError, ValueError, RuntimeError) as exc:
        _fail('ASSET_PATH', field, str(exc))
    return candidate


def _check_assets(project, asset_root):
    try:
        root = Path(asset_root).resolve(strict=True)
        if not root.is_dir():
            raise ValueError('Asset root must be a directory')
    except (OSError, ValueError, RuntimeError) as exc:
        _fail('ASSET_ROOT', '$.assets', str(exc))
    extensions = {'image': {'.png', '.jpg', '.jpeg'}, 'video': {'.mp4'},
                  'logo': {'.png'}, 'voice': {'.wav'}}
    for key, asset in project['assets'].items():
        if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', key):
            _fail('INVALID_ASSET_ID', '$.assets', 'Use simple asset identifiers')
        field = f'$.assets.{key}'
        path = _asset_file(root, asset['path'], field + '.path')
        if path.suffix.lower() not in extensions[asset['kind']]:
            _fail('UNSUPPORTED_ASSET', field, 'Extension outside import allowlist; content still unprobed')
        try:
            digest = hashlib.sha256()
            size = 0
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    size += len(chunk)
                    digest.update(chunk)
        except OSError as exc:
            _fail('ASSET_READ', field, str(exc))
        if size != asset['size'] or digest.hexdigest() != asset['sha256']:
            _fail('ASSET_CHANGED', field, 'Reimport changed asset')


def validate_project(project, asset_root):
    """Validate declarations/hashes, not codecs or rights; return detached data."""
    _validate(project, _read(SCHEMA_DIR / 'template-project.v1.json'))
    canonical_json(project)
    template, digest = _template_source(project['template']['id'])
    if project['template']['sha256'] != digest:
        _fail('TEMPLATE_CHANGED', '$.template.sha256', 'Recompile against exact template source')
    bindings, assets = project['bindings'], project['assets']
    allowed = {s['id'] for s in template['slots']}
    if set(bindings) - allowed:
        _fail('UNKNOWN_SLOT', '$.bindings', 'Remove extra slots')
    used = set()
    for slot in template['slots']:
        key, kind = slot['id'], slot['kind']
        field = f'$.bindings.{key}'
        if key not in bindings:
            if slot['required']:
                _fail('MISSING_SLOT', field, 'Fill required slot')
            continue
        value = bindings[key]
        if kind == 'text':
            if not value.strip():
                _fail('BLANK_TEXT', field, 'Enter nonblank text')
            if len(value) > slot['max_length'] or len(value.splitlines()) > slot['max_lines']:
                _fail('TEXT_OVERFLOW', field, 'Shorten text; actual wrapped width remains a T2 check')
        else:
            if value not in assets:
                _fail('MISSING_ASSET', field, 'Reference an asset manifest entry')
            expected = {'image', 'video'} if kind == 'media' else {kind}
            if assets[value]['kind'] not in expected:
                _fail('ASSET_KIND', field, 'Wrong asset kind')
            used.add(value)
    voice = project['voice']
    if voice['mode'] == 'none':
        if 'asset' in voice or 'voice' in bindings:
            _fail('VOICE_MISMATCH', '$.voice', 'No voice must have no voice asset/binding')
    elif voice.get('asset') != bindings.get('voice') or 'asset' not in voice:
        _fail('VOICE_MISMATCH', '$.voice.asset', 'File voice must match its slot')
    if used != set(assets):
        _fail('UNUSED_ASSET', '$.assets', 'Manifest must contain exactly bound assets')
    _check_assets(project, asset_root)
    return _copy(project)


def compile_project(project, asset_root):
    project = validate_project(project, asset_root)
    template = load_template(project['template']['id'])
    count = len(template['scenes'])
    if not 1 <= count <= 8:
        _fail('INVALID_COUNT', '$.template.scenes', 'At most eight scenes')
    frames = project['duration_seconds'] * 30
    base, remainder = divmod(frames, count)
    scenes, start = [], 0
    for i, scene in enumerate(template['scenes']):
        duration = base + (i < remainder)
        scenes.append({'index': i, 'start_frame': start, 'duration_frames': duration,
                       'media_asset': project['bindings'][scene['media']],
                       'text': {key: project['bindings'][key] for key in scene['text']}})
        start += duration
    required = set(template['required_capabilities'])
    required.update(key for key in ('logo',) if key in project['bindings'])
    if project['voice']['mode'] == 'file':
        required.add('voice-timing')
    plan = {'schema_version': PLAN_VERSION, 'compiler_version': COMPILER_VERSION,
            'project_sha256': _hash(project), 'template': project['template'],
            'canvas': template['canvas'], 'layout_id': template['layout_id'],
            'fit': 'contain', 'transition': 'cut', 'total_frames': frames,
            'scenes': scenes, 'brand': project['brand'], 'voice': project['voice'],
            'logo_asset': project['bindings'].get('logo'), 'assets': project['assets'],
            'required_capabilities': sorted(required), 'media_evidence': 'unprobed-declarations'}
    return _copy(plan)


def save_snapshot(project, path, asset_root):
    project = validate_project(project, asset_root)
    plan = compile_project(project, asset_root)
    payload = {'schema_version': 'voxdub.template-snapshot.v1', 'project': project,
               'plan': plan, 'plan_sha256': _hash(plan), 'stage': 'compiled'}
    snapshot = {**payload, 'snapshot_sha256': _hash(payload)}
    try:
        save_json_atomic(snapshot, str(path))
    except OSError as exc:
        _fail('SAVE_FAILED', str(path), str(exc))
    return snapshot


def load_snapshot(path, asset_root):
    snapshot = _read(path)
    keys = {'schema_version', 'project', 'plan', 'plan_sha256', 'stage', 'snapshot_sha256'}
    if type(snapshot) is not dict or set(snapshot) != keys:
        _fail('INVALID_SNAPSHOT', '$', 'Unknown or missing snapshot fields')
    if snapshot['schema_version'] != 'voxdub.template-snapshot.v1' or snapshot['stage'] != 'compiled':
        _fail('INVALID_SNAPSHOT', '$.schema_version', 'Only v1 compile snapshots supported')
    payload = {k: v for k, v in snapshot.items() if k != 'snapshot_sha256'}
    if snapshot['snapshot_sha256'] != _hash(payload):
        _fail('SNAPSHOT_TAMPERED', '$.snapshot_sha256', 'Snapshot checksum mismatch')
    plan = compile_project(snapshot['project'], asset_root)
    if canonical_json(plan) != canonical_json(snapshot['plan']) or _hash(plan) != snapshot['plan_sha256']:
        _fail('STALE_COMPILE', '$.plan', 'Compiler/input changed; recompile')
    return snapshot


def render_project(project, output, *, asset_root, ffmpeg_path='ffmpeg',
                   ffprobe_path='ffprobe', total_timeout_s=240, stage_timeout_s=90):
    """Explicit T2 rendering, with independent real-media preflight in the engine.

    Compile alone and caller capability claims never authorize render/export.
    Output remains ready_for_review, not a user-approved export.
    """
    from storyboard_renderer import render_template_plan
    plan = compile_project(project, asset_root)
    return render_template_plan(plan, output, asset_root=asset_root,
                                ffmpeg_path=ffmpeg_path, ffprobe_path=ffprobe_path,
                                total_timeout_s=total_timeout_s,
                                stage_timeout_s=stage_timeout_s)


def prepare_render(project, output=None, *, asset_root):
    """Preflight only. Never create output or invoke the legacy renderer in T1."""
    plan = compile_project(project, asset_root)
    missing = sorted(set(plan['required_capabilities']) - ACTUAL_RENDERER_CAPABILITIES)
    _fail('MISSING_RENDERER_CAPABILITIES', '$.required_capabilities',
          'T2 adapter required: ' + ', '.join(missing) + '; actual media probe and text measurement also required')
