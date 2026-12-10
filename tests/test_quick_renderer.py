"""Real production-canvas QT1b checks; all sources generated locally."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import wave

import pytest
from PIL import Image, ImageDraw
from autodub import quick_template as qt, quick_template_media as qm
from autodub import template_studio as ts, template_media as tm
from storyboard_renderer import render_template_plan


def run(args):
    return subprocess.run(args, check=True, capture_output=True, timeout=90).stdout


def fixture(root, profile='product-clean', audio=True, mixed=True):
    im=Image.new('RGB',(360,640),(25,40,70)); d=ImageDraw.Draw(im)
    d.rectangle((35,100,90,400),fill=(240,30,20));d.rectangle((220,180,310,540),fill=(20,240,30))
    for y in range(0,640,40): d.line((0,y,359,y),fill=(80,80,130),width=2)
    im.save(root/'one.png')
    p=dict(schema_version='voxdub.quick-project.v1',revision=0,
           profile=dict(id=profile,version=1,sha256=qt.PROFILE_HASHES[profile]),
           media=['one'],assets={},text={},brand={},edits={'one':{'duration_frames':18}},audio={'mode':'none'})
    def add(key,name,kind):
        data=(root/name).read_bytes();p['assets'][key]=dict(path=name,size=len(data),sha256=hashlib.sha256(data).hexdigest(),kind=kind,
            declaration=dict(source='locally generated',owner='test',license='owned fixture',consent=True,ai_origin=False))
    add('one','one.png','image')
    if mixed:
        run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=size=180x320:rate=30:duration=0.8',
             '-f','lavfi','-i','sine=frequency=1200:duration=0.8','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac',str(root/'clip.mp4')])
        add('clip','clip.mp4','video');p['media'].append('clip');p['edits']['clip']={'duration_frames':18,'fit':'cover','focal_x':.2}
    if audio:
        with wave.open(str(root/'voice.wav'),'wb') as w:
            w.setparams((1,2,48000,0,'NONE','uncompressed'))
            w.writeframes(b''.join(struct.pack('<h',int(8000*math.sin(2*math.pi*440*i/48000))) for i in range(12000)))
        add('voice','voice.wav','voice');p['audio']={'mode':'wav','asset':'voice'}
    return p


def compile(p,root):
    return qt.compile_quick_project(p,asset_root=root,media_evidence=qm.inspect_quick_assets(p,asset_root=root))


def render(p,root,name='out.mp4'):
    plan=compile(p,root)
    return render_template_plan(plan,str(root/name),asset_root=str(root),quick_project=p)


def frames(path):
    data=run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-vf','scale=270:480','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'])
    size=270*480*3
    return [Image.frombytes('RGB',(270,480),data[i:i+size]) for i in range(0,len(data),size)]


def centroid(im):
    pts=[(x,y) for y in range(20,115) for x in range(0,95) if (lambda c:c[0]>130 and c[0]>c[1]*2)(im.getpixel((x,y)))]
    assert pts
    return sum(x for x,y in pts)/len(pts)


@pytest.mark.parametrize('profile',list(qt.PROFILE_HASHES))
def test_real_profiles_mixed_wav(tmp_path,profile):
    p=fixture(tmp_path,profile);p['text']={'headline':'Tiếng Việt','cta':'Hôm nay'}
    result=render(p,tmp_path)
    assert result['status']=='ready_for_review' and result['requires_human_review']
    assert result['total_frames']==36
    path=tmp_path/'out.mp4'
    assert result['output_sha256']==hashlib.sha256(path.read_bytes()).hexdigest()
    f=frames(path);assert len(f)==36
    assert abs(centroid(f[8])-centroid(f[15]))>.3
    if profile == 'announcement-story':
        assert max(f[0].getextrema()[c][1] for c in range(3)) < 8
        assert sum(sum(pixel) for pixel in f[-1].getdata()) < sum(sum(pixel) for pixel in f[-8].getdata()) * .25
    # Incoming test pattern occupies this region at transition end; before it is plain blue.
    def colored(im):
        return sum(1 for y in range(200,280) for x in range(110,155)
                   if max(im.getpixel((x,y)))-min(im.getpixel((x,y)))>100)
    assert colored(f[23])>colored(f[16])+100
    # Inspect the middle of the four-frame overlap, not just the resulting cut.
    def red(im):
        return sum(1 for y in range(40,100) for x in range(25,65)
                   if (lambda c:c[0]>130 and c[0]>c[1]*2)(im.getpixel((x,y))))
    if profile == 'service-rhythm':
        assert red(f[19]) < red(f[18]) * .3  # stripe translated out of its original region
    else:
        assert red(f[19]) > red(f[18]) * .5  # dissolve retains the outgoing region
        assert colored(f[20]) > colored(f[18])+100
    pcm=run(['ffmpeg','-v','error','-i',str(path),'-map','0:a:0','-f','s16le','-ac','1','-ar','48000','-'])
    values=struct.unpack('<'+'h'*(len(pcm)//2),pcm)
    assert math.sqrt(sum(x*x for x in values[2000:10000])/8000)>3000
    assert max(abs(x) for x in values)<32000
    assert math.sqrt(sum(x*x for x in values[30000:40000])/10000)<10
    # Frequency-selective correlation proves the intended source, not just nonzero noise.
    tone=values[2000:10000]
    power=lambda hz: abs(sum(x*complex(math.cos(2*math.pi*hz*i/48000),math.sin(2*math.pi*hz*i/48000)) for i,x in enumerate(tone)))
    assert power(440)>power(1200)*20
    record=tmp_path/'evidence';record.mkdir(parents=True,exist_ok=True)
    (record/(profile+'-evidence.json')).write_text(json.dumps(result,indent=2))


@pytest.mark.parametrize('count',[1,8])
def test_no_audio_odd_and_eight(tmp_path,count):
    p=fixture(tmp_path,audio=False,mixed=False)
    p['media']=['one']+[f'm{i}' for i in range(1,count)]
    for key in p['media']:
        p['assets'][key]=copy.deepcopy(p['assets']['one']);p['edits'][key]={'duration_frames':5}
    result=render(p,tmp_path)
    assert result['total_frames']==count*5
    assert len(frames(tmp_path/'out.mp4'))==count*5
    assert not [s for s in result['output_probe']['streams'] if s['codec_type']=='audio']


def test_forged_and_missing_project(tmp_path):
    p=fixture(tmp_path,audio=False);plan=compile(p,tmp_path)
    with pytest.raises(tm.TemplateMediaError,match='requires quick_project'):
        render_template_plan(plan,str(tmp_path/'out.mp4'),asset_root=str(tmp_path))
    e=qm.inspect_quick_assets(p,asset_root=tmp_path);e['assets']['clip']['usable_frames_30']=999
    forged=qt.compile_quick_project(p,asset_root=tmp_path,media_evidence=e)
    with pytest.raises(ts.TemplateStudioError):
        render_template_plan(forged,str(tmp_path/'out.mp4'),asset_root=str(tmp_path),quick_project=p)
    assert not (tmp_path/'out.mp4').exists()


@pytest.mark.parametrize('mode',['tamper','symlink','hardlink','input','output-hardlink','parent-symlink','budget','disk','plan'])
def test_fail_closed(tmp_path,mode,monkeypatch):
    p=fixture(tmp_path,audio=False,mixed=False);plan=compile(p,tmp_path);out=tmp_path/'out.mp4';kwargs={}
    out.write_bytes(b'keep previous output')
    if mode=='tamper':(tmp_path/'one.png').write_bytes(b'tampered')
    if mode=='symlink':
        (tmp_path/'alias.png').symlink_to(tmp_path/'one.png');p['assets']['one']['path']='alias.png'
    if mode=='hardlink':os.link(tmp_path/'one.png',tmp_path/'alias.png')
    if mode=='input':out=tmp_path/'one.png'
    if mode=='output-hardlink':os.link(out,tmp_path/'alias.mp4')
    if mode=='parent-symlink':
        (tmp_path/'link').symlink_to(tmp_path,target_is_directory=True);out=tmp_path/'link/out.mp4'
    if mode=='budget':kwargs['total_timeout_s']=1e-9
    if mode=='disk':monkeypatch.setattr(shutil_module(),'disk_usage',lambda _:type('D',(),{'free':0})())
    if mode=='plan':plan['scenes'][0]['motion']['zoom']=1
    with pytest.raises((tm.TemplateMediaError,ts.TemplateStudioError)):
        render_template_plan(plan,str(out),asset_root=str(tmp_path),quick_project=p,**kwargs)
    assert (tmp_path/'out.mp4').read_bytes()==b'keep previous output'
    assert not list(tmp_path.glob('.quick-render-*'))


def shutil_module():
    import shutil
    return shutil


def test_exact_wav_and_single_frame_vfr_cut(tmp_path):
    p=fixture(tmp_path,audio=True,mixed=True)
    # Exact audio at 36 frames, preserving the real tone and sample count.
    with wave.open(str(tmp_path/'voice.wav'),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','uncompressed'))
        w.writeframes(b''.join(struct.pack('<h',int(7000*math.sin(2*math.pi*330*i/48000))) for i in range(57600)))
    a=p['assets']['voice'];raw=(tmp_path/'voice.wav').read_bytes();a.update(size=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    assert compile(p,tmp_path)['audio']['pad_silence'] is False
    assert render(p,tmp_path)['total_frames']==36
    # VFR source with no outgoing handles must cut, never freeze or loop.
    run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=size=180x320:rate=30:duration=0.4',
         '-vf',"select=not(eq(n\\,3)+eq(n\\,7))",'-fps_mode','vfr','-c:v','libx264','-threads','1',str(tmp_path/'vfr.mp4')])
    raw=(tmp_path/'vfr.mp4').read_bytes();p['assets']['clip'].update(path='vfr.mp4',size=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    p['assets'].pop('voice');p['audio']={'mode':'none'};p['media']=['clip','one']
    p['edits']={'clip':{'duration_frames':12},'one':{'duration_frames':1,'fit':'cover','focal_x':1,'focal_y':0}}
    plan=compile(p,tmp_path);assert plan['scenes'][0]['overlap_out_frames']==0
    assert render(p,tmp_path,'cut.mp4')['total_frames']==13
    p['media']=['one'];p['assets'].pop('clip');p['edits'].pop('clip')
    assert render(p,tmp_path,'single.mp4')['total_frames']==1


def test_real_too_long_rejected_and_output_race(tmp_path,monkeypatch):
    p=fixture(tmp_path,audio=True,mixed=False);p['edits']['one']['duration_frames']=1
    e=qm.inspect_quick_assets(p,asset_root=tmp_path);e['assets']['voice']['audio_samples']=1
    plan=qt.compile_quick_project(p,asset_root=tmp_path,media_evidence=e)
    with pytest.raises(ts.TemplateStudioError):
        render_template_plan(plan,str(tmp_path/'out.mp4'),asset_root=str(tmp_path),quick_project=p)
    assert not (tmp_path/'out.mp4').exists()
    p['assets'].pop('voice');p['audio']={'mode':'none'};p['edits']['one']['duration_frames']=5
    original=tm.Budget.run
    def race(self,args,cwd=None):
        data=original(self,args,cwd)
        if 'result.mp4' in args:
            (tmp_path/'out.mp4').write_bytes(b'concurrent writer')
        return data
    monkeypatch.setattr(tm.Budget,'run',race)
    with pytest.raises(tm.TemplateMediaError,match='Output changed'):
        render(p,tmp_path)
    assert (tmp_path/'out.mp4').read_bytes()==b'concurrent writer'


@pytest.mark.parametrize('profile', list(qt.PROFILE_HASHES))
def test_global_text_fixed_through_motion_and_joins(tmp_path, profile):
    """Track actual decoded ink, including the middle of the outgoing overlap.

    Dark sources leave white project ink uniquely identifiable; comparison over
    the whole canvas detects translated/doubled ghosts, not only the expected box.
    """
    import numpy as np
    p = fixture(tmp_path, profile, audio=False, mixed=False)
    im = Image.new('RGB', (360, 640), (20, 30, 45))
    ImageDraw.Draw(im).rectangle((130, 250, 200, 390), fill=(180, 35, 20))
    im.save(tmp_path/'one.png')
    raw = (tmp_path/'one.png').read_bytes()
    p['assets']['one'].update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    p['assets']['two'] = copy.deepcopy(p['assets']['one'])
    p['media'].append('two'); p['edits']['two'] = {'duration_frames':18}
    p['text'] = {'headline':'Tiếng Việt: dưỡng ẩm mỗi ngày',
                 'cta':'Hẹn gặp bạn — chăm sóc làn da'}
    render(p, tmp_path)
    decoded = frames(tmp_path/'out.mp4')
    masks = [(np.asarray(f).min(axis=2)>180) for f in decoded]
    ref = masks[12]
    assert ref.sum() > 100
    ys, xs = np.where(ref)
    assert xs.min() >= 21 and xs.max() <= 248
    assert ys.min() >= 38 and ys.max() <= 442
    for n in (8, 15, 18, 19, 20, 21, 23, 26):
        mask = masks[n]
        # A second displaced title or a faded transition title loses this match.
        assert (mask & ref).sum() / (mask | ref).sum() > .96, n
    assert masks[0].sum() == 0
    assert masks[-1].sum() < ref.sum() * .1
    if profile == 'announcement-story':
        # At half of the eight-frame opening fade, both fully opaque ink and
        # the dark background must be half of the held composite. Fading the
        # background first and alpha-fading text separately brightens its ink.
        held = np.asarray(decoded[12]).astype(float)
        opening = np.asarray(decoded[4]).astype(float)
        # Reuse the decoded ink mask: downsampling thin outlined glyphs blends
        # white with the dark source, so >240 selects only two pixels here.
        # >180 remains exclusive to title ink in this deliberately dark fixture.
        ink = ref
        assert ink.sum() > 100
        assert np.median(np.abs(opening[ink] - held[ink] / 2)) < 3.5
    # Blank text really produces no ink through the exact same visual joins.
    p['text'] = {'headline':'  ', 'cta':None}
    render(p, tmp_path, 'blank.mp4')
    assert all((np.asarray(f).min(axis=2)>180).sum() == 0
               for f in frames(tmp_path/'blank.mp4'))


def test_vietnamese_raster_ink_bounds(tmp_path):
    import numpy as np
    from autodub.quick_template_renderer import _title
    font, _ = tm.font_evidence()
    path = tmp_path/'title.png'
    _title({'headline':'Ắ Ằ Ẳ Ẵ Ặ — Tiếng Việt đầy đủ',
            'cta':'Dưỡng ẩm, nhẹ nhàng mỗi ngày. Hẹn gặp bạn!'}, font, path)
    alpha = np.asarray(Image.open(path))[:, :, 3]
    y, x = np.where(alpha)
    assert x.min() >= 88 and x.max() < 992
    assert y.min() >= 154 and y.max() < 1766


def _contrast_samples(overlay, width):
    """Masks identify high-coverage ink and interior plate, not literal white.

    Derive from the independently rasterized title at playback scale; erode plate
    to exclude rounded edges and glyph antialiasing. Never select by video color.
    """
    import numpy as np
    from PIL import ImageFilter
    rgba = np.asarray(overlay.resize((width, round(1920*width/1080)), Image.Resampling.LANCZOS))
    ink = (rgba[:, :, :3].min(axis=2) > 215) & (rgba[:, :, 3] > 250)
    plate = (rgba[:, :, :3].max(axis=2) < 50) & (rgba[:, :, 3] >= 235)
    plate = np.asarray(Image.fromarray(plate.astype('uint8')*255).filter(ImageFilter.MinFilter(5))) > 0
    assert ink.sum() > 30 and plate.sum() > 200
    return ink, plate


def _local_contrast(image, ink, plate):
    import numpy as np
    rgb = np.asarray(image).astype(float)/255
    linear = np.where(rgb <= .04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    luma = linear @ np.array([.2126, .7152, .0722])
    return (np.percentile(luma[ink], 5)+.05)/(np.percentile(luma[plate], 95)+.05)


@pytest.mark.parametrize('background', ['white', 'cream', 'dark', 'busy'])
def test_local_backplate_decoded_contrast(tmp_path, background):
    import numpy as np
    from autodub.quick_template_renderer import _title
    p = fixture(tmp_path, audio=False, mixed=False)
    im = Image.new('RGB', (360,640), {'white':'white','cream':'#fff5df','dark':'#182030','busy':'#182030'}[background])
    if background == 'busy':
        d = ImageDraw.Draw(im)
        for y in range(0,640,12):
            for x in range(0,360,12):
                d.rectangle((x,y,x+11,y+11), fill='white' if (x+y)//12%2 else '#101820')
    im.save(tmp_path/'one.png'); raw=(tmp_path/'one.png').read_bytes()
    p['assets']['one'].update(size=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    p['text']={'headline':'Một chút dịu dàng', 'cta':'Chăm sóc mình mỗi ngày'}
    font,_=tm.font_evidence(); _title(p['text'],font,tmp_path/'overlay.png')
    overlay=Image.open(tmp_path/'overlay.png')
    render(p,tmp_path)
    decoded=frames(tmp_path/'out.mp4')
    ink,plate=_contrast_samples(overlay,270)
    for n in (8,9):  # held frames only; the 18-frame fixture closes at frame 10
        for block, lo, hi in [('headline',0,240), ('cta',240,480)]:
            region = np.zeros(ink.shape, dtype=bool); region[lo:hi,:] = True
            ratio = _local_contrast(decoded[n], ink & region, plate & region)
            assert ratio >= 4.5, (background,n,block,ratio)
    # The measurement must reject the former white-on-pale treatment.
    assert _local_contrast(Image.new('RGB',(270,480),'white'),ink,plate) < 4.5
    blank=tmp_path/'blank-title.png';_title({'headline':'  ','cta':None},font,blank)
    assert np.asarray(Image.open(blank))[:,:,3].sum() == 0


def test_contain_full_edges_every_forward_and_reverse_phase(tmp_path):
    """Both complete motion phases must retain subjects on the source edges."""
    import numpy as np
    p = fixture(tmp_path, audio=False, mixed=False)
    im = Image.new('RGB', (90,160), (25,40,70))
    draw = ImageDraw.Draw(im)
    draw.rectangle((0,40,3,119), fill=(240,15,15))
    draw.rectangle((86,40,89,119), fill=(15,240,15))
    im.save(tmp_path/'one.png')
    raw = (tmp_path/'one.png').read_bytes()
    p['assets']['one'].update(size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    p['assets']['two'] = copy.deepcopy(p['assets']['one'])
    p['media'].append('two')
    p['edits'] = {key: {'duration_frames':3} for key in p['media']}
    plan = compile(p, tmp_path)
    assert [s['motion']['direction'] for s in plan['scenes']] == ['forward','reverse']
    assert plan['scenes'][0]['overlap_out_frames'] == 0
    render(p, tmp_path)
    decoded = frames(tmp_path/'out.mp4')
    assert len(decoded) == 6
    for index, frame in enumerate(decoded):
        a = np.asarray(frame).astype(int)
        for channel in (0,1):
            other = 1-channel
            mask = (a[:,:,channel]>130) & (a[:,:,channel]>a[:,:,other]*2)
            y,x = np.where(mask)
            assert len(x)>600, index
            assert x.max()-x.min()+1 >= 9, index


@pytest.mark.parametrize('rotation,expected', [(0,2), (90,.5)])
def test_sar_with_autorotation_display_marker(tmp_path, rotation, expected):
    import numpy as np
    p = fixture(tmp_path, audio=False, mixed=False)
    im = Image.new('RGB',(320,240),(25,40,70))
    ImageDraw.Draw(im).rectangle((80,80,119,119),fill=(240,15,15))
    im.save(tmp_path/'marker.png')
    run(['ffmpeg','-v','error','-y','-threads','1','-loop','1','-i',str(tmp_path/'marker.png'),
         '-vf','setsar=2','-t','0.2','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',str(tmp_path/'base.mp4')])
    name = 'base.mp4'
    if rotation:
        name = 'rotated.mp4'
        run(['ffmpeg','-v','error','-y','-display_rotation',str(rotation),'-i',str(tmp_path/'base.mp4'),
             '-c','copy',str(tmp_path/name)])
    raw = (tmp_path/name).read_bytes()
    p['assets'] = {'one': dict(p['assets']['one'],path=name,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),kind='video')}
    p['edits'] = {}
    result = render(p,tmp_path)
    a = np.asarray(frames(tmp_path/'out.mp4')[2]).astype(int)
    y,x = np.where((a[:,:,0]>130) & (a[:,:,0]>a[:,:,1]*2))
    assert (x.max()-x.min()+1)/(y.max()-y.min()+1) == pytest.approx(expected,abs=.12)
    assert result['output_probe']['streams'][0]['sample_aspect_ratio'] == '1:1'


@pytest.mark.parametrize('bad_peak', [1.0, 1.2, float('nan')])
def test_postencode_float_guard_preserves_existing_output(tmp_path, monkeypatch, bad_peak):
    """Exercise real float validation on injected decoder bytes before publish."""
    p = fixture(tmp_path, mixed=False)
    output = tmp_path/'out.mp4'
    output.write_bytes(b'existing reviewed output')
    original = tm.Budget.run
    def corrupt(self, args, cwd=None):
        data = original(self, args, cwd)
        if '-f' in args and args[-2] == 'f32le' and Path(args[-1]).name == 'encoded.f32':
            Path(args[-1]).write_bytes(struct.pack('<f', bad_peak))
        return data
    monkeypatch.setattr(tm.Budget, 'run', corrupt)
    with pytest.raises(tm.TemplateMediaError, match='float peak|Nonfinite'):
        render(p,tmp_path)
    assert output.read_bytes() == b'existing reviewed output'
    assert not list(tmp_path.glob('.quick-render-*'))
