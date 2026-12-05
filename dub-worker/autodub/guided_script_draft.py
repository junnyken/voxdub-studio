"""Bounded, checksummed local wizard form archive. Never stores live approvals/tools."""
import copy
import json
import os
import tempfile
from pathlib import Path
from . import guided_script_session as S

SCHEMA = 'guided-script-draft-v1'
FIELDS = {'schema', 'session', 'form', 'project_root', 'workroot', 'acquisition', 'checksum'}
FORM = {'brief', 'variants', 'selected', 'tables', 'notes', 'page', 'mapping', 'source', 'asr', 'ocr', 'chunk_seconds', 'brief_model'}
BRIEF = {'product_name', 'category', 'target_audience', 'main_problem', 'key_benefits', 'proof_points', 'campaign_goal', 'cta', 'forbidden_claims'}
NOTES = {'reviewer', 'review_note', 'script_reviewer', 'script_note', 'declarer', 'rights_scope'}


def validate(value):
    S._fields(value, " ".join(FIELDS))
    if value['schema'] != SCHEMA or S._hash({k: v for k, v in value.items() if k != 'checksum'}) != value['checksum']:
        raise ValueError('draft_version_or_checksum')
    S._tree(value)
    if len(S._json(value)) > S.MAX_BYTES:
        raise ValueError('draft_cap')
    if value['session'] is not None:
        S.validate_session(value['session'])
    f = value['form']
    S._fields(f, " ".join(FORM))
    for key, fields in (('brief', BRIEF), ('notes', NOTES)):
        S._fields(f[key], " ".join(fields))
        if any(not isinstance(t, str) for t in f[key].values()):
            raise ValueError('text_required')
    if f['brief_model'] is not None:
        from .product_brief import normalize_product_brief
        if normalize_product_brief(f['brief_model']) != f['brief_model']:
            raise ValueError('brief_model')
    for key in ('page', 'selected'):
        if type(f[key]) is not int or not 0 <= f[key] <= (5 if key == 'page' else 2):
            raise ValueError('index')
    if any(type(f[k]) is not bool for k in ('asr', 'ocr')) or not isinstance(f['source'], str):
        raise ValueError('form_type')
    S._number(f['chunk_seconds'], 3600)
    if f['chunk_seconds'] < 1:
        raise ValueError('chunk_seconds')
    if not isinstance(f['variants'], list) or len(f['variants']) > 3:
        raise ValueError('variants')
    for variant in f['variants']:
        # Same generated-script schema as the review engine; no executable state.
        S._fields(variant, 'variant formula_source formula_application requires_human_review status lines validation')
        if variant['variant'] not in ('safe', 'balanced', 'strong_hook') or variant['status'] not in ('blocked', 'ready_for_review') or variant['requires_human_review'] is not True:
            raise ValueError('variant_state')
        S._fields(variant['formula_application'], 'status applied_formula roles proof_role_omitted')
        S._fields(variant['validation'], 'errors copy_source_wording invented_proof source_wording_check proof_check claim_check effectiveness_check')
        S._fields(variant['validation']['source_wording_check'], 'status reason')
        S._fields(variant['validation']['proof_check'], 'status supplied_points emitted_points')
        app, check = variant['formula_application'], variant['validation']
        if app['status'] not in ('applied', 'template_fallback') or type(app['proof_role_omitted']) is not bool:
            raise ValueError('formula_state')
        for text in (variant['formula_source'], app['applied_formula'], check['claim_check'], check['effectiveness_check'], check['source_wording_check']['reason']):
            S._text(text, True)
        for texts in (app['roles'], check['errors'], check['proof_check']['supplied_points'], check['proof_check']['emitted_points']):
            if not isinstance(texts, list):
                raise ValueError('text_list')
            for text in texts:
                S._text(text, True)
        if check['source_wording_check']['status'] != 'NOT_CHECKED' or check['proof_check']['status'] != 'USER_DECLARED_NOT_VERIFIED' or check['copy_source_wording'] is not None or check['invented_proof'] is not None:
            raise ValueError('draft_validation_state')
        if not isinstance(variant['lines'], list) or len(variant['lines']) > 1000:
            raise ValueError('lines')
        for line in variant['lines']:
            S._fields(line, 'role text duration_s source_structure_only')
            S._text(line['role'], True)
            S._text(line['text'], True)
            S._number(line['duration_s'], 86400)
    if f['variants'] and (f['selected'] >= len(f['variants']) or f['brief_model'] is None or value['session'] is None):
        raise ValueError('variant_binding')
    if not isinstance(f['tables'], list) or len(f['tables']) != len(f['variants']):
        raise ValueError('tables')
    for variant, rows in zip(f['variants'], f['tables']):
        if not isinstance(rows, list) or len(rows) != len(variant['lines']):
            raise ValueError('rows')
        for row in rows:
            if not isinstance(row, list) or len(row) != 7:
                raise ValueError('row')
            if any(not isinstance(row[i], str) for i in (0, 1, 5)) or any(row[i] is not None and not isinstance(row[i], str) for i in (3, 4, 6)):
                raise ValueError('cell')
            S._number(row[2], 86400)
            if row[2] < .01:
                raise ValueError('duration')
    if not isinstance(f['mapping'], list) or len(f['mapping']) > 1000 or any(x is not None and not isinstance(x, str) for x in f['mapping']):
        raise ValueError('mapping')
    for k in ('project_root', 'workroot'):
        if value[k] is not None and not isinstance(value[k], str):
            raise ValueError('root')
    a = value['acquisition']
    if a is not None:
        S._fields(a, 'media_sha256 size_bytes duration local_ref verification width height fps')
        S._path(a['local_ref'])
        S._sha(a['media_sha256'])
        if a['verification'] != 'bytes_copied_and_sha256_verified':
            raise ValueError('acquisition_verification')
        for key, cap in (('duration', 86400), ('size_bytes', 256 * 1024 * 1024), ('width', 4096), ('height', 4096), ('fps', 120)):
            S._number(a[key], cap)
        if value['session'] is None or any(a[k] != value['session']['source'][k] for k in ('media_sha256', 'size_bytes', 'duration', 'local_ref')):
            raise ValueError('acquisition_source')
    return copy.deepcopy(value)


def seal(value):
    value = copy.deepcopy(value)
    value['schema'] = SCHEMA
    value['checksum'] = S._hash(value)
    return validate(value)


def save(value, path):
    payload = S._json(validate(value))
    target = S._target(Path(path).parent, Path(path).name)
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


def load(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate_key')
            result[key] = value
        return result
    target = S._target(Path(path).parent, Path(path).name)
    with target.open('rb') as stream:
        data = stream.read(S.MAX_BYTES + 1)
    if len(data) > S.MAX_BYTES:
        raise ValueError('draft_cap')
    value = validate(json.loads(data, object_pairs_hook=pairs, parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite'))))
    if value['session']:
        value['session']['active_confirmations'] = []
        value['session'] = S._finish(value['session'])
    value['checksum'] = S._hash({k: v for k, v in value.items() if k != 'checksum'})
    return value


def restored_acquisition(value, project_root):
    """Resolve only inside the same real project. Runner must rehash before use."""
    from . import guided_script_jobs as J
    try:
        root = J._safe(project_root)
        if str(root.resolve()) != value['project_root'] or not value['acquisition']:
            return None, None
        work = J._safe(value['workroot'])
        work.relative_to(root)
        path = J._safe(work / value['acquisition']['local_ref'])
        path.relative_to(work)
        if not path.is_file():
            return None, None
        return work, copy.deepcopy(value['acquisition'])
    except (ValueError, TypeError, OSError, J.JobBlocked):
        return None, None
