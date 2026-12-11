"""Bounded local import caller. No engines, approvals, or script export.

The bytes-only attestation API is intentionally capped here at 64 MiB of media
(plus one sentinel byte); JSON inputs are capped at the session's 5 MiB limit.
Larger media needs a future streaming contract, not a caller-supplied digest.
"""
import json
import os
from pathlib import Path
import stat

from autodub import guided_script_session as g
from autodub.guided_script_flow import attest_flow_import
from autodub.guided_script_flow_preview import build_flow_preview
from autodub.utils import save_json_atomic

MAX_SOURCE_BYTES = 64 * 1024 * 1024


def _read(path, cap):
    with path.open('rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('regular local file required')
        if os.fstat(stream.fileno()).st_size > cap:
            raise ValueError(f'file exceeds {cap} byte limit: {path}')
        payload = stream.read(cap + 1)
    if len(payload) > cap:
        raise ValueError(f'file exceeds {cap} byte limit: {path}')
    return payload


def _object(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result

    def constant(_):
        raise ValueError('nonfinite JSON')

    value = json.loads(_read(path, g.MAX_BYTES), object_pairs_hook=pairs,
                       parse_constant=constant)
    g._tree(value)
    if type(value) is not dict:
        raise ValueError('JSON object required')
    return value


def _output_paths(paths, output):
    inputs = [Path(p).absolute() for p in paths]
    target = Path(output).absolute()
    if any(p.is_symlink() for p in (target, *target.parents)):
        raise ValueError('output symlinks forbidden')
    if target.exists() and not target.is_file():
        raise ValueError('output must be a file')
    if not target.parent.is_dir():
        raise ValueError('output parent must exist')
    for path in inputs:
        if not path.is_file():
            raise ValueError(f'local input file required: {path}')
        if target.resolve() == path.resolve() or (target.exists() and os.path.samefile(target, path)):
            raise ValueError('output must not overwrite any input/source file')
    return inputs, target


def import_flow_preview(*, session, artifact, source, brief, output,
                        intent, attester, note, fill_content=False):
    """Save attestation and preview together, bound to the trust-reset session.

    Return the preview; exit success means saved, never approved/export-ready.
    Inputs are read-only. Existing unrelated output files may be replaced.
    """
    if intent != 'brand_rewrite':
        raise ValueError('explicit brand_rewrite intent required')
    g._text(attester)
    g._text(note)
    inputs, target = _output_paths((session, artifact, source, brief), output)
    session_path, artifact_path, source_path, brief_path = inputs
    loaded = g.load_session(session_path.parent, session_path.name)
    h2 = _object(artifact_path)
    product = _object(brief_path)
    media = _read(source_path, MAX_SOURCE_BYTES)
    attachment = attest_flow_import(loaded, h2, media, attester=attester, note=note,
                                   expected_session_hash=loaded['snapshot_hash'])
    preview = build_flow_preview(loaded, attachment, product, intent=intent, fill_content=fill_content)
    save_json_atomic({'schema': 'guided-script-flow-local-import-v1',
                      'session_confirmations_reset': True,
                      'attachment': attachment, 'preview': preview}, str(target))
    return preview


def working_flow_draft(*, operation, session, attachment, source, brief, preview,
                       output, intent, draft=None, line_id=None, text=None,
                       fill_content=False, voice=None, style=None, root=None, timeout_s=None):
    """Local bounded draft caller; supplied parents are never re-attested."""
    import hashlib
    from .guided_script_flow_draft import create_flow_draft, edit_flow_draft, validate_flow_draft

    if operation not in {'create', 'edit', 'validate', 'measure-fit'}:
        raise ValueError('unknown working draft operation')
    if intent != 'brand_rewrite':
        raise ValueError('explicit brand_rewrite intent required')
    if operation == 'create' and draft is not None:
        raise ValueError('create does not accept --draft')
    if operation != 'create' and draft is None:
        raise ValueError('--draft required for edit/validate')
    if operation == 'measure-fit':
        if line_id is None or not voice or style is None or root is None or timeout_s is None:
            raise ValueError('measure-fit requires --draft, --line-id, --voice, --style, --root, --timeout-s')
        if text is not None:
            raise ValueError('measure-fit reads exact draft text; --text forbidden')
    elif any(x is not None for x in (voice, style, root, timeout_s)):
        raise ValueError('local TTS options are only allowed for measure-fit')
    if operation == 'edit':
        if line_id is None or text is None:
            raise ValueError('edit requires --line-id and --text')
    elif operation != 'measure-fit' and (line_id is not None or text is not None):
        raise ValueError('--line-id and --text are only allowed for edit')
    paths = [session, attachment, source, brief, preview]
    if draft is not None:
        paths.append(draft)
    inputs, target = _output_paths(paths, output)
    session_path, attachment_path, source_path, brief_path, preview_path = inputs[:5]
    current = g.load_session(session_path.parent, session_path.name)
    imported = _object(attachment_path)
    # Existing local-import output is usable directly as the attachment parent.
    if imported.get('schema') == 'guided-script-flow-local-import-v1':
        imported = imported['attachment']
    viewed = _object(preview_path)
    if viewed.get('schema') == 'guided-script-flow-local-import-v1':
        viewed = viewed['preview']
    product = _object(brief_path)
    media = _read(source_path, MAX_SOURCE_BYTES)
    if (len(media) != current['source']['size_bytes'] or
            hashlib.sha256(media).hexdigest() != current['source']['media_sha256']):
        raise ValueError('source mismatch')
    parents = (viewed, current, imported, product)
    options = dict(intent=intent, fill_content=fill_content)
    if operation == 'create':
        result = create_flow_draft(*parents, **options)
    else:
        result = validate_flow_draft(_object(inputs[5]), *parents, **options)
        if operation == 'measure-fit':
            from .guided_script_flow_tts_fit import probe_local_draft
            result = probe_local_draft(result, *parents, **options, line_id=line_id,
                                       voice=voice, style=style, root=root, timeout_s=timeout_s)
        elif operation == 'edit':
            indices = [i for i, line in enumerate(result['lines']) if line['line_id'] == line_id]
            if len(indices) != 1:
                raise ValueError('unknown stable line ID')
            result = edit_flow_draft(result, *parents, **options, index=indices[0],
                                     text=text, expected_draft_hash=result['draft_hash'])
    save_json_atomic(result, str(target))
    return result
