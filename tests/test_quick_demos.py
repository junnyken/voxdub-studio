"""QT2 lightweight artifact checks; actual regeneration is opt-in, never implicit."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('quick_demos',ROOT/'scripts/render_quick_template_demos.py')
demos=importlib.util.module_from_spec(spec);spec.loader.exec_module(demos)
CANDIDATES=ROOT/'templates/quick/demos/candidates'


@pytest.mark.parametrize('profile',demos.PROFILES)
def test_candidate_manifest_hashes_and_provenance(profile):
    directory=CANDIDATES/profile
    m=json.loads((directory/'manifest.json').read_text())
    p=demos.validate_manifest(m,directory)
    assert m['status']=='demo_ready'
    assert {a['kind'] for a in p['assets'].values()}=={'image','video','voice'}
    assert set(m['files'])=={'sources/scene0.png','sources/scene2.png','sources/moving.mp4','sources/motif.wav','project.json','rights.json','plan.json','candidate.mp4','thumbnail.png'}
    assert m['render']['requires_human_review'] is True
    assert m['render']['font']['sha256']
    assert m['tool_versions']['ffmpeg'] and m['tool_versions']['ffprobe']
    assert all(len(h)==64 for h in m['code_hashes'].values())
    assert set(m['tool_hashes'])=={'ffmpeg','ffprobe'}
    assert all(len(h)==64 for h in m['tool_hashes'].values())
    assert m['motion_checks']['clip_marker_moves_right'] is True
    samples=m['motion_checks']['samples']
    assert [s['frame'] for s in samples]==[0,8,36,60,71,78,84,108,132,143,150,180,207,215]
    by_frame={s['frame']:s for s in samples}
    assert len({s['sha256'] for s in samples})==len(samples)
    assert by_frame[8]['marker_x']-by_frame[60]['marker_x']>1.5  # gentle image zoom
    assert by_frame[84]['marker_x']+15<by_frame[108]['marker_x']<by_frame[132]['marker_x']-15
    if profile=='service-rhythm':
        assert by_frame[78]['marker_x']>100  # outgoing marker slides across canvas
    else:
        assert by_frame[78]['marker_x']<60  # dissolve retains its position
    if profile=='announcement-story':
        assert by_frame[0]['mean_luma']<1
        assert by_frame[215]['mean_luma']<by_frame[207]['mean_luma']*.2
    assert min(by_frame[n]['mean_luma'] for n in (71,78,84,143,150,180,207))>20
    a=m['audio_checks']
    assert min(a['audible_window_rms'])>1000 and a['peak']<32000
    assert a['tail_rms']<10 and min(a['motif_to_1700hz_ratios'])>20
    probe=m['render']['output_probe'];v=[s for s in probe['streams'] if s['codec_type']=='video']
    assert len(v)==1
    assert (v[0]['width'],v[0]['height'],v[0]['codec_name'],v[0]['pix_fmt'],v[0]['avg_frame_rate'],int(v[0]['nb_read_frames']))==(1080,1920,'h264','yuv420p','30/1',216)
    assert sum((directory/name).stat().st_size for name in m['files'])<8*1024*1024


@pytest.mark.parametrize('field,value',[('review_status','approved'),('total_frames',215),('label','Customer result')])
def test_manifest_rejects_false_claims(field,value):
    directory=CANDIDATES/'product-clean';m=json.loads((directory/'manifest.json').read_text())
    m[field]=value
    with pytest.raises(AssertionError):demos.validate_manifest(m,directory)


def test_manifest_rejects_hash_and_path_tamper():
    directory=CANDIDATES/'product-clean';m=json.loads((directory/'manifest.json').read_text())
    for name in ('candidate.mp4','../outside'):
        changed=copy.deepcopy(m);changed['files'][name]='0'*64
        with pytest.raises(AssertionError):demos.validate_manifest(changed,directory)


def test_generate_never_clobbers(tmp_path):
    sentinel=tmp_path/'keep';sentinel.write_bytes(b'original')
    with pytest.raises(FileExistsError):demos.generate(tmp_path)
    assert sentinel.read_bytes()==b'original'


@pytest.mark.skipif(os.environ.get('VOX_QT2_DEEP_VERIFY')!='1',reason='explicit full decode verification only')
def test_actual_deep_verify():
    demos.verify(CANDIDATES,deep=True)


@pytest.mark.skipif(os.environ.get('VOX_QT2_REGENERATE')!='1',reason='explicit regeneration only; full 1080x1920 render')
def test_actual_regeneration(tmp_path):
    destination=tmp_path/'fresh';demos.generate(destination);demos.verify(destination,deep=True)


POLISHED=ROOT/'templates/quick/demos/polished-v2'


@pytest.mark.parametrize('profile',demos.PROFILES)
def test_polished_v2_hashes_provenance_and_runtime_boundary(profile):
    directory=POLISHED/profile
    m=json.loads((directory/'manifest.json').read_text())
    p=demos.validate_polished(m,directory)
    assert m['duration_s']==10.8 and m['thumbnail_frame']==36
    assert m['limits']['ffmpeg_threads']==1 and m['limits']['sequential_profiles']
    assert len(m['font_assets'])==2
    for name,digest in m['font_assets'].items():
        assert demos.sha(ROOT/name)==digest
    assert m['effects']['source'] and 'video' in m['effects']['template']
    assert 'ken-burns' in m['effects']['template']
    assert 'text' not in m['effects']['template']  # editorial type is source ink
    plan=json.loads((directory/'plan.json').read_text())
    assert plan['project_sha256']==demos.ts._hash(p)
    assert [s['start_frame'] for s in plan['scenes']]==[0,108,216]
    assert [s['overlap_out_frames'] for s in plan['scenes']]==[12,12,0]
    assert all(s['text']=={} for s in plan['scenes'])
    v=[s for s in m['render']['output_probe']['streams'] if s['codec_type']=='video'][0]
    assert (v['width'],v['height'],v['codec_name'],v['pix_fmt'],int(v['nb_read_frames']))==(1080,1920,'h264','yuv420p',324)
    assert 300<m['checks']['audio']['rms']<10000
    assert m['checks']['audio']['last_50ms_rms']<100
    assert [x['frame'] for x in m['checks']['frames']]==[0,8,36,96,114,162,210,228,270,315,323]


def test_polished_catalog_relative_hashes_and_pending_review():
    catalog=json.loads((POLISHED/'catalog.json').read_text())
    assert catalog['review_status']=='pending-human-review'
    assert {i['profile']['id'] for i in catalog['items']}==set(demos.PROFILES)
    for item in catalog['items']:
        assert item['profile']['sha256']==demos.qt.PROFILE_HASHES[item['profile']['id']]
        for key in ('video','thumbnail','manifest'):
            assert not Path(item[key]).is_absolute() and '..' not in Path(item[key]).parts
            assert (POLISHED/item[key]).is_file()
        assert demos.sha(POLISHED/item['video'])==item['sha256']


@pytest.mark.parametrize('field,value',[('review_status','approved'),('total_frames',216),('label','Customer result')])
def test_polished_rejects_false_claims(field,value):
    directory=POLISHED/'product-clean';m=json.loads((directory/'manifest.json').read_text())
    m[field]=value
    with pytest.raises(AssertionError):demos.validate_polished(m,directory)


def test_polished_generator_never_replaces_existing_artifacts(tmp_path):
    (tmp_path/'product-clean').mkdir()
    sentinel=tmp_path/'product-clean'/'keep';sentinel.write_bytes(b'original')
    with pytest.raises(FileExistsError):demos.generate_polished(tmp_path)
    assert sentinel.read_bytes()==b'original'


def test_polished_rejects_output_tampering():
    directory=POLISHED/'product-clean';m=json.loads((directory/'manifest.json').read_text())
    m['files']['candidate.mp4']='0'*64
    with pytest.raises(AssertionError):demos.validate_polished(m,directory)
