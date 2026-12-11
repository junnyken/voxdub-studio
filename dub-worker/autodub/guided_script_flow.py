"""Local H2 attachment sidecar. Integrity and import attestation, never flow proof.

No IO or session schema changes. Pass independently acquired media bytes, not a
caller hash. H2's public artifact has no media/evidence revision identity; even
an intact envelope always requires review. Revalidate against the current session
on every use. Serialized provenance is historical and confers no active approval.
"""
import copy
import hashlib

from autodub import guided_script_session as g

SCHEMA = 'guided-script-flow-attestation-v1'
ROLES = {'hook', 'problem_context', 'tension', 'proof', 'demonstration',
         'payoff', 'twist', 'objection', 'cta', 'transition', 'unknown'}
STATUSES = {'no_text', 'unconfirmed', 'unavailable', 'failed', 'ok'}


def _identity(session):
    # Bind source declarations, extraction attempts, revisions AND active review
    # state. Loading a session clears confirmations and therefore stales a binding.
    return g._hash({k: session[k] for k in
                    ('source', 'records', 'attempts', 'active_confirmations')})


def _artifact(artifact, duration):
    g._tree(artifact)
    if len(g._json(artifact)) > g.MAX_BYTES or type(artifact) is not dict:
        raise ValueError('bounded artifact object required')
    if artifact.get('status') not in {'queued', 'extracting_evidence', 'analyzing',
                                      'ready', 'blocked', 'failed'}:
        raise ValueError('invalid H2 status')
    if artifact.get('sourceType') not in {'file', 'url'}:
        raise ValueError('invalid H2 source type')
    g._text(artifact.get('sourceReference'))
    beats = artifact.get('beats')
    if type(beats) is not list or not 1 <= len(beats) <= 1000:
        raise ValueError('nonempty bounded beats required')
    for beat in beats:
        if type(beat) is not dict:
            raise ValueError('beat object required')
        if beat.get('beatType') not in ROLES or beat.get('evidenceStatus') not in STATUSES:
            raise ValueError('invalid or missing role/evidence status')
        g._number(beat.get('startS'), duration)
        g._number(beat.get('endS'), duration)
        if beat['startS'] >= beat['endS']:
            raise ValueError('invalid beat interval')


def attest_flow_import(session, artifact, source_bytes, *, attester, note,
                       expected_session_hash):
    """Capture an explicit local import declaration; NOT algorithmic matching.

    The attester asserts that the H2 artifact concerns these bytes and this VG7
    evidence revision. Comparing actual bytes to VG7 detects a different source,
    but cannot prove that H2 analyzed them. No confirmation is created.
    """
    session = g.validate_session(session)
    if expected_session_hash != session['snapshot_hash']:
        raise ValueError('stale session')
    if type(source_bytes) is not bytes or len(source_bytes) != session['source']['size_bytes']:
        raise ValueError('actual source bytes with matching size required')
    digest = hashlib.sha256(source_bytes).hexdigest()
    if digest != session['source']['media_sha256']:
        raise ValueError('source mismatch')
    _artifact(artifact, session['source']['duration'])
    g._text(attester)
    g._text(note)
    return g._sealed({'schema': SCHEMA, 'artifact': copy.deepcopy(artifact),
                      'artifact_hash': g._hash(artifact), 'source_sha256': digest,
                      'evidence_revision': _identity(session),
                      'provenance': {'kind': 'user_attested_local_import',
                                     'attester': attester, 'note': note}}, 'hash')


def flow_readiness(session, attachment=None):
    """Structured fail-closed readiness; no H2 artifact is verified by this layer."""
    def result(level, *reasons):
        return {'readiness': level, 'reasons': list(reasons),
                'verified': False, 'confirmed': False}

    try:
        session = g.validate_session(session)
    except (ValueError, TypeError, KeyError):
        return result('unavailable', 'invalid_session')
    if attachment is None:
        return result('unavailable', 'attachment_missing')
    try:
        g._tree(attachment)
        g._fields(attachment, 'schema artifact artifact_hash source_sha256 evidence_revision provenance hash')
        g._check(attachment, 'hash')
        if attachment['schema'] != SCHEMA:
            raise ValueError('schema')
        g._fields(attachment['provenance'], 'kind attester note')
        if attachment['provenance']['kind'] != 'user_attested_local_import':
            raise ValueError('provenance')
        for key in ('attester', 'note'):
            g._text(attachment['provenance'][key])
        if attachment['artifact_hash'] != g._hash(attachment['artifact']):
            raise ValueError('artifact hash')
        _artifact(attachment['artifact'], session['source']['duration'])
    except (ValueError, TypeError, KeyError):
        return result('unavailable', 'invalid_or_identityless_attachment')
    if attachment['source_sha256'] != session['source']['media_sha256']:
        return result('unavailable', 'source_mismatch')
    if attachment['evidence_revision'] != _identity(session):
        return result('unavailable', 'stale_evidence_revision')
    artifact = attachment['artifact']
    if artifact['status'] != 'ready':
        return result('unavailable', 'artifact_not_ready')
    reasons = ['artifact_has_no_verified_source_identity', 'import_attestation_only']
    if any(b['beatType'] == 'unknown' for b in artifact['beats']):
        reasons.append('unknown_roles')
    if any(b['evidenceStatus'] != 'ok' for b in artifact['beats']):
        reasons.append('unconfirmed_evidence')
    return result('review_required', *reasons)
