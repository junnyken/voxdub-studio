"""Explicit local review: lexical screening and caller declarations, never truth proof.

Grounding is keyed by zero-based line index (JSON string keys also accepted).
Each entry has refs ['brief:field', 'evidence:record_id'] and claims
[{'text': exact substring of line, 'brief_field': field}]. Claims must be
explicit substrings of a nonempty brief string/list item. This deliberately
cannot detect undeclared semantic claims: the caller must enumerate them.
"""
import copy
import hashlib
import json
import math
import re
import unicodedata

from autodub.script_evidence import validate_evidence, evidence_hash

SCHEMA = 'script-review-v1'
LIMITATIONS = [
    'Lexical overlap only; no legal, factual, semantic or machine accuracy proof.',
    'Brief facts and claim inventory are user-declared, never verified.',
    'Eight consecutive normalized words block; three-word topic overlaps warn only.',
    'Caller-reviewed evidence does not establish new brand facts or media rights.',
]


def content_hash(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def _words(text):
    return re.findall(r'\w+', unicodedata.normalize('NFKC', text).casefold())


def _grams(words, n):
    return {tuple(words[i:i+n]) for i in range(len(words)-n+1)}


def _facts(brief, field):
    value = brief.get(field)
    return [value] if _nonempty(value) else (value if isinstance(value, list)
        and all(_nonempty(x) for x in value) else [])


def build_review(script, brief, evidence, grounding):
    """Produce a reproducible report; invalid contracts raise, review gaps block.

    script is ONE generator variant, status ready_for_review, with exact lines.
    No caller booleans can mark a report validated. No missing-evidence waiver.
    """
    if not isinstance(script, dict) or script.get('status') != 'ready_for_review':
        raise ValueError('script must be ready_for_review, never blocked')
    if 'validated' in script or 'schema_version' in script:
        raise ValueError('caller validation flags or unsupported script version')
    if 'schema' in script and script['schema'] != 'voxdub.product-scripts.v1':
        raise ValueError('unknown script schema')
    if not isinstance(brief, dict) or not isinstance(grounding, dict):
        raise ValueError('brief and grounding must be objects')
    lines = script.get('lines')
    if not isinstance(lines, list) or not lines:
        raise ValueError('nonempty script lines required')
    for line in lines:
        if not isinstance(line, dict) or not _nonempty(line.get('text')) or not _nonempty(line.get('role')):
            raise ValueError('nonempty line text and role required')
        duration = line.get('duration_s')
        if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
            raise ValueError('positive finite line duration required')
    bundle = validate_evidence(evidence)
    records = {r.record_id: r for r in bundle.reviewed_records}
    normalized = {}
    for key, value in grounding.items():
        if type(key) is int:
            index = key
        elif isinstance(key, str) and key.isdecimal() and str(int(key)) == key:
            index = int(key)
        else:
            raise ValueError('grounding keys must be canonical line indices')
        if index in normalized or index not in range(len(lines)):
            raise ValueError('duplicate or unrecognized line index')
        normalized[index] = value
    errors, claims, copies, warnings = [], [], [], []
    missing_sources = sorted({s.source_id for s in bundle.sources} -
                             {r.source_id for r in records.values()})
    if not records or missing_sources:
        errors.append('usable caller-reviewed evidence required for every source')
    for i, line in enumerate(lines):
        entry = normalized.get(i)
        if not isinstance(entry, dict) or set(entry) != {'refs', 'claims'}:
            errors.append(f'line {i}: explicit refs and claim inventory required')
            continue
        refs = entry['refs']
        if not isinstance(refs, list) or not refs or not all(_nonempty(r) for r in refs):
            raise ValueError('nonempty reference list required')
        for ref in refs:
            kind, sep, key = ref.partition(':')
            if not sep or (kind == 'brief' and not _facts(brief, key)) or (
                    kind == 'evidence' and key not in records) or kind not in {'brief', 'evidence'}:
                errors.append(f'line {i}: unrecognized or unusable reference {ref}')
        if not isinstance(entry['claims'], list):
            raise ValueError('explicit claims list required (empty if none declared)')
        for claim in entry['claims']:
            if not isinstance(claim, dict) or set(claim) != {'text', 'brief_field'}:
                raise ValueError('claim requires text and brief_field only')
            text, field = claim['text'], claim['brief_field']
            if not _nonempty(text) or not _nonempty(field):
                raise ValueError('nonempty claim text and field required')
            bound = (text in line['text'] and 'brief:'+field in refs and
                     any(text in fact for fact in _facts(brief, field)))
            claims.append({'line': i, **claim, 'status': 'USER_DECLARED_NOT_VERIFIED'
                           if bound else 'UNBOUND'})
            if not bound:
                errors.append(f'line {i}: claim missing explicit brief fact binding')
    # Scan the FULL script too, so splitting copied text across lines cannot evade it.
    words = _words(' '.join(line['text'] for line in lines))
    for rid, record in records.items():
        source = _words(record.text)
        overlaps = sorted(_grams(words, 8) & _grams(source, 8))
        copies.extend({'evidence_id': rid, 'segment': ' '.join(g)} for g in overlaps)
        if _grams(words, 3) & _grams(source, 3):
            warnings.append(f'{rid}: common three-word overlap; not a blocking finding')
    if copies:
        errors.append('conservative eight-word copy overlap requires script revision')
    report = {'schema': SCHEMA, 'status': 'blocked' if errors else 'ready_for_user_review',
        'script_hash': content_hash(script), 'brief_hash': content_hash(brief),
        'evidence_hash': evidence_hash(bundle), 'grounding': {str(k): v for k, v in normalized.items()},
        'source_check': 'CHECKED_LEXICAL_ONLY' if records else 'NOT_CHECKED',
        'missing_sources': missing_sources, 'claims': claims, 'copy_segments': copies,
        'errors': errors, 'warnings': warnings, 'limitations': LIMITATIONS.copy()}
    report['report_hash'] = content_hash(report)
    return copy.deepcopy(report)


def approve_review(report, script, brief, evidence, *, reviewer, note):
    """Explicit caller action; recompute report against current exact inputs."""
    if not _nonempty(reviewer) or not _nonempty(note):
        raise ValueError('explicit reviewer ID and approval reason required')
    if not isinstance(report, dict) or report.get('schema') != SCHEMA:
        raise ValueError('unknown review schema')
    fresh = build_review(script, brief, evidence, report.get('grounding'))
    if content_hash(report) != content_hash(fresh) or fresh['status'] != 'ready_for_user_review':
        raise ValueError('blocked, tampered or stale review')
    approval = {'schema': SCHEMA, 'status': 'reviewed_by_user', 'report': fresh,
                'reviewer': reviewer, 'note': note, 'limitations': LIMITATIONS.copy()}
    approval['review_hash'] = content_hash(approval)
    return approval


def validate_approval(approval, script, brief, evidence):
    if not isinstance(approval, dict):
        raise ValueError('approval required')
    expected = approve_review(approval.get('report'), script, brief, evidence,
                             reviewer=approval.get('reviewer'), note=approval.get('note'))
    if content_hash(approval) != content_hash(expected):
        raise ValueError('tampered approval')
    return copy.deepcopy(expected)
