"""Offline QT4 contract tests, using real PNG inspection and compiler on apply."""
from copy import deepcopy
import hashlib

from PIL import Image
import pytest

from autodub import quick_template as qt
from autodub import quick_template_ai as ai
from autodub import template_studio as ts


@pytest.fixture
def case(tmp_path):
    assets = {}
    for key, color in [('one', 'blue'), ('two', 'red')]:
        path = tmp_path / (key + '.png')
        Image.new('RGB', (64, 96), color).save(path)
        raw = path.read_bytes()
        assets[key] = dict(path=path.name, sha256=hashlib.sha256(raw).hexdigest(),
                           size=len(raw), kind='image', declaration=dict(source='test',
                           owner='fixture', license='owned', consent=True, ai_origin=False))
    p = dict(schema_version='voxdub.quick-project.v1', revision=0,
             profile=dict(id='product-clean', version=1, sha256=qt.PROFILE_SHA256),
             media=['one', 'two'], assets=assets, text={'headline': 'Hello', 'cta': 'Welcome'},
             brand={}, edits={}, audio={'mode': 'none'})
    r = ai.build_request(p, user_id='test-user', kinds=['text', 'order', 'crop'])
    def item(id, kind, refs, patch):
        return dict(id=id, kind=kind, reason='Review manually', evidence_refs=refs, patch=patch)
    response = dict(base_revision=0, base_project_sha256=ai.digest(p), input_sha256=r['input_sha256'],
                    usage_status='completed', creditCharged=None, suggestions=[
        item('text', 'text', ['text:cta'], dict(field='headline', before='Hello', after='Welcome')),
        item('order', 'order', ['media:one', 'media:two'], dict(before=p['media'][:], after=['two', 'one'])),
        item('crop', 'crop', ['media:one'], dict(media_id='one', before=ai._crop(p, 'one'),
             after=dict(fit='cover', focal_x=.25, focal_y=.75)))])
    q = dict(quoteId='server-fixture', task=ai.TASK, user_id='test-user', input_sha256=r['input_sha256'],
             scope_sha256=r['scope_sha256'], priceVox=2, maxChargeVox=3, expiresAt=100)
    consent = dict(consentId='explicit-test-consent', quote_sha256=ai.digest(q),
                   jobId='same-test-job', accepted=True)
    return p, r, response, tmp_path, q, consent


def test_subset_real_compile_and_all(case):
    p, r, response, root, *_ = case
    original = ai.digest(p)
    for selected in (['text'], ['order'], ['crop'], ['text', 'order', 'crop']):
        result = ai.apply_quick_suggestions(p, r, response, selected, 0, asset_root=root)
        assert result.changed and result.invalidate_lifecycle
        assert result.project['revision'] == 1 and result.plan['schema_version'] == 'voxdub.template-plan.v2'
        assert result.project['assets'] == p['assets']
        assert result.project['audio'] == p['audio'] and result.project['profile'] == p['profile']
        assert result.project['media'] == (['two', 'one'] if 'order' in selected else p['media'])
        assert result.project['text']['headline'] == ('Welcome' if 'text' in selected else 'Hello')
        if 'crop' in selected:
            scene = next(s for s in result.plan['scenes'] if s['media_asset'] == 'one')
            assert (scene['fit'], scene['focal_x'], scene['focal_y']) == ('cover', .25, .75)
        assert ai.digest(p) == original


def test_reject_all_exact_identity_and_no_inspection(case, monkeypatch):
    p, r, response, root, *_ = case
    monkeypatch.setattr(ai.media, 'inspect_quick_assets', lambda *a, **k: pytest.fail('reject must not inspect'))
    result = ai.apply_quick_suggestions(p, r, response, [], 0, asset_root=root)
    assert result.project is p and result.plan is None
    assert not result.changed and not result.invalidate_lifecycle


@pytest.mark.parametrize('change', [
    lambda s: s.update(rights=True),
    lambda s: s['suggestions'][0]['patch'].update(declaration={}),
    lambda s: s['suggestions'][0]['patch'].update(field='license'),
    lambda s: s['suggestions'][0]['patch'].update(after='Guaranteed 100% cure'),
    lambda s: s['suggestions'][0]['patch'].update(after='Wel'),
    lambda s: s['suggestions'][0]['patch'].update(before='wrong'),
    lambda s: s['suggestions'][0].update(evidence_refs=['secret']),
    lambda s: s['suggestions'][0].update(evidence_refs=['text:cta', 'text:cta']),
    lambda s: s['suggestions'][0].update(evidence_refs=[]),
    lambda s: s['suggestions'][0].update(kind='rights'),
    lambda s: s['suggestions'].append(deepcopy(s['suggestions'][0])),
    lambda s: s['suggestions'].append(dict(deepcopy(s['suggestions'][0]), id='conflict')),
    lambda s: s['suggestions'][1]['patch'].update(after=['one', 'one']),
    lambda s: s['suggestions'][1]['patch'].update(after=['one']),
    lambda s: s['suggestions'][1]['patch'].update(after=['one', 'unknown']),
    lambda s: s['suggestions'][2]['patch'].update(media_id='unknown'),
    lambda s: s['suggestions'][2]['patch']['after'].update(fit='contain'),
    lambda s: s['suggestions'][2]['patch']['after'].update(focal_x=-.01),
    lambda s: s['suggestions'][2]['patch']['after'].update(focal_y=1.01),
    lambda s: s['suggestions'][2]['patch']['after'].update(focal_x=True),
    lambda s: s['suggestions'][2]['patch']['after'].update(focal_x=float('nan')),
    lambda s: s['suggestions'][2]['patch']['after'].update(focal_y=float('inf')),
    lambda s: s['suggestions'][2]['patch']['after'].update(duration_frames=999),
    lambda s: s.update(base_revision=True),
    lambda s: s.update(base_revision=1),
    lambda s: s.update(base_project_sha256='0'*64),
    lambda s: s.update(input_sha256='0'*64),
    lambda s: s.update(creditCharged=-1),
    lambda s: s.update(creditCharged=True),
    lambda s: s.update(usage_status='quota'),
])
def test_closed_response_boundaries_atomic(case, change):
    p, r, response, root, *_ = case
    original = ai.digest(p)
    change(response)
    with pytest.raises(ai.SuggestionError):
        ai.apply_quick_suggestions(p, r, response, ['order'], 0, asset_root=root)
    assert ai.digest(p) == original


@pytest.mark.parametrize('selected,revision', [(['missing'], 0), (['crop', 'crop'], 0), (['crop'], 1), (['crop'], True)])
def test_selection_boundary(case, selected, revision):
    p, r, response, root, *_ = case
    with pytest.raises(ai.SuggestionError):
        ai.apply_quick_suggestions(p, r, response, selected, revision, asset_root=root)


def test_stale_edits_even_without_revision_bump(case):
    p, r, response, root, *_ = case
    p['text']['headline'] = 'Edited'
    with pytest.raises(ai.SuggestionError, match='stale'):
        ai.apply_quick_suggestions(p, r, response, ['crop'], 0, asset_root=root)


def test_actual_media_and_rights_rechecked(case):
    p, r, response, root, *_ = case
    original = ai.digest(p)
    Image.new('RGB', (64, 96), 'green').save(root / 'one.png')
    with pytest.raises(Exception):
        ai.apply_quick_suggestions(p, r, response, ['crop'], 0, asset_root=root)
    assert ai.digest(p) == original
    p['assets']['one']['declaration']['ai_origin'] = True
    r = ai.build_request(p, user_id='test-user', kinds=['text', 'order', 'crop'])
    response.update(base_project_sha256=ai.digest(p), input_sha256=r['input_sha256'])
    with pytest.raises(ts.TemplateStudioError):
        ai.apply_quick_suggestions(p, r, response, ['crop'], 0, asset_root=root)


def test_scope_and_unavailable_no_fake_or_callback(case):
    p, r, _, _, q, consent = case
    assert set(r['scope']) == {'mode', 'text', 'media'}
    assert 'path' not in r['scope']['media'][0] and 'declaration' not in r['scope']['media'][0]
    result = ai.suggest_quick_changes(p, r, consent)
    assert result['status'] == 'unavailable' and 'suggestions' not in result
    assert result['missing'] == list(ai.MISSING)
    with pytest.raises(TypeError):
        ai.suggest_quick_changes(p, r, consent, transport=lambda: pytest.fail('no production callback'))


@pytest.mark.parametrize('field,value', [('priceVox', None), ('priceVox', -1), ('priceVox', True),
    ('priceVox', 1.5), ('priceVox', float('nan')), ('priceVox', 4), ('maxChargeVox', -1),
    ('maxChargeVox', True), ('maxChargeVox', None), ('expiresAt', 1), ('expiresAt', True),
    ('user_id', 'other'), ('input_sha256', 'bad'), ('scope_sha256', 'bad'), ('task', 'other')])
def test_quote_fails_before_test_dispatch(case, field, value):
    p, r, _, _, q, consent = case
    q[field] = value
    # Re-consenting cannot make an invalid quote acceptable.
    if not (type(value) is float and value != value):
        consent['quote_sha256'] = ai.digest(q)
    transport = ai.TestOnlyTransport(lambda _: pytest.fail('must not dispatch'))
    result = transport.send_for_test(p, r, q, consent, now=1)
    assert result['status'] == 'error' and result['usage_status'] == 'not_sent'


@pytest.mark.parametrize('field,value', [('accepted', False), ('accepted', 1), ('quote_sha256', 'bad'),
                                       ('jobId', ''), ('consentId', '')])
def test_consent_boundary(case, field, value):
    p, r, _, _, q, consent = case
    consent[field] = value
    result = ai.TestOnlyTransport(lambda _: pytest.fail('no consent')).send_for_test(p, r, q, consent, now=1)
    assert result['status'] == 'error' and result['usage_status'] == 'not_sent'


@pytest.mark.parametrize('charge', [None, 0, 2, 3, 4])
def test_actual_charge_and_no_retry(case, charge):
    p, r, response, _, q, consent = case
    calls = []
    response['creditCharged'] = charge
    def callback(payload):
        calls.append(payload)
        return response
    transport = ai.TestOnlyTransport(callback)
    result = transport.send_for_test(p, r, q, consent, now=1)
    assert result['status'] == ('error' if charge == 4 else 'completed')
    if charge != 4:
        assert result['response']['creditCharged'] == charge
    assert transport.send_for_test(p, r, q, consent, now=1)['status'] == 'error'
    assert len(calls) == 1 and calls[0]['consent']['jobId'] == consent['jobId']


@pytest.mark.parametrize('failure', [TimeoutError, RuntimeError, ValueError])
def test_provider_failure_preserves_draft_no_fallback(case, failure):
    p, r, _, _, q, consent = case
    original = ai.digest(p)
    calls = []
    def callback(_):
        calls.append(1)
        raise failure('secret provider details must not escape')
    t = ai.TestOnlyTransport(callback)
    result = t.send_for_test(p, r, q, consent, now=1)
    assert result == dict(status='error', test_only=True, reason=failure.__name__, usage_status='unknown')
    t.send_for_test(p, r, q, consent, now=1)
    assert calls == [1] and ai.digest(p) == original


def test_zero_quote_and_schema_failure(case):
    p, r, response, _, q, consent = case
    q.update(priceVox=0, maxChargeVox=0)
    consent['quote_sha256'] = ai.digest(q)
    response['creditCharged'] = 0
    assert ai.TestOnlyTransport(lambda _: response).send_for_test(p, r, q, consent, now=1)['status'] == 'completed'
    assert ai.TestOnlyTransport(lambda _: {'invalid': True}).send_for_test(p, r, q, consent, now=1)['usage_status'] == 'unknown'


@pytest.mark.parametrize('kinds', [[], ['text', 'text'], ['rights'], [True], [{}], 'text'])
def test_explicit_kind_scope(case, kinds):
    with pytest.raises(ai.SuggestionError):
        ai.build_request(case[0], user_id='test-user', kinds=kinds)


@pytest.mark.parametrize('change', [
    lambda r: r.update(base_revision=False),
    lambda r: r.update(user_id='other'),
    lambda r: r['scope'].update(mode='pixels'),
    lambda r: r.update(input_sha256='bad'),
    lambda r: r.update(extra=True),
])
def test_closed_request_binding(case, change):
    p, r, response, *_ = case
    change(r)
    with pytest.raises(ai.SuggestionError):
        ai.validate_response(p, r, response)


def test_opt_in_only_and_empty_text(case):
    p, _, response, root, *_ = case
    p['text'] = {}
    r = ai.build_request(p, user_id='test-user', kinds=['order'])
    response.update(input_sha256=r['input_sha256'], base_project_sha256=ai.digest(p))
    with pytest.raises(ai.SuggestionError):
        ai.validate_response(p, r, response)
    response['suggestions'] = [response['suggestions'][1]]
    result = ai.apply_quick_suggestions(p, r, response, ['order'], 0, asset_root=root)
    assert result.project['text'] == {} and result.plan['scenes'][0]['text'] == {}


def test_missing_closed_quote_and_consent(case):
    p, r, response, _, q, consent = case
    for malformed in (None, {}, {'accepted': True}):
        result = ai.TestOnlyTransport(lambda _: pytest.fail('invalid consent')).send_for_test(p, r, q, malformed, now=1)
        assert result['status'] == 'error' and result['usage_status'] == 'not_sent'
    for field in q:
        broken = deepcopy(q); del broken[field]
        assert ai.TestOnlyTransport(lambda _: pytest.fail('missing quote field')).send_for_test(p, r, broken, consent, now=1)['usage_status'] == 'not_sent'


def test_compiler_failure_is_atomic(case):
    p, r, response, root, *_ = case
    # Structurally valid, rights-valid project with unsupported compiler profile.
    p['profile']['sha256'] = '0'*64
    r = ai.build_request(p, user_id='test-user', kinds=['text', 'order', 'crop'])
    response.update(input_sha256=r['input_sha256'], base_project_sha256=ai.digest(p))
    original = ai.digest(p)
    with pytest.raises(ts.TemplateStudioError):
        ai.apply_quick_suggestions(p, r, response, ['order'], 0, asset_root=root)
    assert ai.digest(p) == original


@pytest.fixture
def production_case(case, monkeypatch):
    import time
    from autodub import saas_client
    p = case[0]
    r = ai.build_request(p, user_id='a' * 64, kinds=['text', 'order'])
    q = dict(quoteId='server-quote', task=ai.TASK, user_id=r['user_id'],
             input_sha256=r['input_sha256'], scope_sha256=r['scope_sha256'], kinds=r['kinds'],
             priceVox=7, maxChargeVox=7, expiresAt=int(time.time()) + 300)
    c = dict(consentId='consent-production', jobId='job-production', accepted=True, quote_sha256=ai.digest(q))
    response = dict(base_revision=r['base_revision'], base_project_sha256=r['base_project_sha256'],
                    input_sha256=r['input_sha256'], suggestions=[], usage_status='completed', creditCharged=7)
    receipt = dict(status='completed', jobId=c['jobId'], quoteId=q['quoteId'], consentId=c['consentId'],
                   quote_sha256=c['quote_sha256'], input_sha256=r['input_sha256'], scope_sha256=r['scope_sha256'],
                   kinds=r['kinds'], priceVox=7, maxChargeVox=7, reservedVox=7, creditCharged=7,
                   usage_status='completed', response=response)
    monkeypatch.setattr(saas_client, 'is_configured', lambda: True)
    ai._sent_jobs.clear()
    return p, r, q, c, receipt


def test_production_separate_quote_no_execution_and_explicit_consent(production_case, monkeypatch):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    calls = []
    class Client:
        def _request(self, method, path, **kwargs):
            calls.append((method, path, kwargs))
            assert kwargs['_retry_auth'] is False
            return deepcopy(q if path.endswith('quick-suggestion-quotes') else receipt)
    monkeypatch.setattr(saas_client, 'get_client', lambda: Client())
    assert ai.request_quick_quote(p, r) == q
    assert len(calls) == 1
    declined = dict(c, accepted=False)
    with pytest.raises(ai.SuggestionError):
        ai.suggest_quick_changes(p, r, declined, quote=q)
    assert len(calls) == 1
    result = ai.suggest_quick_changes(p, r, c, quote=q)
    assert result == receipt and result['response']['creditCharged'] == 7
    assert calls[-1][2]['json_body'] == dict(request=r, quoteId=q['quoteId'], consent=c)
    with pytest.raises(ai.SuggestionError, match='already sent'):
        ai.suggest_quick_changes(p, r, c, quote=q)
    assert len(calls) == 2
    assert ai.lookup_quick_status(p, r, q, c) == receipt
    assert calls[-1][1].endswith('quick-suggestion-status')


def test_production_timeout_preserves_quote_consent_no_retry(production_case, monkeypatch):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    original = deepcopy(p)
    calls = []
    class Client:
        def _request(self, method, path, **kwargs):
            calls.append(path)
            raise TimeoutError('private input or token must not escape')
    monkeypatch.setattr(saas_client, 'get_client', lambda: Client())
    result = ai.suggest_quick_changes(p, r, c, quote=q)
    assert result == dict(status='usage_unknown', usage_status='unknown', creditCharged=None,
                          quote=q, consent=c, input_sha256=r['input_sha256'])
    assert p == original and len(calls) == 1
    with pytest.raises(ai.SuggestionError):
        ai.suggest_quick_changes(p, r, c, quote=q)
    assert len(calls) == 1


@pytest.mark.parametrize('field,value', [('creditCharged', 0), ('maxChargeVox', 8),
    ('reservedVox', True), ('consentId', 'another'), ('status', 'fake'), ('input_sha256', '0' * 64)])
def test_production_malformed_receipt_remains_unknown(production_case, monkeypatch, field, value):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    receipt[field] = value
    class Client:
        def _request(self, *args, **kwargs):
            return receipt
    monkeypatch.setattr(saas_client, 'get_client', lambda: Client())
    result = ai.suggest_quick_changes(p, r, c, quote=q)
    assert result['status'] == 'usage_unknown' and result['creditCharged'] is None
    with pytest.raises(ai.SuggestionError):
        ai.lookup_quick_status(p, r, q, c)


def test_production_local_off_no_transport_and_crop_no_upload(production_case, monkeypatch):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    monkeypatch.setattr(saas_client, 'get_client', lambda: pytest.fail('must not transport'))
    monkeypatch.setattr(saas_client, 'is_configured', lambda: False)
    with pytest.raises(ai.SuggestionError):
        ai.request_quick_quote(p, r)
    with pytest.raises(ai.SuggestionError):
        ai.suggest_quick_changes(p, r, c, quote=q)
    assert not ai._sent_jobs
    crop = ai.build_request(p, user_id=r['user_id'], kinds=['crop'])
    with pytest.raises(ai.SuggestionError, match='crop unavailable'):
        ai.request_quick_quote(p, crop)


def test_production_status_expired_quote_and_unknown_charge(production_case, monkeypatch):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    q['expiresAt'] = 1
    c['quote_sha256'] = ai.digest(q)
    receipt.update(status='usage_unknown', usage_status='unknown', creditCharged=None,
                   response=None, quote_sha256=c['quote_sha256'])
    class Client:
        def _request(self, method, path, **kwargs):
            assert path.endswith('quick-suggestion-status')
            return receipt
    monkeypatch.setattr(saas_client, 'get_client', lambda: Client())
    with pytest.raises(ai.SuggestionError, match='expired'):
        ai.suggest_quick_changes(p, r, c, quote=q)
    assert ai.lookup_quick_status(p, r, q, c) == receipt


def test_production_named_predispatch_quota_preserved(production_case, monkeypatch):
    from autodub import saas_client
    p, r, q, c, receipt = production_case
    class Client:
        def _request(self, *args, **kwargs):
            raise saas_client.SaasError('quota', code='QUICK_QUOTA_EXCEEDED', status=429)
    monkeypatch.setattr(saas_client, 'get_client', lambda: Client())
    result = ai.suggest_quick_changes(p, r, c, quote=q)
    assert result == dict(status='quota', code='QUICK_QUOTA_EXCEEDED', usage_status='not_sent',
                          creditCharged=0, quote=q, consent=c)
