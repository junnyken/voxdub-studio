"""Bounded offline acceptance intake; declarations are not verified truth or release approval."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import time

CASES = ('rights', 'engines', 'correction', 'playback', 'ocr_frame', 'quick_select',
         'switch_source', 'tamper', 'asr_resume', 'ocr_resume', 'draft', 'mapping',
         'preview_export', 'codec_error', 'dpi_resize', 'close_app')
GROUPS = ('clear', 'noisy', 'ocr', 'missing')
MAX_JSON = 2 * 1024 * 1024


def obj(value, keys):
    if type(value) is not dict or set(value) != set(keys.split()):
        raise ValueError('object keys: ' + keys)


def text(value):
    if value is not None and (type(value) is not str or not value.strip() or len(value) > 4096):
        raise ValueError('expected null or nonempty text <=4096')


def digest(value, length=64):
    if value is not None and (type(value) is not str or not re.fullmatch('[0-9a-f]{%d}' % length, value)):
        raise ValueError('invalid digest')


def date(value):
    text(value)
    if value is not None:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', value):
            raise ValueError('date must be YYYY-MM-DD')
        if datetime.date.fromisoformat(value) > datetime.date.today():
            raise ValueError('future date')


def relative(value):
    text(value)
    if value is not None and (len(value) > 240 or '\\' in value or ':' in value or
            any(part in ('', '.', '..') for part in value.split('/')) or PurePosixPath(value).is_absolute()):
        raise ValueError('unsafe relative path')


def asset(value):
    obj(value, 'path sha256')
    relative(value['path'])
    digest(value['sha256'])


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def load(path):
    with Path(path).open('rb') as stream:
        raw = stream.read(MAX_JSON + 1)
    if len(raw) > MAX_JSON:
        raise ValueError('manifest exceeds 2 MiB')
    return json.loads(raw, object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite JSON')))


def _asset_stat(path):
    for parent in (*reversed(path.parents), path):
        info = parent.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(parent, 'is_junction', lambda: False)():
            raise ValueError('symlink/junction forbidden')
    return info


def _hash_metadata(info):
    # Reading may update atime. Compare identity/content metadata at ns precision.
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns, info.st_nlink)


def file_hash(root, name, budget):
    # No traversal/scan: open only a declared path, refusing links at every hop.
    path = root / name
    initial = _asset_stat(path)
    fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_size > 256 * 1024 * 1024:
            raise ValueError('asset must be regular and <=256 MiB')
        def check_snapshot():
            if (_hash_metadata(initial) != _hash_metadata(before) or
                    _hash_metadata(before) != _hash_metadata(os.fstat(stream.fileno())) or
                    _hash_metadata(before) != _hash_metadata(_asset_stat(path))):
                raise ValueError('asset changed during hash')

        def read_digest():
            result = hashlib.sha256()
            while True:
                if budget[0] > 1024**3 or time.monotonic() > budget[1]:
                    raise ValueError('file budget exceeded (1 GiB / 60s)')
                chunk = stream.read(1024 * 1024)
                budget[0] += len(chunk)
                if budget[0] > 1024**3 or time.monotonic() > budget[1]:
                    raise ValueError('file budget exceeded (1 GiB / 60s)')
                if not chunk:
                    return result.hexdigest()
                result.update(chunk)

        result = read_digest()
        check_snapshot()
        # Re-read the same opened file: timestamps can miss same-size writes.
        # This cannot authenticate an adversary restoring content around both reads.
        stream.seek(0)
        check_snapshot()
        verified = read_digest()
        check_snapshot()
        if result != verified:
            raise ValueError('asset changed during hash (content mismatch)')
    return result



def validate(m, root=None, check_files=False):
    obj(m, 'schema candidate rights corpus uat')
    if m['schema'] != 'vg7.acceptance.v1':
        raise ValueError('unsupported schema')
    c, rights = m['candidate'], m['rights']
    obj(c, 'sha zip build_evidence')
    digest(c['sha'], 40)
    asset(c['zip'])
    asset(c['build_evidence'])
    obj(rights, 'declared declarer date scope')
    if rights['declared'] is not None and type(rights['declared']) is not bool:
        raise ValueError('rights.declared must be boolean/null')
    for key in ('declarer', 'scope'):
        text(rights[key])
    date(rights['date'])
    allowed = rights['declared'] is True and all(rights[k] for k in ('declarer', 'date', 'scope'))
    pending, files = [], []
    def need(ok, label):
        if not ok:
            pending.append(label)
    def attachment(a, label):
        asset(a)
        need(all(a.values()), label)
        if all(a.values()):
            files.append((a, label))
    need(allowed, 'rights: explicit authority to read every listed asset, declarer/date/scope')
    need(c['sha'], 'candidate.sha: full exact source commit')
    attachment(c['zip'], 'candidate.zip')
    attachment(c['build_evidence'], 'candidate.build_evidence')
    for name in ('corpus', 'uat'):
        if type(m[name]) is not list or len(m[name]) > 256:
            raise ValueError(name + ': list <=256 required')
    ids, sources, counts = set(), set(), {g: dict(total=0, passed=0, failed=0, missing=0, blocked=0) for g in GROUPS}
    for r in m['corpus']:
        obj(r, 'id group source license reference independent candidate_sha status evidence')
        text(r['id'])
        if not r['id'] or r['id'] in ids or r['group'] not in GROUPS:
            raise ValueError('invalid/duplicate corpus id or group')
        ids.add(r['id'])
        attachment(r['source'], r['id'] + '.source')
        sources.add(r['source']['sha256'])
        text(r['license'])
        need(r['license'], r['id'] + '.license: rights basis/scope')
        obj(r['reference'], 'kind asset')
        if r['reference']['kind'] not in ('transcript', 'ocr', None):
            raise ValueError('reference.kind')
        need(r['reference']['kind'] == ('ocr' if r['group'] == 'ocr' else 'transcript'), r['id'] + '.reference.kind')
        attachment(r['reference']['asset'], r['id'] + '.reference')
        if r['independent'] is not None and type(r['independent']) is not bool:
            raise ValueError('independent boolean/null')
        need(r['independent'] is True, r['id'] + '.independent: predictions-derived ground truth blocked')
        digest(r['candidate_sha'], 40)
        need(c['sha'] is not None and r['candidate_sha'] == c['sha'], r['id'] + '.candidate mismatch/missing')
        if r['status'] not in ('passed', 'failed', 'missing', 'blocked'):
            raise ValueError('corpus.status')
        counts[r['group']]['total'] += 1
        counts[r['group']][r['status']] += 1
        need(r['status'] == 'passed', r['id'] + '.status=' + r['status'])
        attachment(r['evidence'], r['id'] + '.evidence')
    for g in GROUPS:
        need(counts[g]['total'], 'corpus.group=' + g)
    seen = set()
    for r in m['uat']:
        obj(r, 'case_id expected actual status reviewer_id human date windows dpi input_sha256 candidate_sha zip_sha256 evidence')
        if r['case_id'] not in CASES or type(r['dpi']) not in (int, type(None)) or r['dpi'] not in (None, 100, 150, 200):
            raise ValueError('UAT case/dpi')
        key = (r['case_id'], r['dpi'])
        if key in seen:
            raise ValueError('duplicate UAT case/dpi')
        seen.add(key)
        if r['status'] not in ('notrun', 'pass', 'fail', 'blocked'):
            raise ValueError('UAT status')
        for k in ('expected', 'actual', 'reviewer_id', 'windows'):
            text(r[k])
            need(r[k], str(key) + '.' + k)
        date(r['date'])
        if r['human'] is not None and type(r['human']) is not bool:
            raise ValueError('human boolean/null')
        need(r['human'] is True and r['date'], str(key) + '.human/date: operator attestation required')
        for k, size in (('input_sha256', 64), ('candidate_sha', 40), ('zip_sha256', 64)):
            digest(r[k], size)
        need(r['input_sha256'] is not None and r['input_sha256'] in sources, str(key) + '.unknown source')
        need(c['sha'] is not None and r['candidate_sha'] == c['sha'] and
             c['zip']['sha256'] is not None and r['zip_sha256'] == c['zip']['sha256'], str(key) + '.candidate mismatch/missing')
        need(r['status'] == 'pass', str(key) + '.status=' + r['status'])
        attachment(r['evidence'], str(key) + '.evidence')
    for case in CASES:
        for dpi in ((100, 150, 200) if case == 'dpi_resize' else (None,)):
            need((case, dpi) in seen, 'uat.required=' + case + ':' + str(dpi))
    need(check_files, 'files: rerun with --check-files --asset-root after rights declaration')
    if check_files:
        if root is None or not allowed:
            raise ValueError('--check-files requires explicit --asset-root and complete rights declaration before any asset read')
        root = Path(os.path.abspath(root))
        budget = [0, time.monotonic() + 60]
        for a, label in files:
            try:
                if file_hash(root, a['path'], budget) != a['sha256']:
                    raise ValueError('hash mismatch')
            except FileNotFoundError:
                pending.append(label + ': file missing')
    return dict(schema='vg7.acceptance.report.v1', state='pending' if pending else 'ready',
                pending_inputs=pending, pilot_counts=counts,
                limitation='Declared human evidence only; no accuracy, truth, legal or release approval.')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--asset-root')
    p.add_argument('--check-files', action='store_true')
    a = p.parse_args(argv)
    try:
        report = validate(load(a.manifest), a.asset_root, a.check_files)
        code = 2 if report['state'] == 'pending' else 0
    except (ValueError, TypeError, KeyError, OSError, RecursionError) as exc:
        report, code = dict(state='invalid', errors=[str(exc)]), 1
    if Path(a.output).absolute() == Path(a.manifest).absolute():
        p.error('--output must differ from --manifest')
    with Path(a.output).open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return code


if __name__ == '__main__':
    raise SystemExit(main())
