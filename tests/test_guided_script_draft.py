"""Archive validation only; no media inference or authenticity claim."""
import copy
import json
import pytest
from autodub import guided_script_draft as D, guided_script_session as S
from tests.test_guided_script_session import session, confirm, revise


def draft():
    return D.seal(dict(session=confirm(revise(session())), project_root='/project', workroot=None,
        acquisition=None, form=dict(brief={k: '  exact\n' for k in D.BRIEF}, brief_model=None,
        variants=[], tables=[], selected=0, page=2, mapping=['title'], source='/outside/source.mp4',
        notes={k: ' exact ' for k in D.NOTES}, asr=True, ocr=False, chunk_seconds=30)))


def test_roundtrip_history_text_and_inactive_confirmations(tmp_path):
    value = draft()
    path = tmp_path / 'draft.json'
    D.save(value, path)
    loaded = D.load(path)
    assert loaded['form'] == value['form']
    assert loaded['session']['records'] == value['session']['records']
    assert loaded['session']['attempts'] == value['session']['attempts']
    assert not loaded['session']['active_confirmations']
    assert not S.evidence_projection(loaded['session']).records


@pytest.mark.parametrize('mutation', [
    lambda v: v.update(schema='next-version'),
    lambda v: v.update(tool_path='/bin/sh'),
    lambda v: v['form'].update(provider={'token': 'no'}),
    lambda v: v['form'].update(page=True),
    lambda v: v['form'].update(chunk_seconds=0),
    lambda v: v['form']['notes'].update(reviewer={'exec': 'no'}),
])
def test_resealed_unknown_fields_and_malformed_rejected(mutation):
    value = draft()
    mutation(value)
    value['checksum'] = S._hash({k: v for k, v in value.items() if k != 'checksum'})
    with pytest.raises(ValueError):
        D.validate(value)


def test_checksum_duplicate_json_and_missing_acquisition(tmp_path):
    value = draft()
    value['form']['notes']['reviewer'] = 'tampered'
    with pytest.raises(ValueError): D.validate(value)
    path = tmp_path / 'draft.json'
    path.write_text('{"schema":1,"schema":2}')
    with pytest.raises(ValueError): D.load(path)
    assert D.restored_acquisition(draft(), tmp_path) == (None, None)


def test_atomic_failure_keeps_previous(tmp_path, monkeypatch):
    path = tmp_path / 'draft.json'
    D.save(draft(), path)
    original = path.read_bytes()
    monkeypatch.setattr(D.os, 'replace', lambda *a: (_ for _ in ()).throw(OSError('fixture')))
    with pytest.raises(OSError): D.save(draft(), path)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_acquisition_same_root_only_and_traversal_rejected(tmp_path):
    value = draft()
    source = value['session']['source']
    work = tmp_path / 'private'
    work.mkdir()
    media = work / source['local_ref']
    media.parent.mkdir(parents=True, exist_ok=True)
    media.write_bytes(b'not read by restoration')
    value.update(project_root=str(tmp_path), workroot=str(work), acquisition={
        k: source[k] for k in ('media_sha256', 'size_bytes', 'duration', 'local_ref')})
    value['acquisition'].update(verification='bytes_copied_and_sha256_verified', width=100, height=100, fps=25)
    value['checksum'] = S._hash({k: v for k, v in value.items() if k != 'checksum'})
    value = D.validate(value)
    assert D.restored_acquisition(value, tmp_path)[0] == work
    elsewhere = tmp_path / 'other'
    elsewhere.mkdir()
    assert D.restored_acquisition(value, elsewhere) == (None, None)
    media.unlink()
    assert D.restored_acquisition(value, tmp_path) == (None, None)
    value['acquisition']['local_ref'] = '../escape.mp4'
    value['checksum'] = S._hash({k: v for k, v in value.items() if k != 'checksum'})
    with pytest.raises(ValueError): D.validate(value)
