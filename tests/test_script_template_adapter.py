"""T1 only: actual temporary fixture bytes deliberately are NOT valid media."""
import copy
import hashlib

import pytest

from autodub import template_studio as ts
from autodub.script_review import build_review, approve_review
from autodub.script_template_adapter import adapt_reviewed_script
from tests.test_script_review import approved


def base(tmp_path, name='product-focus'):
    template = ts.load_template(name)
    bindings, assets = {}, {}
    for slot in template['slots']:
        key, kind = slot['id'], slot['kind']
        if kind == 'text':
            bindings[key] = 'manual placeholder'
        elif slot['required']:
            data = ('T1-byte-fixture-' + key).encode()
            path = key + '.png'
            (tmp_path / path).write_bytes(data)
            bindings[key] = key
            assets[key] = {'path': path, 'sha256': hashlib.sha256(data).hexdigest(),
                'kind': 'image' if kind == 'media' else kind, 'size': len(data),
                'declaration': {'source': 'local', 'owner': 'fixture-caller',
                    'license': 'test declaration only', 'consent': True, 'ai_origin': False}}
    return {'schema_version': 'voxdub.template-project.v1',
        'template': {'id': name, 'version': 1, 'sha256': hashlib.sha256(
            (ts.TEMPLATE_DIR / (name + '.json')).read_bytes()).hexdigest()},
        'duration_seconds': 4, 'bindings': bindings, 'assets': assets,
        'brand': {'snapshot_version': 1, 'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'},
        'voice': {'snapshot_version': 1, 'mode': 'none'}}


def adapt(tmp_path, mapping=None, project=None, data=None):
    s, b, e, a = data or approved()
    return adapt_reviewed_script(s, b, e, a, project or base(tmp_path),
        mapping if mapping is not None else {'title': [0], 'cta': [1]}, asset_root=tmp_path)


@pytest.mark.parametrize('name', ['product-focus', 'service-steps', 'announcement'])
def test_exact_project_compiles_without_asset_changes(tmp_path, name):
    project = base(tmp_path, name)
    original = copy.deepcopy(project)
    s, b, e, a = approved()
    slots = [x['id'] for x in ts.load_template(name)['slots'] if x['kind'] == 'text']
    while len(s['lines']) < len(slots):
        s['lines'].append({'role': 'body', 'text': 'Acme', 'duration_s': 0.5})
    grounding = {i: {'refs': ['brief:product_name'], 'claims': []}
                 for i in range(len(s['lines']))}
    a = approve_review(build_review(s, b, e, grounding), s, b, e, reviewer='caller', note='all lines reviewed')
    project['duration_seconds'] = 5
    result = adapt(tmp_path, dict(zip(slots, [[i] for i in range(len(slots))])), project, (s,b,e,a))
    assert result['status'] == 'ready_for_media_preflight'
    assert result['requires_human_review'] is True
    assert result['project']['assets'] == original['assets']
    assert result['mapping_manifest']['review_hash'] == a['review_hash']
    plan = ts.compile_project(result['project'], tmp_path)
    assert plan['total_frames'] == 150
    assert set(result['project']) == set(original)


@pytest.mark.parametrize('mapping', [{'title': [0], 'cta': [0]}, {'title': [0], 'cta': []},
    {'title': [0]}, {'title': [0], 'cta': [2]}, {'title': [0], 'cta': [True]},
    {'title': [0], 'cta': ['1']}, {'unsupported': [0, 1]}])
def test_no_loss_duplicates_or_unsupported_mapping(tmp_path, mapping):
    with pytest.raises(ValueError):
        adapt(tmp_path, mapping)


def test_no_compression_or_overflow(tmp_path):
    project = base(tmp_path)
    project['duration_seconds'] = 3
    with pytest.raises(ValueError, match='duration'):
        adapt(tmp_path, project=project)
    s, b, e, a = approved()
    s['lines'][0]['text'] = 'x'*81
    g = {i: {'refs': ['brief:product_name'], 'claims': []} for i in range(2)}
    a = approve_review(build_review(s,b,e,g),s,b,e,reviewer='caller',note='reviewed')
    with pytest.raises(ts.TemplateStudioError) as exc:
        adapt(tmp_path, data=(s,b,e,a))
    assert exc.value.code == 'TEXT_OVERFLOW'


def test_newline_combination_and_stale_approval(tmp_path):
    s,b,e,a = approved()
    s['lines'].append({'role': 'body', 'text': 'Acme', 'duration_s': 0.25})
    g = {i: {'refs': ['brief:product_name'], 'claims': []} for i in range(3)}
    a = approve_review(build_review(s,b,e,g),s,b,e,reviewer='caller',note='reviewed')
    project = base(tmp_path)
    project['duration_seconds'] = 5
    result = adapt(tmp_path, {'title': [0,2], 'cta': [1]}, project, (s,b,e,a))
    assert result['project']['bindings']['title'] == 'Meet Acme\nAcme'
    s['lines'][0]['text'] += '!'
    with pytest.raises(ValueError):
        adapt(tmp_path, project=project, data=(s,b,e,a))


def test_line_count_overflow(tmp_path):
    s,b,e,a = approved()
    s['lines'][0]['text'] = 'a\nb\nc\nd'
    g = {i: {'refs': ['brief:product_name'], 'claims': []} for i in range(2)}
    a = approve_review(build_review(s,b,e,g),s,b,e,reviewer='caller',note='reviewed')
    with pytest.raises(ts.TemplateStudioError):
        adapt(tmp_path, data=(s,b,e,a))
