"""Local-only H2 public view binding; no providers, media engines or network."""
import copy
import hashlib
import json

import pytest

from autodub import guided_script_flow as f
from autodub import guided_script_session as g
from tests.test_guided_script_session import source, raw, confirm, revise


@pytest.fixture
def session():
    manifest = source()
    manifest.update(size_bytes=5, media_sha256=hashlib.sha256(b'video').hexdigest())
    record = raw()
    record['source_sha256'] = manifest['media_sha256']
    return g.create_session(manifest, [record])


@pytest.fixture
def artifact():
    # Public camelCase view from routes/flow-blueprints.js; role/text based on
    # BEAT_HOP_LE in flow-blueprint-schema.test.js, not model snake_case output.
    return dict(id='h2', sourceType='file', sourceReference='video.mp4', status='ready',
                languageSourceDetected='en', analysisLanguage='vi',
                evidenceSummary='ASR: 1 câu.', samplingPolicyUsed='adaptive',
                evidenceFingerprint=None, userReviewNote='',
                beats=[dict(startS=0, endS=3, beatType='hook', evidenceStatus='ok',
                            narrativeFunctionVi='Mở đầu bằng cách phủ định một thói quen quen thuộc',
                            pacingNoteVi='Nhịp nhanh, câu ngắn liên tiếp',
                            overlayPatternAbstractVi='Chữ lớn xuất hiện đột ngột giữa khung hình',
                            spokenPatternAbstractVi='Giọng gấp gáp, nhấn mạnh từ phủ định')])


def attach(session, artifact, **kwargs):
    return f.attest_flow_import(session, artifact, b'video', attester='user',
                               note='Explicit source/evidence association at import',
                               expected_session_hash=session['snapshot_hash'], **kwargs)


def test_actual_h2_shape_is_only_attestation(session, artifact):
    before = copy.deepcopy(session)
    envelope = attach(session, artifact)
    assert session == before
    result = f.flow_readiness(session, envelope)
    assert result['readiness'] == 'review_required'
    assert not result['confirmed'] and not result['verified']
    assert envelope['source_sha256'] == hashlib.sha256(b'video').hexdigest()
    artifact['beats'].clear()
    assert envelope['artifact']['beats']
    # Imported serialized provenance has no active approval semantics.
    assert f.flow_readiness(session, json.loads(json.dumps(envelope))) == result


def test_unknown_unconfirmed_preserved(session, artifact):
    artifact['beats'][0].update(beatType='unknown', evidenceStatus='unconfirmed')
    envelope = attach(session, artifact)
    assert envelope['artifact'] == artifact
    assert {'unknown_roles', 'unconfirmed_evidence'} <= set(f.flow_readiness(session, envelope)['reasons'])


@pytest.mark.parametrize('status', ['queued', 'extracting_evidence', 'analyzing', 'blocked', 'failed'])
def test_not_ready(session, artifact, status):
    artifact['status'] = status
    assert f.flow_readiness(session, attach(session, artifact))['reasons'] == ['artifact_not_ready']


@pytest.mark.parametrize('change', [dict(startS=float('nan')), dict(endS=float('inf')),
                                  dict(startS=True), dict(startS=-1), dict(endS=21),
                                  dict(startS=3), dict(beatType='invented'),
                                  dict(evidenceStatus='verified')])
def test_invalid_beats(session, artifact, change):
    artifact['beats'][0].update(change)
    with pytest.raises(ValueError):
        attach(session, artifact)


def test_raw_h2_or_caller_hash_not_identity(session, artifact):
    artifact['source_sha256'] = session['source']['media_sha256']
    assert f.flow_readiness(session, artifact)['readiness'] == 'unavailable'
    with pytest.raises(ValueError, match='actual source bytes'):
        f.attest_flow_import(session, artifact, session['source']['media_sha256'],
                            attester='user', note='note', expected_session_hash=session['snapshot_hash'])
    with pytest.raises(ValueError, match='source mismatch'):
        f.attest_flow_import(session, artifact, b'other', attester='user', note='note',
                            expected_session_hash=session['snapshot_hash'])


def test_stale_revision_and_source_change(session, artifact):
    envelope = attach(session, artifact)
    assert f.flow_readiness(revise(session), envelope)['reasons'] == ['stale_evidence_revision']
    changed = source()
    other = g.create_session(changed, [raw()])
    assert f.flow_readiness(other, envelope)['reasons'] == ['source_mismatch']
    with pytest.raises(ValueError, match='stale session'):
        f.attest_flow_import(revise(session), artifact, b'video', attester='user', note='note',
                            expected_session_hash=session['snapshot_hash'])


def test_session_roundtrip_unchanged_import_revokes_approval(tmp_path, session, artifact):
    approved = confirm(session)
    envelope = attach(approved, artifact)
    g.save_session(approved, tmp_path, 'session.json')
    assert json.loads((tmp_path / 'session.json').read_text()) == approved
    imported = g.load_session(tmp_path, 'session.json')
    assert not imported['active_confirmations']
    assert imported['records'] == approved['records']
    assert f.flow_readiness(imported, envelope)['reasons'] == ['stale_evidence_revision']
    # A legacy unconfirmed session roundtrips exactly, with no new fields.
    g.save_session(session, tmp_path, 'legacy.json')
    assert g.load_session(tmp_path, 'legacy.json') == session


def test_tampered_import_missing_and_unknown_status(session, artifact):
    assert f.flow_readiness(session)['reasons'] == ['attachment_missing']
    envelope = attach(session, artifact)
    envelope['artifact']['beats'][0]['endS'] = 4
    assert f.flow_readiness(session, envelope)['readiness'] == 'unavailable'
    artifact['status'] = 'verified'
    with pytest.raises(ValueError):
        attach(session, artifact)
