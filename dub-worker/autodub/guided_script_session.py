"""VG7 local session contract; no media acquisition, extraction or authenticity proof.

All operations return detached dictionaries; callers must replace their snapshot.
Media hashes are caller declarations, NOT verified against media bytes here. Rights
are declarations, never legal truth. Hashes bind bytes/revisions, not facts or people.
load_session disables (but preserves) archived confirmations: imported flags cannot assert a human action.
Technical archive caps (not BA/production approval): 5 MiB canonical JSON, 1000
records/attempt candidates total, 100 attempts, 100 revisions/record, 64 KiB/text,
24h source duration, 256 MiB declared media size, JSON depth 12. No source IO.
Paths are portable relative references under a caller-provided existing root;
symlinks are rejected. No attachment parser, job runner, UI or complete workflow.
"""
import copy
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile
from datetime import datetime, timezone

from autodub.script_evidence import build_evidence

SCHEMA = 'guided-script-session-v1'
MAX_BYTES = 5 * 1024 * 1024
STATES = {'partial', 'extracted', 'cancelled', 'timed_out', 'engine_missing',
          'resource_failed', 'failed'}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def _hash(value):
    return hashlib.sha256(_json(value)).hexdigest()


def _fields(value, names):
    if type(value) is not dict or set(value) != set(names.split()):
        raise ValueError('unknown/missing fields or object required')


def _text(value, empty=False):
    if type(value) is not str or len(value.encode('utf-8')) > 65536 or (not empty and not value.strip()):
        raise ValueError('bounded string required')


def _sha(value):
    if type(value) is not str or not re.fullmatch('[0-9a-f]{64}', value):
        raise ValueError('SHA-256 required')


def _number(value, maximum):
    if type(value) not in (int, float) or not 0 <= value <= maximum or not math.isfinite(value):
        raise ValueError('finite bounded number required')


def _integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError('bounded integer required')


def _path(value):
    _text(value)
    if ('\\' in value or ':' in value or '\x00' in value or
            value.startswith('/') or PureWindowsPath(value).is_absolute() or
            any(p in {'', '.', '..'} for p in value.split('/'))):
        raise ValueError('safe relative path required')


def _tree(value, depth=0):
    if depth > 12:
        raise ValueError('JSON depth exceeded')
    if type(value) is dict:
        for key, item in value.items():
            _text(key)
            _tree(item, depth + 1)
    elif type(value) is list:
        for item in value:
            _tree(item, depth + 1)
    elif type(value) is str:
        _text(value, True)
    elif value is not None and type(value) not in (bool, int, float):
        raise ValueError('JSON types only')
    elif type(value) in (int, float):
        _number(abs(value), 1e15)


def _sealed(value, key):
    value[key] = _hash(value)
    return value


def _check(value, key):
    _sha(value[key])
    if value[key] != _hash({k: v for k, v in value.items() if k != key}):
        raise ValueError('hash mismatch')


def _source(source):
    _fields(source, 'source_id media_sha256 hash_status size_bytes duration local_ref rights')
    _text(source['source_id'])
    _sha(source['media_sha256'])
    if source['hash_status'] != 'caller_supplied_unverified':
        raise ValueError('media bytes have not been acquired by this contract')
    _integer(source['size_bytes'], 1, 256 * 1024 * 1024)
    _number(source['duration'], 86400)
    if not source['duration']:
        raise ValueError('positive duration required')
    _path(source['local_ref'])
    rights = source['rights']
    _fields(rights, 'status declarer declared_at scope')
    if rights['status'] not in ('declared', 'unknown'):
        raise ValueError('rights declaration only')
    for key in ('declarer', 'declared_at', 'scope'):
        _text(rights[key], rights['status'] == 'unknown')


def _raw(raw, source):
    _fields(raw, 'record_id source_sha256 type start end original_text quality engine model engine_version options options_hash')
    _text(raw['record_id'])
    if raw['source_sha256'] != source['media_sha256'] or raw['type'] not in ('transcript', 'ocr'):
        raise ValueError('source mismatch or unsupported evidence type')
    _number(raw['start'], source['duration'])
    _number(raw['end'], source['duration'])
    if raw['end'] <= raw['start']:
        raise ValueError('invalid interval')
    _text(raw['original_text'], True)
    if raw['quality'] not in ('unreviewed', 'noisy', 'missing'):
        raise ValueError('initial extraction is never reviewed')
    if raw['quality'] == 'missing' and raw['original_text'].strip():
        raise ValueError('missing extraction cannot contain text')
    for key in ('engine', 'model', 'engine_version'):
        _text(raw[key])
    if type(raw['options']) is not dict or raw['options_hash'] != _hash(raw['options']):
        raise ValueError('options hash mismatch')


def _revision(raw, text, index, parent):
    return _sealed({'revision': index, 'parent_hash': parent,
                    'raw_hash': _hash(raw), 'corrected_text': text}, 'hash')


def _record(raw):
    return {'raw': copy.deepcopy(raw), 'revisions': [_revision(raw, None, 0, None)],
            'confirmations': []}


def _eligible(record):
    revision = record['revisions'][-1]
    text = revision['corrected_text']
    if text is None:
        text = record['raw']['original_text']
    return bool(text.strip()) and (record['raw']['quality'] == 'unreviewed' or
                                  revision['corrected_text'] is not None)


def validate_session(value):
    """Validate integrity, not provenance authenticity; return a detached snapshot."""
    _tree(value)
    if len(_json(value)) > MAX_BYTES:
        raise ValueError('archive cap exceeded')
    _fields(value, 'schema source records attempts active_confirmations snapshot_hash')
    if value['schema'] != SCHEMA:
        raise ValueError('unsupported schema')
    _check(value, 'snapshot_hash')
    _source(value['source'])
    if type(value['records']) is not list or type(value['attempts']) is not list:
        raise ValueError('arrays required')
    _integer(len(value['records']), 0, 1000)
    _integer(len(value['attempts']), 0, 100)
    ids = set()
    for record in value['records']:
        _fields(record, 'raw revisions confirmations')
        raw = record['raw']
        _raw(raw, value['source'])
        if raw['record_id'] in ids:
            raise ValueError('duplicate record ID')
        ids.add(raw['record_id'])
        revisions = record['revisions']
        if type(revisions) is not list:
            raise ValueError('revision array required')
        _integer(len(revisions), 1, 100)
        for index, revision in enumerate(revisions):
            _fields(revision, 'revision parent_hash raw_hash corrected_text hash')
            if index:
                _text(revision['corrected_text'], True)
            expected = _revision(raw, revision['corrected_text'], index,
                                 revisions[index - 1]['hash'] if index else None)
            if (type(revision['revision']) is not int or revision != expected or
                    (index == 0 and revision['corrected_text'] is not None)):
                raise ValueError('invalid revision chain')
        if type(record['confirmations']) is not list or len(record['confirmations']) > 100:
            raise ValueError('bounded confirmation array required')
        for stamp in record['confirmations']:
            _fields(stamp, 'record_id revision revision_hash reviewer note at session_hash hash')
            _check(stamp, 'hash')
            _integer(stamp['revision'], 0, len(revisions) - 1)
            if stamp['record_id'] != raw['record_id'] or stamp['revision_hash'] != revisions[stamp['revision']]['hash']:
                raise ValueError('confirmation revision mismatch')
            for key in ('reviewer', 'note', 'at'):
                _text(stamp[key])
            _sha(stamp['session_hash'])
    active = value['active_confirmations']
    stamps = {s['hash'] for r in value['records'] for s in r['confirmations']}
    if type(active) is not list or any(type(h) is not str for h in active) or len(active) != len(set(active)) or any(h not in stamps for h in active):
        raise ValueError('invalid active confirmation hashes')
    count = len(ids)
    for index, attempt in enumerate(value['attempts']):
        _fields(attempt, 'attempt state candidates')
        if type(attempt['attempt']) is not int or attempt['attempt'] != index + 1 or attempt['state'] not in tuple(STATES):
            raise ValueError('invalid attempt')
        if type(attempt['candidates']) is not list:
            raise ValueError('candidate array required')
        seen = set()
        for raw in attempt['candidates']:
            _raw(raw, value['source'])
            if raw['record_id'] in seen:
                raise ValueError('duplicate attempt ID')
            seen.add(raw['record_id'])
        count += len(seen)
    _integer(count, 0, 1000)
    return copy.deepcopy(value)


def _finish(value):
    value.pop('snapshot_hash', None)
    return validate_session(_sealed(value, 'snapshot_hash'))


def create_session(source, records):
    """Accept a known-hash manifest and raw extraction declarations, unreviewed."""
    _source(source)
    if type(records) is not list:
        raise ValueError('raw record array required')
    for raw in records:
        _tree(raw)
        _raw(raw, source)
    return _finish({'schema': SCHEMA, 'source': copy.deepcopy(source),
                    'records': [_record(r) for r in records], 'attempts': [], 'active_confirmations': []})


def _find(session, record_id):
    for record in session['records']:
        if record['raw']['record_id'] == record_id:
            return record
    raise ValueError('unknown record ID')


def revise_record(session, record_id, text, *, expected_revision, expected_hash):
    session = validate_session(session)
    record = _find(session, record_id)
    current = record['revisions'][-1]
    if type(expected_revision) is not int or (expected_revision, expected_hash) != (current['revision'], current['hash']):
        raise ValueError('stale revision')
    _text(text, True)
    record['revisions'].append(_revision(record['raw'], text, current['revision'] + 1, current['hash']))
    return _finish(session)


def confirm_records(session, selections, *, reviewer, note, expected_session_hash):
    session = validate_session(session)
    if session['snapshot_hash'] != expected_session_hash:
        raise ValueError('stale session')
    _text(reviewer)
    _text(note)
    if type(selections) is not list or not selections:
        raise ValueError('explicit selections required')
    seen = set()
    for selection in selections:
        _fields(selection, 'record_id revision hash')
        record = _find(session, selection['record_id'])
        current = record['revisions'][-1]
        if (selection['record_id'] in seen or type(selection['revision']) is not int or
                (selection['revision'], selection['hash']) != (current['revision'], current['hash'])):
            raise ValueError('duplicate or stale selection')
        seen.add(selection['record_id'])
        if not _eligible(record):
            raise ValueError('missing/noisy needs explicit nonempty correction')
        record['confirmations'].append(_sealed({'record_id': selection['record_id'],
            'revision': current['revision'], 'revision_hash': current['hash'],
            'reviewer': reviewer, 'note': note, 'at': datetime.now(timezone.utc).isoformat(),
            'session_hash': expected_session_hash}, 'hash'))
        session['active_confirmations'].append(record['confirmations'][-1]['hash'])
    return _finish(session)


def evidence_projection(session):
    """v1 grounding projection only; OCR remains OCR, never spoken evidence."""
    session = validate_session(session)
    source = session['source']
    records = []
    for record in session['records']:
        raw, current = record['raw'], record['revisions'][-1]
        if not _eligible(record) or not any(s['revision_hash'] == current['hash'] and s['hash'] in session['active_confirmations'] for s in record['confirmations']):
            continue
        records.append({'record_id': raw['record_id'], 'source_id': source['source_id'],
            'source_sha256': raw['source_sha256'], 'type': raw['type'],
            'start': raw['start'], 'end': raw['end'], 'quality': 'reviewed',
            'text': current['corrected_text'] if current['corrected_text'] is not None else raw['original_text']})
    return build_evidence([{'source_id': source['source_id'], 'duration': source['duration'],
                            'media_sha256': source['media_sha256']}], records)


def all_source_text(session):
    """Lossless raw + corrections + rerun candidates for later lexical screening."""
    session = validate_session(session)
    return {'records': session['records'], 'attempts': session['attempts']}


def merge_attempt(session, records, *, state, expected_session_hash):
    """Archive rerun, report new/conflict IDs; NEVER replace existing extraction."""
    session = validate_session(session)
    if session['snapshot_hash'] != expected_session_hash:
        raise ValueError('stale session')
    existing = {r['raw']['record_id']: r['raw'] for r in session['records']}
    if type(records) is not list or state not in tuple(STATES):
        raise ValueError('candidate array and extraction outcome required')
    candidates = copy.deepcopy(records)
    for raw in candidates:
        _tree(raw)
        _raw(raw, session['source'])
    session['attempts'].append({'attempt': len(session['attempts']) + 1,
                                'state': state, 'candidates': candidates})
    result = {'new': [], 'conflicts': [], 'unchanged': []}
    for raw in candidates:
        rid = raw['record_id']
        key = 'new' if rid not in existing else ('unchanged' if raw == existing[rid] else 'conflicts')
        result[key].append(rid)
        if key == 'new':
            session['records'].append(_record(raw))
    return _finish(session), result


def cache_key(source_sha256, *, engine, model, engine_version, options):
    _sha(source_sha256)
    for value in (engine, model, engine_version):
        _text(value)
    _tree(options)
    if type(options) is not dict:
        raise ValueError('options object required; include model digest/sampling/language')
    return _hash([SCHEMA, source_sha256, engine, model, engine_version, options])


def _target(root, relative):
    _path(relative)
    root = Path(root)
    if not root.is_dir() or any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError('existing nonsymlink root required')
    target = root / relative
    if any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError('symlinks forbidden')
    return target


def save_session(session, root, relative):
    """Atomic sibling-temp/replace; failure leaves previous snapshot intact."""
    payload = _json(validate_session(session))
    target = _target(root, relative)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as stream:
            temporary = stream.name
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def load_session(root, relative):
    """Integrity-check archive then require fresh explicit human confirmations."""
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    with _target(root, relative).open('rb') as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError('archive cap exceeded')
    try:
        session = validate_session(json.loads(payload, object_pairs_hook=pairs,
            parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON'))))
    except (RecursionError, UnicodeError) as exc:
        raise ValueError('invalid JSON archive') from exc
    session['active_confirmations'] = []
    return _finish(session)
