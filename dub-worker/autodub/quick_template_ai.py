"""QT4 closed, metadata-only suggestion/review core.

Production uses configured authenticated SaaS transport, explicit quote/consent.
TestOnlyTransport is deliberately an offline harness, never capability discovery.
Text is conservative verbatim reuse, not a factual/semantic verifier. Human review
is still required. This module never mutates drafts or lifecycle state; callers
must invalidate preview/review when ApplyResult.changed is true.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import math
import re
import threading
import time

from autodub import quick_template as compiler
from autodub import quick_template_media as media

TASK = 'quick_template_suggestions'
KINDS = ('text', 'order', 'crop')
MISSING = ('explicit server quote', 'explicit quote-bound consent')


class SuggestionError(ValueError):
    """Invalid, unsupported or stale contract; original draft remains untouched."""


def _require(ok, message):
    if not ok:
        raise SuggestionError(message)


def _closed(value, keys):
    _require(type(value) is dict and set(value) == set(keys), 'closed schema')


def _string(value):
    _require(type(value) is str and 0 < len(value) <= 512, 'bounded string')


def digest(value):
    try:
        raw = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), allow_nan=False).encode('utf-8')
    except (ValueError, TypeError) as exc:
        raise SuggestionError('non-JSON or nonfinite input') from exc
    return hashlib.sha256(raw).hexdigest()


def _integer(value):
    return type(value) is int and 0 <= value <= 9007199254740991


def build_request(project, *, user_id, kinds):
    """Explicit upload scope: text + selected IDs/hash/kind, no paths/pixels/rights.

    Full project hash binds local state without uploading the full project.
    This request is not compiler permission or a server-issued quote.
    """
    _string(user_id)
    _require(type(kinds) is list and 0 < len(kinds) <= len(KINDS)
             and all(type(k) is str and k in KINDS for k in kinds)
             and len(set(kinds)) == len(kinds), 'opt in to distinct supported kinds')
    _require(_integer(project['revision']), 'revision')
    scope = dict(mode='metadata-only', text=deepcopy(project['text']),
                 media=[dict(id=k, sha256=project['assets'][k]['sha256'],
                             kind=project['assets'][k]['kind']) for k in project['media']])
    r = dict(task=TASK, user_id=user_id, base_revision=project['revision'],
             base_project_sha256=digest(project), kinds=sorted(kinds), scope=scope,
             scope_sha256=digest(scope))
    r['input_sha256'] = digest(r)
    return r


def _bound(project, request):
    _closed(request, ('task', 'user_id', 'base_revision', 'base_project_sha256',
                      'kinds', 'scope', 'scope_sha256', 'input_sha256'))
    rebuilt = build_request(project, user_id=request['user_id'], kinds=request['kinds'])
    _require(digest(request) == digest(rebuilt), 'stale or altered request')


def _crop(project, key):
    profile = compiler.ts._read(compiler.ts._ROOT / ('templates/quick/' + project['profile']['id'] + '.json'))
    edit = project['edits'].get(key, {})
    fit = edit.get('fit', profile['fit'])
    return dict(fit=fit, focal_x=edit.get('focal_x', .5), focal_y=edit.get('focal_y', .5))


def validate_response(project, request, response):
    """Validate the entire batch (including rejected items) before review/apply."""
    _bound(project, request)
    digest(response)
    _closed(response, ('base_revision', 'base_project_sha256', 'input_sha256',
                       'suggestions', 'usage_status', 'creditCharged'))
    for key in ('base_revision', 'base_project_sha256', 'input_sha256'):
        _require(type(response[key]) is type(request[key]) and response[key] == request[key], 'stale response')
    _require(response['usage_status'] == 'completed', 'not completed')
    _require(response['creditCharged'] is None or _integer(response['creditCharged']), 'unknown or integer actual charge')
    items = response['suggestions']
    _require(type(items) is list and len(items) <= 11, 'bounded suggestions')
    ids, targets = set(), set()
    refs = {'text:' + k for k in project['text']} | {'media:' + k for k in project['media']}
    for item in items:
        _closed(item, ('id', 'kind', 'reason', 'evidence_refs', 'patch'))
        _string(item['id']); _string(item['reason'])
        _require(item['id'] not in ids, 'duplicate ID'); ids.add(item['id'])
        kind, patch = item['kind'], item['patch']
        _require(kind in request['kinds'], 'kind not opted in')
        evidence = item['evidence_refs']
        _require(type(evidence) is list and evidence and all(type(r) is str and r in refs for r in evidence)
                 and len(set(evidence)) == len(evidence), 'unknown/duplicate evidence')
        if kind == 'text':
            _closed(patch, ('field', 'before', 'after'))
            field = patch['field']
            _require(field in ('headline', 'cta'), 'unsupported text field')
            _require(patch['before'] == project['text'].get(field, ''), 'before mismatch')
            after = patch['after']
            _require(type(after) is str and len(after) <= (80 if field == 'headline' else 120), 'text limit')
            # Whole-field verbatim reuse only: substring extraction can reverse a
            # negation, so even that is deliberately unsupported here.
            _require(after == '' or any(after == project['text'].get(r[5:]) for r in evidence if r.startswith('text:')),
                     'unsupported factual claim: only whole-field verbatim reuse')
            target = ('text', field)
        elif kind == 'order':
            _closed(patch, ('before', 'after'))
            _require(patch['before'] == project['media'], 'before mismatch')
            after = patch['after']
            _require(type(after) is list and all(type(k) is str for k in after)
                     and len(after) == len(project['media']) and set(after) == set(project['media']), 'exact permutation')
            target = ('order',)
        else:
            _require(kind == 'crop', 'unsupported kind')
            _closed(patch, ('media_id', 'before', 'after'))
            key = patch['media_id']
            _require(type(key) is str and key in project['media'], 'unknown media')
            _require('media:' + key in evidence, 'crop evidence')
            _require(digest(patch['before']) == digest(_crop(project, key)), 'before mismatch')
            _closed(patch['after'], ('fit', 'focal_x', 'focal_y'))
            _require(patch['after']['fit'] == 'cover', 'only explicit cover focal crop')
            for axis in ('focal_x', 'focal_y'):
                v = patch['after'][axis]
                _require(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1, 'finite normalized crop')
            target = ('crop', key)
        _require(target not in targets, 'conflicting target'); targets.add(target)
    return deepcopy(response)


@dataclass(frozen=True)
class ApplyResult:
    project: dict
    plan: dict | None
    changed: bool
    invalidate_lifecycle: bool


def apply_quick_suggestions(project, request, response, accepted_ids, expected_revision, *, asset_root):
    """Atomic copy + fresh media inspection + actual compiler; no lifecycle writes."""
    checked = validate_response(project, request, response)
    _require(type(expected_revision) is int and expected_revision == project['revision'], 'stale revision')
    _require(type(accepted_ids) is list and all(type(k) is str for k in accepted_ids)
             and len(set(accepted_ids)) == len(accepted_ids), 'duplicate selection')
    _require(set(accepted_ids) <= {i['id'] for i in checked['suggestions']}, 'unknown selection')
    if not accepted_ids:
        return ApplyResult(project, None, False, False)
    candidate = deepcopy(project)
    for item in checked['suggestions']:
        if item['id'] not in accepted_ids:
            continue
        p = item['patch']
        if item['kind'] == 'text':
            candidate['text'][p['field']] = p['after']
        elif item['kind'] == 'order':
            candidate['media'] = deepcopy(p['after'])
        else:
            candidate['edits'].setdefault(p['media_id'], {}).update(p['after'])
    if candidate == project:
        return ApplyResult(project, None, False, False)
    candidate['revision'] += 1
    evidence = media.inspect_quick_assets(candidate, asset_root=asset_root)
    plan = compiler.compile_quick_project(candidate, asset_root=asset_root, media_evidence=evidence)
    return ApplyResult(candidate, plan, True, True)


_sent_jobs = set()
_sent_lock = threading.Lock()


def _production_request(project, request):
    _bound(project, request)
    _require(set(request['kinds']) <= {'text', 'order'}, 'metadata-only: crop unavailable')
    _require(set(request['scope']['text']) == {'headline', 'cta'}, 'text scope')
    for field, limit in [('headline', 80), ('cta', 120)]:
        value = request['scope']['text'][field]
        _require(type(value) is str and len(value) <= limit
                 and not any(ord(c) < 32 or ord(c) == 127 for c in value), 'bounded text')
    _require(1 <= len(request['scope']['media']) <= 8, 'bounded media')


def _quick_call(path, body):
    from autodub import saas_client
    _require(saas_client.is_configured(), 'SaaS unavailable')
    # Existing authenticated transport, deliberately disable its 401 resend.
    return saas_client.get_client()._request('POST', '/v1/ai/' + path,
        json_body=deepcopy(body), _retry_auth=False)


def _quote(request, quote, *, check_expiry=True):
    _closed(quote, ('quoteId', 'task', 'user_id', 'input_sha256', 'scope_sha256',
                    'kinds', 'priceVox', 'maxChargeVox', 'expiresAt'))
    _require(type(quote['quoteId']) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', quote['quoteId']), 'quote ID')
    for key in ('task', 'user_id', 'input_sha256', 'scope_sha256', 'kinds'):
        _require(quote[key] == request[key], 'quote binding')
    _require(_integer(quote['priceVox']) and quote['priceVox'] == quote['maxChargeVox']
             and type(quote['maxChargeVox']) is int, 'exact cap')
    _require(_integer(quote['expiresAt']), 'quote expiry')
    if check_expiry:
        _require(time.time() < quote['expiresAt'], 'expired quote')


def request_quick_quote(project, request):
    """Separate price request. Never executes or implicitly consents."""
    _production_request(project, request)
    body = {k: request[k] for k in ('task', 'user_id', 'input_sha256', 'scope_sha256', 'kinds')}
    quote = _quick_call('quick-suggestion-quotes', body)
    _quote(request, quote)
    return deepcopy(quote)


def _receipt(project, request, quote, consent, result):
    _closed(result, ('status', 'jobId', 'quoteId', 'consentId', 'quote_sha256',
                     'input_sha256', 'scope_sha256', 'kinds', 'priceVox', 'maxChargeVox',
                     'reservedVox', 'creditCharged', 'usage_status', 'response'))
    for key, expected in dict(jobId=consent['jobId'], consentId=consent['consentId'],
            quote_sha256=consent['quote_sha256'], quoteId=quote['quoteId'],
            input_sha256=request['input_sha256'], scope_sha256=request['scope_sha256'],
            kinds=request['kinds'], priceVox=quote['priceVox'], maxChargeVox=quote['maxChargeVox']).items():
        _require(type(result[key]) is type(expected) and result[key] == expected, 'receipt binding')
    status = result['status']
    _require(status in ('completed', 'released', 'reserved', 'usage_unknown'), 'receipt status')
    expected_charge = quote['priceVox'] if status == 'completed' else 0 if status == 'released' else None
    _require(result['creditCharged'] == expected_charge
             and type(result['creditCharged']) is type(expected_charge), 'receipt charge')
    _require(type(result['reservedVox']) is int and result['reservedVox'] == (0 if status == 'released' else quote['priceVox']), 'reserved amount')
    _require(result['usage_status'] == ('completed' if status == 'completed' else 'unknown' if status == 'usage_unknown' else 'not_sent'), 'receipt usage')
    if status == 'completed':
        checked = validate_response(project, request, result['response'])
        _require(type(checked['creditCharged']) is int and checked['creditCharged'] == quote['priceVox'], 'response charge')
    else:
        _require(result['response'] is None, 'nonterminal result')
    return deepcopy(result)


def _consent(quote, consent):
    _closed(consent, ('consentId', 'quote_sha256', 'jobId', 'accepted'))
    for key in ('consentId', 'jobId'):
        _require(type(consent[key]) is str and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', consent[key]), 'consent ID')
    _require(consent['accepted'] is True and consent['quote_sha256'] == digest(quote), 'explicit consent')


def suggest_quick_changes(project, request, consent=None, *, quote=None):
    """One explicit execution. On ambiguity use lookup_quick_status, never resend."""
    _bound(project, request)
    if quote is None:
        return dict(status='unavailable', reason='Explicit server quote and consent required', missing=list(MISSING))
    _production_request(project, request)
    _quote(request, quote)
    _consent(quote, consent)
    from autodub import saas_client
    _require(saas_client.is_configured(), 'SaaS unavailable')
    identity = (request['user_id'], consent['jobId'])
    with _sent_lock:
        _require(identity not in _sent_jobs, 'already sent: status lookup required')
        _sent_jobs.add(identity)
    try:
        result = _quick_call('quick-suggestions', dict(request=request, quoteId=quote['quoteId'], consent=consent))
        return _receipt(project, request, quote, consent, result)
    except Exception as exc:
        # These named server rejections happen before reservation/dispatch.
        known = {'QUICK_UNAVAILABLE', 'QUICK_PRICE_UNAVAILABLE', 'QUICK_PROVIDER_UNAVAILABLE',
                 'QUICK_QUOTA_UNAVAILABLE', 'QUICK_QUOTA_EXCEEDED', 'QUICK_INVALID_CAP',
                 'QUICK_QUOTE_UNAVAILABLE', 'QUICK_RESERVATION_REJECTED',
                 'QUICK_INVALID_REQUEST', 'QUICK_INVALID_METADATA', 'QUICK_METADATA_ONLY_KINDS',
                 'QUICK_CONSENT_REQUIRED', 'QUICK_BINDING_MISMATCH'}
        if isinstance(exc, saas_client.SaasError) and exc.code in known:
            return dict(status='quota' if exc.code == 'QUICK_QUOTA_EXCEEDED' else 'unavailable',
                        code=exc.code, usage_status='not_sent', creditCharged=0,
                        quote=deepcopy(quote), consent=deepcopy(consent))
        # Preserve the exact quote/consent needed for explicit authenticated lookup.
        # An HTTP failure cannot prove the wallet was untouched; never show zero.
        return dict(status='usage_unknown', usage_status='unknown', creditCharged=None,
                    quote=deepcopy(quote), consent=deepcopy(consent), input_sha256=request['input_sha256'])


def lookup_quick_status(project, request, quote, consent):
    _production_request(project, request)
    _quote(request, quote, check_expiry=False)
    _consent(quote, consent)
    result = _quick_call('quick-suggestion-status', dict(jobId=consent['jobId']))
    return _receipt(project, request, quote, consent, result)


class TestOnlyTransport:
    """Offline injected test harness. Never passed to suggest_quick_changes.

    Fake server quote issuance is a test fixture responsibility, not attestation.
    One dispatch per instance/job; no fallback, retry or ambiguous timeout replay.
    A future production client must verify server issuance and server cap support.
    """
    def __init__(self, callback):
        self._callback = callback
        self._sent = set()

    def send_for_test(self, project, request, quote, consent, *, now):
        try:
            _bound(project, request)
            _closed(quote, ('quoteId', 'task', 'user_id', 'input_sha256', 'scope_sha256',
                            'priceVox', 'maxChargeVox', 'expiresAt'))
            _closed(consent, ('consentId', 'quote_sha256', 'jobId', 'accepted'))
            for k in ('quoteId',):
                _string(quote[k])
            for k in ('consentId', 'jobId'):
                _string(consent[k])
            for k in ('task', 'user_id', 'input_sha256', 'scope_sha256'):
                _require(quote[k] == request[k], 'quote binding')
            _require(_integer(quote['priceVox']) and _integer(quote['maxChargeVox'])
                     and quote['priceVox'] <= quote['maxChargeVox'], 'cost_unknown')
            _require(_integer(now) and _integer(quote['expiresAt']) and now < quote['expiresAt'], 'expired quote')
            _require(consent['accepted'] is True and consent['quote_sha256'] == digest(quote), 'explicit consent')
            job = consent['jobId']
            _require(job not in self._sent, 'already dispatched: reconcile same job, no automatic retry')
            self._sent.add(job)
            result = self._callback(deepcopy(dict(request=request, quote=quote, consent=consent)))
            checked = validate_response(project, request, result)
            _require(checked['creditCharged'] is None or checked['creditCharged'] <= quote['maxChargeVox'], 'cap violation')
            return dict(status='completed', test_only=True, response=checked)
        except Exception as exc:
            # No provider exception strings (which may contain private content).
            return dict(status='error', test_only=True, reason=type(exc).__name__,
                        usage_status='unknown' if type(consent) is dict and type(consent.get('jobId')) is str and consent['jobId'] in self._sent else 'not_sent')
