"""Bounded engineering fixtures, never customer-media or human UAT acceptance.

Run directly or through tests/test_quick_media_matrix.py. Evidence is retained.
No downloads, providers, installs, or source mutation. Encoder/filter threads = 1.
"""
from __future__ import annotations
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import wave
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from autodub import quick_template as qt, quick_template_media as qm
from autodub import template_studio as ts
from storyboard_renderer import render_template_plan

ROOT = Path('/tmp/voidmix-quick-work/media-matrix')


def run(args):
    return subprocess.run([str(a) for a in args], check=True, capture_output=True, timeout=90).stdout


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False))


def asset(root, name, kind):
    raw = (root/name).read_bytes()
    return dict(path=name, size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), kind=kind,
                declaration=dict(source='locally generated synthetic engineering fixture',
                                 owner='fixture generator', license='test owned', consent=True, ai_origin=False))


def project(root, names, profile='product-clean', edits=None, audio=None):
    return dict(schema_version='voxdub.quick-project.v1', revision=0,
                profile=dict(id=profile, version=1, sha256=qt.PROFILE_HASHES[profile]),
                media=list(names), assets={k:asset(root, name, kind) for k,(name,kind) in names.items()},
                text={}, brand={}, edits=edits or {}, audio=audio or {'mode':'none'})


def decode(path):
    raw = run(['ffmpeg','-v','error','-threads','1','-i',path,'-vf','scale=270:480',
               '-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'])
    return np.frombuffer(raw, np.uint8).reshape(-1,480,270,3)


def bounds(frame, color='red'):
    f = frame.astype(int)
    if color == 'red': mask=(f[:,:,0]>100)&(f[:,:,0]>2*f[:,:,1])&(f[:,:,0]>2*f[:,:,2])
    else: mask=(f[:,:,1]>100)&(f[:,:,1]>2*f[:,:,0])&(f[:,:,1]>2*f[:,:,2])
    y,x=np.where(mask)
    return None if not len(x) else [int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1),int(len(x))]


def render(root, p):
    evidence=qm.inspect_quick_assets(p,asset_root=root)
    plan=qt.compile_quick_project(p,asset_root=root,media_evidence=evidence)
    dump(root/'project.json',p);dump(root/'inspection.json',evidence);dump(root/'plan.json',plan)
    result=render_template_plan(plan,str(root/'output.mp4'),asset_root=str(root),quick_project=p,
                                total_timeout_s=90,stage_timeout_s=60)
    dump(root/'receipt.json',result)
    frames=decode(root/'output.mp4')
    for i in sorted({0,8,len(frames)//2,len(frames)-9,len(frames)-1}):
        if 0<=i<len(frames): Image.fromarray(frames[i]).save(root/f'frame-{i:03d}.png')
    return plan,result,frames


def build_matrix(root=ROOT, only=None):
    os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
    root.mkdir(parents=True,exist_ok=True)
    records=[]
    started=time.monotonic()
    def case(name, fn):
        if only is not None and name not in only: return
        directory=root/name;directory.mkdir(exist_ok=True)
        try: row=fn(directory);row.update(name=name)
        except Exception as exc: row=dict(name=name,error=f'{type(exc).__name__}: {exc}',checks={'execution':False})
        row['checks']={key:bool(value) for key,value in row['checks'].items()}
        records.append(row);dump(root/'measurements.json',records)
        print(name, json.dumps(row.get('checks')), flush=True)
    def image_case(d,size,profile,fit='contain',focal=.5):
        w,h=size
        image=Image.new('RGB',size,(28,43,65));draw=ImageDraw.Draw(image)
        # Deliberately asymmetric edge subjects, with known source coordinates.
        rw=max(2,round(w*.02));gh=max(2,round(h*.18))
        draw.rectangle((0,int(h*.38),rw-1,int(h*.62)),fill=(245,20,15))
        draw.rectangle((w-rw,int(h*.68),w-1,int(h*.68)+gh),fill=(15,240,20))
        image.save(d/'edge.png')
        edit=dict(duration_frames=30,fit=fit)
        if fit=='cover': edit.update(focal_x=focal,focal_y=.5)
        p=project(d,{'one':('edge.png','image')},profile,{'one':edit})
        plan,result,frames=render(d,p)
        samples={str(i):{c:bounds(frames[i],c) for c in ('red','green')} for i in (8,15,21)}
        checks={'exact_frames':len(frames)==30,'muted':not any(s['codec_type']=='audio' for s in result['output_probe']['streams'])}
        if fit=='contain':
            # Contain explicitly promises ALL source pixels; tolerance allows resampling,
            # not disappearance of an entire 2%-wide edge subject during 6% zoom.
            expected_width=rw*min(270/w,480/h)
            checks['contain_retains_edge_subjects']=all(
                samples[str(i)][c] is not None and samples[str(i)][c][2]-samples[str(i)][c][0]>=max(1,expected_width*.8-1)
                for i in (8,15,21) for c in ('red','green'))
        else:
            from autodub_gui.quick_template_panel import crop_window
            rect=crop_window(w,h,fit,focal,.5)
            # Left focal cover retains left stripe in static geometry; at zoom frame 0
            # product-clean starts at unity (motion direction is captured in plan).
            checks['cover_static_matches_preview']=bounds(frames[0]) is not None and abs(bounds(frames[0])[0])<=2
            samples['native_crop_window']=[rect.x(),rect.y(),rect.width(),rect.height()]
        return dict(checks=checks,source_size=size,source_markers={'red':[0,int(h*.38),rw,int(h*.62)+1],
                    'green':[w-rw,int(h*.68),w,int(h*.68)+gh+1]},samples=samples,plan_hash=result['plan_sha256'])
    for name,size,profile in [('landscape-contain',(640,360),'product-clean'),
                              ('portrait-lowres-contain',(90,160),'service-rhythm'),
                              ('extreme-contain',(960,96),'announcement-story')]:
        case(name,lambda d,s=size,p=profile:image_case(d,s,p))
    case('cover-left',lambda d:image_case(d,(640,360),'product-clean','cover',0))

    def video_case(d,variant):
        for i in range(30):
            im=Image.new('RGB',(320,240),(28,43,65))
            draw=ImageDraw.Draw(im);draw.rectangle((80,80,119,119),fill=(240,15,15))
            draw.rectangle((140+i*4,150,155+i*4,170),fill=(15,240,20))
            im.save(d/f'source-{i:03d}.png')
        vf='setsar=2' if variant=='sar' else 'setsar=1'
        if variant=='vfr': vf+=",select=not(eq(n\\,3)+eq(n\\,7))"
        # Moving green bar distinguishes source frames from loop/freeze; source audio
        # must be absent from default-muted result.
        vf+=",drawbox=x=200:y=140:w=35:h=35:color=green:t=fill,drawbox=x=10:y=10:w=20:h=20:color=white:t=fill"
        run(['ffmpeg','-v','error','-y','-framerate','30','-i',d/'source-%03d.png',
             '-f','lavfi','-i','sine=frequency=1200:duration=1','-vf',vf,'-t','1','-fps_mode','vfr',
             '-c:v','libx264','-threads','1','-c:a','aac','-pix_fmt','yuv420p',d/'base.mp4'])
        name='base.mp4'
        if variant=='rotation':
            run(['ffmpeg','-v','error','-y','-display_rotation','90','-i',d/name,'-c','copy',d/'rotated.mp4']);name='rotated.mp4'
        p=project(d,{'one':(name,'video')}) # automatic duration must use available frames
        evidence=qm.inspect_quick_assets(p,asset_root=d)
        plan,result,frames=render(d,p)
        box=bounds(frames[15]);ratio=(box[2]-box[0])/(box[3]-box[1])
        checks={'short_auto_exact':len(frames)==evidence['assets']['one']['usable_frames_30']==30,
                'muted':not any(s['codec_type']=='audio' for s in result['output_probe']['streams'])}
        if variant=='sar':checks['display_aspect_preserved']=abs(ratio-2)<.12
        if variant=='rotation':
            metadata=evidence['assets']['one']['probe']['streams'][0].get('side_data_list',[])
            checks['rotation_fixture_metadata']=any(s.get('rotation')==90 for s in metadata)
            checks['rotation_applied']=box[0]<135 and box[1]>240
        # Compare output to real source CFR decode, allowing lossy encode noise.
        # Normalize DISPLAY geometry after FFmpeg autorotation, not coded pixel
        # dimensions: the old reference discarded SAR and contradicted the
        # display_aspect_preserved assertion for the same SAR=2 fixture.
        expected=run(['ffmpeg','-v','error','-threads','1','-i',d/name,'-vf',
                      "fps=30,scale=w='trunc(min(270,480*dar)/2)*2':h='trunc(min(480,270/dar)/2)*2',setsar=1,pad=270:480:(ow-iw)/2:(oh-ih)/2:color=0x171923",
                      '-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'])
        reference=np.frombuffer(expected,np.uint8).reshape(-1,480,270,3)
        checks['source_frame_sequence']=len(reference)==len(frames) and float(np.abs(reference.astype(float)-frames.astype(float)).mean())<5
        centers=[bounds(f,'green') for f in frames]
        axis=1 if variant=='rotation' else 0
        positions=[None if b is None else (b[axis]+b[axis+2])/2 for b in centers]
        ref_positions=[bounds(f,'green') for f in reference]
        checks['no_unexpected_frozen_tail']=all(a is not None and b is not None and abs(a-b)<=2 for a,b in zip(positions,[None if b is None else (b[axis]+b[axis+2])/2 for b in ref_positions]))
        if variant!='vfr': checks['motion_reaches_tail']=positions[-1]!=positions[-2]
        return dict(checks=checks,red_box=box,red_display_ratio=ratio,source_probe=evidence['assets']['one']['probe'],frame_count=len(frames),marker_positions=positions)
    for variant in ('sar','rotation','vfr'):case('video-'+variant,lambda d,v=variant:video_case(d,v))

    def audio_case(d,amp,samples):
        Image.new('RGB',(180,320),(40,60,90)).save(d/'one.png')
        t=np.arange(samples)/48000
        # Abrupt start plus two frequencies reveals onset, tail, and content fidelity.
        values=np.rint(amp*np.sin(2*np.pi*440*t)).astype('<i2')
        with wave.open(str(d/'tone.wav'),'wb') as wav:
            wav.setparams((1,2,48000,0,'NONE','uncompressed'));wav.writeframes(values.tobytes())
        p=project(d,{'one':('one.png','image'),'two':('one.png','image')},edits={'one':{'duration_frames':15},'two':{'duration_frames':15}})
        p['assets']['voice']=asset(d,'tone.wav','voice');p['audio']={'mode':'wav','asset':'voice'}
        if samples>48000:
            try: qt.compile_quick_project(p,asset_root=d,media_evidence=qm.inspect_quick_assets(p,asset_root=d))
            except ts.TemplateStudioError as exc:return dict(checks={'long_wav_rejected':True},message=str(exc))
            return dict(checks={'long_wav_rejected':False})
        plan,result,frames=render(d,p)
        raw=run(['ffmpeg','-v','error','-threads','1','-i',d/'output.mp4','-map','0:a:0','-ac','1','-ar','48000','-f','f32le','-'])
        a=np.frombuffer(raw,'<f4');a.tofile(d/'decoded-audio.f32')
        active=a[2000:min(samples-1000,10000)];rms=float(np.sqrt(np.mean(active**2)));peak=float(np.max(np.abs(a)))
        onset=np.where(np.abs(a)>max(.00001,amp/32768*.05))[0]
        expected=values[2000:2000+len(active)].astype(float)/32768
        corr=float(np.corrcoef(active,expected)[0,1])
        tail=float(np.sqrt(np.mean(a[samples+2400:48000]**2))) if samples<45000 else None
        checks={'exact_frames':len(frames)==30,'audible_finite':bool(np.isfinite(a).all()) and rms>amp/32768*.3,
                'no_clipping':peak<1,'source_correlation':corr>.97,'onset_within_frame':bool(len(onset)) and int(onset[0])<=1600,
                'pad_tail':tail is None or tail<.001}
        return dict(checks=checks,rms=rms,peak=peak,clipped_samples=int((np.abs(a)>=1).sum()),correlation=corr,
                    onset_sample=int(onset[0]) if len(onset) else None,tail_rms=tail,audio_samples=len(a),plan_audio=plan['audio'])
    for name,amp,samples in [('quiet-short',300,12000),('loud-exact',32000,48000),('nearclip-short',32760,12000),('too-long',8000,49600)]:
        case('audio-'+name,lambda d,a=amp,s=samples:audio_case(d,a,s))
    def lifecycle_case(d):
        # Export is deliberately no-clobber; each invocation owns a fresh destination.
        d=d/str(time.time_ns());d.mkdir()
        from autodub.quick_template_project import QuickTemplateProject as Draft
        Image.new('RGB',(180,320),(40,60,90)).save(d/'one.png')
        p=project(d,{'one':('one.png','image')},edits={'one':{'duration_frames':30}})
        p['text']={'headline':'Tiếng Việt: dưỡng ẩm mỗi ngày','cta':'Hẹn gặp lại'}
        draft=Draft.create(p,asset_root=d)
        try:
            receipt=draft.render();draft.mark_reviewed();draft.export(d/'reviewed.mp4')
            output=decode(d/'reviewed.mp4');Image.fromarray(output[15]).save(d/'text-frame-015.png')
            mask=output[15].min(axis=2)>180;y,x=np.where(mask)
            checks={'reviewed_exact_hash':hashlib.sha256((d/'reviewed.mp4').read_bytes()).hexdigest()==receipt['output']['sha256'],
                    'actual_ink_safe':len(x)>100 and x.min()>=22 and x.max()<=248 and y.min()>=38 and y.max()<=442}
            changed=draft.project;changed['edits']['one']['fit']='cover';changed['edits']['one']['focal_x']=0;draft.edit(changed)
            checks['edit_clears_receipt']=draft.receipt is None
            try:draft.export(d/'stale.mp4');checks['stale_export_blocked']=False
            except ValueError:checks['stale_export_blocked']=True
            saved=draft.save_as(d/'saved');reopened=Draft.load(saved)
            try:checks['reopen_preserves_crop_without_review']=reopened.project['edits']==draft.project['edits'] and reopened.receipt is None
            finally:reopened.cleanup()
            return dict(checks=checks,ink_bounds=[int(x.min()),int(y.min()),int(x.max()),int(y.max())],receipt=receipt)
        finally:draft.cleanup()
    case('readability-review-stale',lifecycle_case)
    manifest={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and p.name!='hashes.json'}
    dump(root/'hashes.json',manifest)
    dump(root/'summary.json',dict(elapsed_seconds=time.monotonic()-started,engineering_synthetic_only=True,records=records))
    return records


if __name__=='__main__':
    rows=build_matrix()
    sys.exit(int(any(not all(r['checks'].values()) for r in rows)))
