"""Focused contract tests; no engines/media/network or GUI fixtures required."""
import copy
import json

import pytest

from autodub import guided_script_session as g


def source():
    return dict(source_id='video', media_sha256='a' * 64,
                hash_status='caller_supplied_unverified', size_bytes=123,
                duration=20, local_ref='media/video.mp4',
                rights=dict(status='declared', declarer='user', declared_at='now', scope='review'))


def raw(rid='speech', quality='unreviewed', kind='transcript', text='original words'):
    return dict(record_id=rid, source_sha256='a' * 64, type=kind, start=0, end=3,
                original_text='' if quality == 'missing' else text, quality=quality,
                engine='local', model='model-digest', engine_version='1',
                options={'language': 'vi'}, options_hash=g._hash({'language': 'vi'}))


def session(**kwargs):
    return g.create_session(source(), [raw(**kwargs)])


def revise(s, text='corrected words'):
    r = s['records'][0]['revisions'][-1]
    return g.revise_record(s, 'speech', text, expected_revision=r['revision'], expected_hash=r['hash'])


def confirm(s):
    r = s['records'][0]['revisions'][-1]
    return g.confirm_records(s, [dict(record_id='speech', revision=r['revision'], hash=r['hash'])],
                             reviewer='human', note='Compared source', expected_session_hash=s['snapshot_hash'])


def test_explicit_review_revision_chain_and_detachment():
    s = session()
    assert not g.evidence_projection(s).records
    c = confirm(s)
    assert len(g.evidence_projection(c).reviewed_records) == 1
    edited = revise(c)
    assert not g.evidence_projection(edited).records
    assert edited['records'][0]['raw'] == s['records'][0]['raw']
    assert len(edited['records'][0]['confirmations']) == 1
    assert len(edited['records'][0]['revisions']) == 2
    assert g.evidence_projection(confirm(edited)).records[0].text == 'corrected words'
    assert len(s['records'][0]['revisions']) == 1
    view = g.all_source_text(edited)
    view['records'].clear()
    assert edited['records']


@pytest.mark.parametrize('quality', ['missing', 'noisy'])
def test_noisy_origin_can_be_corrected_but_never_auto_confirmed(quality):
    s = session(quality=quality)
    with pytest.raises(ValueError):
        confirm(s)
    assert not g.evidence_projection(revise(s, '')).records
    fixed = confirm(revise(s))
    assert fixed['records'][0]['raw']['quality'] == quality
    assert g.evidence_projection(fixed).records[0].quality == 'reviewed'
    assert not g.evidence_projection(revise(fixed)).records


def test_ocr_not_spoken_and_all_source_lexical_archive():
    s = session(kind='ocr')
    assert g.all_source_text(s)['records'][0]['raw']['original_text'] == 'original words'
    projection = g.evidence_projection(confirm(s))
    assert projection.records[0].type == 'ocr'
    assert 'Spoken words missing; OCR is not a transcript.' in projection.limitations


def test_stale_operations_rejected():
    s = session()
    changed = revise(s)
    r = s['records'][0]['revisions'][0]
    with pytest.raises(ValueError):
        g.revise_record(changed, 'speech', 'lost', expected_revision=0, expected_hash=r['hash'])
    with pytest.raises(ValueError):
        g.confirm_records(changed, [dict(record_id='speech', revision=0, hash=r['hash'])],
                          reviewer='human', note='review', expected_session_hash=changed['snapshot_hash'])
    with pytest.raises(ValueError):
        g.confirm_records(changed, [], reviewer='human', note='review', expected_session_hash=s['snapshot_hash'])
    with pytest.raises(ValueError):
        g.merge_attempt(changed, [], state='extracted', expected_session_hash=s['snapshot_hash'])


@pytest.mark.parametrize('state', sorted(g.STATES))
def test_attempts_keep_corrections_and_partial_status(state):
    s = confirm(revise(session()))
    before = copy.deepcopy(s['records'][0])
    merged, diff = g.merge_attempt(s, [raw(text='rerun'), raw(rid='ocr', kind='ocr')],
                                 state=state, expected_session_hash=s['snapshot_hash'])
    assert diff == dict(new=['ocr'], conflicts=['speech'], unchanged=[])
    assert merged['records'][0] == before
    assert merged['attempts'][0]['state'] == state
    assert merged['attempts'][0]['candidates'][0]['original_text'] == 'rerun'
    assert len(g.evidence_projection(merged).records) == 1
    assert merged['records'][1]['confirmations'] == []


def test_unchanged_rerun_and_cache_identity():
    s = session()
    _, diff = g.merge_attempt(s, [raw()], state='extracted', expected_session_hash=s['snapshot_hash'])
    assert diff['unchanged'] == ['speech']
    args = dict(engine='local', model='digest', engine_version='1', options={'b': 2, 'a': 1})
    key = g.cache_key('a' * 64, **args)
    assert key == g.cache_key('a' * 64, **{**args, 'options': {'a': 1, 'b': 2}})
    for field, value in [('engine_version', '2'), ('model', 'new'), ('options', {'a': 3})]:
        assert key != g.cache_key('a' * 64, **{**args, field: value})
    assert key != g.cache_key('b' * 64, **args)


@pytest.mark.parametrize('mutate', [
    lambda s: s.update(extra=True),
    lambda s: s['source'].update(duration=float('nan')),
    lambda s: s['source'].update(duration=True),
    lambda s: s['source'].update(local_ref='../outside'),
    lambda s: s['source'].update(local_ref='C:/outside'),
    lambda s: s['source'].update(hash_status='verified'),
    lambda s: s['records'].append(copy.deepcopy(s['records'][0])),
    lambda s: s['records'][0]['raw'].update(end=21),
    lambda s: s['records'][0]['raw'].update(quality='reviewed'),
    lambda s: s['records'][0]['raw'].update(options_hash='b' * 64),
    lambda s: s['records'][0]['raw'].update(source_sha256='b' * 64),
    lambda s: s['records'][0]['revisions'][0].update(corrected_text='forged'),
])
def test_invalid_contract_even_with_recomputed_outer_hash(mutate):
    s = session()
    mutate(s)
    with pytest.raises(ValueError):
        g._finish(s)


def test_snapshot_tampering_and_human_stamp_binding():
    s = confirm(session())
    s['records'][0]['confirmations'][0]['reviewer'] = 'someone else'
    with pytest.raises(ValueError):
        g.validate_session(s)
    with pytest.raises(ValueError):
        g._finish(s)


def test_save_reopen_preserves_history_requires_fresh_action(tmp_path):
    s = confirm(revise(session()))
    g.save_session(s, tmp_path, 'session.json')
    loaded = g.load_session(tmp_path, 'session.json')
    assert loaded['records'] == s['records']
    assert not g.evidence_projection(loaded).records
    assert g.evidence_projection(confirm(loaded)).records
    assert loaded['source']['rights']['status'] == 'declared'
    assert loaded['source']['hash_status'] == 'caller_supplied_unverified'


def test_replace_failure_keeps_previous_bytes(tmp_path, monkeypatch):
    s = session()
    g.save_session(s, tmp_path, 'session.json')
    previous = (tmp_path / 'session.json').read_bytes()
    def fail(*args):
        raise OSError('disk failure')
    monkeypatch.setattr(g.os, 'replace', fail)
    with pytest.raises(OSError):
        g.save_session(revise(s), tmp_path, 'session.json')
    assert (tmp_path / 'session.json').read_bytes() == previous
    assert sorted(p.name for p in tmp_path.iterdir()) == ['session.json']


@pytest.mark.parametrize('payload', [b'{"schema":1,"schema":2}', b'{"x":NaN}', b'[' * 1100,
                                    b' ' * (g.MAX_BYTES + 1)])
def test_bounded_strict_json(tmp_path, payload):
    (tmp_path / 'session.json').write_bytes(payload)
    with pytest.raises(ValueError):
        g.load_session(tmp_path, 'session.json')


def test_paths_and_symlinks(tmp_path):
    for path in ('../escape', '/absolute', 'a/../b', 'a\\b', 'a//b'):
        with pytest.raises(ValueError):
            g.save_session(session(), tmp_path, path)
    (tmp_path / 'link').symlink_to(tmp_path / 'real')
    with pytest.raises(ValueError):
        g.save_session(session(), tmp_path, 'link')


def test_caps_and_duplicate_attempt_ids():
    s = session()
    with pytest.raises(ValueError):
        g.merge_attempt(s, [raw(), raw()], state='partial', expected_session_hash=s['snapshot_hash'])
    with pytest.raises(ValueError):
        g.create_session(source(), [raw(text='x' * 65537)])
    bad = source()
    bad['duration'] = 86401
    with pytest.raises(ValueError):
        g.create_session(bad, [])
    with pytest.raises(ValueError):
        g.merge_attempt(s, [], state='complete', expected_session_hash=s['snapshot_hash'])
