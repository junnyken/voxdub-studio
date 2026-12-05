"""Lossless explicit text mapping; T1 declarations only, no renderer dispatch."""
import copy
import math

from autodub import template_studio as ts
from autodub.script_review import content_hash, validate_approval


def adapt_reviewed_script(script, brief, evidence, approval, base_project, mapping, *, asset_root):
    """Map slot -> ordered zero-based line indices, consuming every line once.

    Caller supplies duration (integer ceil or greater than total script seconds),
    assets/ownership/brand/voice. Template timing remains its equal-frame policy;
    this does not align narration or establish per-scene reading time.
    Every text slot must be mapped: no unreviewed base text survives.
    """
    reviewed = validate_approval(approval, script, brief, evidence)
    project = copy.deepcopy(base_project)
    template = ts.load_template(project['template']['id'])
    slots = {s['id'] for s in template['slots'] if s['kind'] == 'text'}
    if not isinstance(mapping, dict) or set(mapping) != slots:
        raise ValueError('explicit mapping required for exactly all template text slots')
    consumed = []
    for slot, indices in mapping.items():
        if not isinstance(indices, list) or not indices:
            raise ValueError('each text slot requires a nonempty line index list')
        for index in indices:
            if type(index) is not int or not 0 <= index < len(script['lines']):
                raise ValueError('unsupported line index')
        consumed.extend(indices)
        project['bindings'][slot] = '\n'.join(script['lines'][i]['text'] for i in indices)
    if sorted(consumed) != list(range(len(script['lines']))):
        raise ValueError('every script line must be consumed exactly once')
    duration = math.fsum(line['duration_s'] for line in script['lines'])
    declared = project.get('duration_seconds')
    if type(declared) is not int or declared < duration:
        raise ValueError('caller duration must cover exact script sum; no automatic compression')
    validated = ts.validate_project(project, asset_root)
    manifest = {'schema': 'script-template-mapping-v1', 'mapping': copy.deepcopy(mapping),
        'script_hash': reviewed['report']['script_hash'],
        'brief_hash': reviewed['report']['brief_hash'],
        'evidence_hash': reviewed['report']['evidence_hash'], 'review_hash': reviewed['review_hash'],
        'project_hash': content_hash(validated), 'script_duration_s': duration,
        'timing_policy': 'caller-duration-covers-sum; template equal-integer-frames; no narration alignment',
        'limitations': ['T1 asset declarations only; media preflight and human timing review required.',
                        'No render, media import, voice synthesis or application UI integration.']}
    return {'project': validated, 'mapping_manifest': manifest,
            'status': 'ready_for_media_preflight', 'requires_human_review': True}
