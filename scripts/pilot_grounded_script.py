"""STEP5 local technical pilot. Supplied text fixtures, never ASR/OCR accuracy."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw
from autodub import template_studio as ts
from autodub.script_evidence import build_evidence
from autodub.script_review import build_review, approve_review
from autodub.script_template_adapter import adapt_reviewed_script
from autodub.script_generator import generate_scripts
from autodub.script_storyboard import compress_script, build_storyboard

REVIEWER = 'TEST_NOT_HUMAN_UAT'
# Authored before execution, independent of analyzer/generator output.
TRUTH = {'transcript': 'First arrange the blue cards then leave space for the next idea',
         'roles': ['hook', 'explanation', 'cta'], 'ocr': 'BLUE CARDS',
         'origin': 'independently authored supplied fixture; not measured extraction',
         'speech_audio_present': False}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(root, name, value):
    (root / name).write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def run(root):
    root = Path(root).resolve()
    source = Path(__file__).resolve().parents[1]
    if root == source or source in root.parents:
        raise ValueError('pilot output must be outside source tree')
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        raise ValueError('fresh empty output directory required')
    image = Image.new('RGB', (160, 96), '#154678')
    ImageDraw.Draw(image).text((8, 32), TRUTH['ocr'], fill='white')
    image.save(root / 'cards.png')
    with wave.open(str(root / 'signal.wav'), 'wb') as wav:
        wav.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        wav.writeframes(b''.join(struct.pack('<h', 1200 if i % 80 < 40 else -1200)
                                 for i in range(16000)))
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-i', str(root/'cards.png'),
                    '-i', str(root/'signal.wav'), '-t', '1', '-r', '30', '-c:v', 'libx264',
                    '-threads', '1', '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s16le',
                    str(root/'reference.mov')], check=True, timeout=20)
    sources = [{'source_id': 'reference', 'duration': 1,
                'media_sha256': sha(root/'reference.mov')}]
    record = {'record_id': 'speech', 'source_id': 'reference', 'start': 0, 'end': 1,
              'type': 'transcript', 'quality': 'reviewed', 'text': TRUTH['transcript'],
              'source_sha256': sources[0]['media_sha256']}
    evidence = build_evidence(sources, [record]).to_dict()
    brief = dict(product_name='Card Kit', category='stationery', target_audience='teams',
                 main_problem='scattered notes', key_benefits=['visible ideas'], proof_points=[],
                 campaign_goal='introduce', cta='Explore cards', forbidden_claims=[])
    script = {'status': 'ready_for_review', 'lines': [
        {'role': 'hook', 'text': 'Meet Card Kit', 'duration_s': .5},
        {'role': 'cta', 'text': 'Explore cards', 'duration_s': .5}]}
    grounding = {0: {'refs': ['evidence:speech', 'brief:product_name'],
                    'claims': [{'text': 'Card Kit', 'brief_field': 'product_name'}]},
                 1: {'refs': ['brief:cta'], 'claims': [{'text': 'Explore cards', 'brief_field': 'cta'}]}}
    project = {'schema_version': 'voxdub.template-project.v1',
               'template': {'id': 'announcement', 'version': 1,
                            'sha256': sha(ts.TEMPLATE_DIR/'announcement.json')},
               'duration_seconds': 1, 'bindings': {'media1': 'image', 'voice': 'signal'},
               'assets': {}, 'brand': {'snapshot_version': 1,
               'font_id': 'system-segoe-ui-v1', 'color_id': 'indigo'},
               'voice': {'snapshot_version': 1, 'mode': 'file', 'asset': 'signal'}}
    for key, name, kind in [('image', 'cards.png', 'image'), ('signal', 'signal.wav', 'voice')]:
        path = root/name
        project['assets'][key] = {'path': name, 'sha256': sha(path), 'size': path.stat().st_size,
            'kind': kind, 'declaration': {'source': 'local', 'owner': REVIEWER,
            'license': 'original generated pilot fixture', 'consent': True, 'ai_origin': False}}
    cases = []

    def review_case(name, s, e, g, expected):
        report = build_review(s, brief, e, g)
        cases.append({'case': name, 'expected': expected, 'actual': report['status'],
                      'errors': report['errors'], 'matched': report['status'] == expected})
        save(root, name+'.json', report)
        return report

    report = review_case('supplied_clear_speech_contract_only', script, evidence, grounding,
                         'ready_for_user_review')
    approval = approve_review(report, script, brief, evidence, reviewer=REVIEWER,
                              note='Automated fixture approval only; no human watched or listened')
    mapping = {'title': [0], 'cta': [1]}
    adapted = adapt_reviewed_script(script, brief, evidence, approval, project, mapping, asset_root=root)
    for slot, indices in mapping.items():
        assert adapted['project']['bindings'][slot] == '\n'.join(script['lines'][i]['text'] for i in indices)
    for quality in ('missing', 'noisy'):
        changed = copy.deepcopy(evidence)
        changed['records'][0].update(quality=quality, text='' if quality == 'missing' else '???')
        review_case(quality, script, changed, grounding, 'blocked')
    unknown = copy.deepcopy(evidence)
    unknown['sources'].append(dict(source_id='unknown', duration=1, media_sha256='a'*64))
    review_case('unknown_source_without_evidence', script, unknown, grounding, 'blocked')
    ocr = build_evidence(sources, [dict(record, type='ocr', text=TRUTH['ocr'])])
    review_case('ocr_only', script, ocr, grounding, 'ready_for_user_review')
    save(root, 'ocr_limitations.json', list(ocr.limitations))
    wrong = copy.deepcopy(grounding)
    wrong[0]['claims'][0]['brief_field'] = 'cta'
    review_case('wrong_claim_binding', script, evidence, wrong, 'blocked')
    copied = copy.deepcopy(script)
    copied['lines'][0]['text'] = TRUTH['transcript']
    no_claim = copy.deepcopy(grounding)
    no_claim[0]['claims'] = []
    review_case('literal_copy', copied, evidence, no_claim, 'blocked')
    for name in ('stale_approval', 'mapping_overflow'):
        changed = copy.deepcopy(script)
        changed['lines'][0]['text'] += '!' if name == 'stale_approval' else 'x'*81
        a = approval if name == 'stale_approval' else approve_review(
            build_review(changed, brief, evidence, grounding), changed, brief, evidence,
            reviewer=REVIEWER, note='Overflow fixture only')
        try:
            adapt_reviewed_script(changed, brief, evidence, a, project, mapping, asset_root=root)
        except ValueError as exc:
            error = str(exc)
        else:
            error = ''
        expected = 'stale review' if name == 'stale_approval' else 'TEXT_OVERFLOW'
        cases.append(dict(case=name, expected=expected, actual=error,
                          errors=[error] if error else [], matched=expected in error))
    generated = generate_scripts(brief, {'formula': 'hook-explanation-cta'})
    variant = generated['variants'][0]
    short = compress_script(brief, variant, max_duration_s=1)
    storyboard = build_storyboard(short)
    assert short['lines'] == variant['lines'] and short['omitted_source_lines'] == []
    generated_project = copy.deepcopy(project)
    generated_project['duration_seconds'] = 15
    generated_g = {i: {'refs': ['brief:product_name', 'evidence:speech'], 'claims': []}
                   for i in range(len(variant['lines']))}
    generated_a = approve_review(build_review(variant, brief, evidence, generated_g),
        variant, brief, evidence, reviewer=REVIEWER, note='Generator smoke fixture only')
    try:
        adapt_reviewed_script(variant, brief, evidence, generated_a, generated_project,
            {'title': list(range(len(variant['lines'])-1)), 'cta': [len(variant['lines'])-1]}, asset_root=root)
        generator_mapping = 'accepted'
    except ValueError as exc:
        generator_mapping = str(exc)
    save(root, 'generator_smoke.json', dict(mapping_result=generator_mapping,
         generated=generated, short=short, storyboard=storyboard,
         disposition='Manual revision required: author shorter exact lines and review again; no truncation'))
    save(root, 'inputs.json', dict(truth=TRUTH, script=script, brief=brief, evidence=evidence))
    save(root, 'approval.json', approval)
    save(root, 'adapted.json', adapted)
    result = {'reviewer': REVIEWER, 'cases': cases, 'human_watched': False,
              'extraction_measured': False, 'clear_speech_audio_tested': False,
              'generator_smoke': short['status'], 'acceptance': 'technical contracts only'}
    try:
        render = ts.render_project(adapted['project'], str(root/'pilot.mp4'), asset_root=root,
                                   total_timeout_s=60, stage_timeout_s=30)
        save(root, 'render.json', render)
        probe = render['output_probe']
        video = next(s for s in probe['streams'] if s['codec_type'] == 'video')
        assert (video['width'], video['height']) == (1080, 1920)
        assert render['total_frames'] == 30 and render['requires_human_review']
        result.update(render_status=render['status'], output_sha256=sha(root/'pilot.mp4'),
                      width=video['width'], height=video['height'], frames=30)
    except Exception as exc:
        result.update(render_status='failed', render_error=f'{type(exc).__name__}: {exc}')
    result['technical_pass'] = all(c['matched'] for c in cases) and result['render_status'] == 'ready_for_review'
    save(root, 'pilot.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output = args.output or Path(tempfile.mkdtemp(prefix='voidmix-grounded-pilot-'))
    outcome = run(output)
    print(json.dumps(dict(output=str(output), **outcome), indent=2))
    sys.exit(0 if outcome['technical_pass'] else 1)
