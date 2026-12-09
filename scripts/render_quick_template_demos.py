#!/usr/bin/env python3
"""Local QT2 candidates. No downloads; generate refuses an existing destination.

verify is hash/contract-only by default; --deep additionally decodes every MP4,
re-extracts its poster and measures AAC waveform. Regeneration is explicit and
must use a fresh --output directory. Human visual/listening acceptance is separate.
"""
from __future__ import annotations
import argparse
from functools import lru_cache
from array import array
import hashlib
import json
import math
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image, ImageDraw, ImageFont
from autodub import quick_template as qt, quick_template_media as qm
from autodub import template_studio as ts, template_media as tm
from storyboard_renderer import render_template_plan

LABEL = 'Demo tự tạo — không phải kết quả khách hàng'
PROFILES = ('product-clean', 'service-rhythm', 'announcement-story')
FRAMES = 216
NOTES = (261.63, 329.63, 392.0, 523.25, 392.0, 329.63)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def run(args):
    return subprocess.run(args, check=True, capture_output=True, timeout=180).stdout


def art(profile, scene, tick=0):
    """Asymmetric original geometric illustrations, not a third-party product."""
    palettes = {'product-clean':('#163b42','#f1c775','#66c9bc'),
                'service-rhythm':('#242b55','#ffa978','#b2afff'),
                'announcement-story':('#452447','#f2be78','#e79fc5')}
    bg, accent, soft = palettes[profile]
    image = Image.new('RGB', (720,1280), bg); d = ImageDraw.Draw(image)
    font = ImageFont.truetype(tm.font_evidence()[0].path, 21)
    big = ImageFont.truetype(font.path, 42)
    for x in range(65,680,72):
        for y in range(295,930,72): d.ellipse((x,y,x+3,y+3), fill=soft)
    d.rounded_rectangle((65,280,650,955), radius=32, fill='#f5efdf')
    d.text((95,312), f'0{scene+1} / '+{'product-clean':'STUDIO OBJECT','service-rhythm':'STUDIO FLOW','announcement-story':'STUDIO OPEN'}[profile], font=font, fill=bg)
    if profile == 'product-clean':
        d.ellipse((170,820,580,900), fill='#d4d4bc')
        x=260+scene*15; d.rounded_rectangle((x,440,x+190,845),radius=55,fill=soft)
        d.rounded_rectangle((x+35,395,x+155,465),radius=12,fill=bg)
        d.rectangle((x+15,570,x+175,720),fill=bg);d.text((x+35,610),'FORM',font=big,fill=accent)
        d.ellipse((100,650,205,755),fill=accent); d.arc((450,400,600,580),10,290,fill=bg,width=12)
    elif profile == 'service-rhythm':
        for j, (x,y) in enumerate(((110,445),(245,590),(380,735))):
            d.rounded_rectangle((x,y,x+205,y+115),radius=18,fill=soft if j != scene else accent)
            d.text((x+18,y+20),('01  IDEA','02  MAKE','03  SHARE')[j],font=font,fill=bg)
        d.line((155,570,290,575,290,720,425,725),fill=bg,width=8)
    else:
        d.polygon(((125,510),(555,410),(590,790),(160,890)),fill=soft)
        d.rounded_rectangle((190,495,535,800),radius=20,fill=bg)
        d.text((220,535),'OPEN',font=big,fill=accent);d.text((220,620),'08 / 12',font=big,fill='#ffffff')
        for x,y in ((120,420),(570,840),(570,365)): d.polygon(((x,y-22),(x+8,y-7),(x+25,y),(x+8,y+7),(x,y+22),(x-8,y+7),(x-25,y)),fill=accent)
    # Moving asymmetric coral marker is intentionally measurable in the local clip.
    x=120+round(430*tick/83)
    d.rounded_rectangle((x,985,x+52,1021),radius=8,fill='#ff614b')
    d.text((66,1080),'TỰ VẼ • HÌNH HỌC • ÂM THANH TỰ TẠO',font=font,fill='#ffffff')
    d.text((66,1130),'Demo tự tạo',font=font,fill='#ffffff')
    d.text((66,1162),'không phải kết quả khách hàng',font=font,fill='#ffffff')
    return image


def make_clip(path, profile):
    args=['ffmpeg','-v','error','-n','-f','rawvideo','-pixel_format','rgb24','-video_size','720x1280','-framerate','30','-i','pipe:0','-an','-c:v','libx264','-threads','1','-filter_threads','1','-preset','veryfast','-crf','23','-pix_fmt','yuv420p',str(path)]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        for frame in range(84): proc.stdin.write(art(profile,1,frame).tobytes())
        proc.stdin.close(); error=proc.stderr.read(); code=proc.wait(timeout=180)
        if code: raise RuntimeError(error.decode())


def make_wav(path, index):
    samples=array('h')
    for i in range(6*48000):
        t=i/48000; phase=t%1; hz=NOTES[(int(t)+index)%len(NOTES)]
        envelope=min(1,phase/.025,(1-phase)/.12)*.24
        samples.append(round(32767*envelope*(math.sin(2*math.pi*hz*t)+.2*math.sin(4*math.pi*hz*t))/1.2))
    if sys.byteorder!='little': samples.byteswap()
    with wave.open(str(path),'wb') as w:
        w.setparams((1,2,48000,0,'NONE','uncompressed'));w.writeframes(samples.tobytes())


def poster(path):
    return run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-vf','select=eq(n\\,36),scale=270:480','-frames:v','1','-threads','1','-f','image2pipe','-vcodec','png','-'])


def audio_stats(path, index):
    raw=run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ac','1','-ar','48000','-threads','1','-f','s16le','-'])
    values=array('h'); values.frombytes(raw)
    if sys.byteorder!='little':values.byteswap()
    rms=lambda seq: math.sqrt(sum(x*x for x in seq)/len(seq))
    windows=[rms(values[int((s+.1)*48000):int((s+.8)*48000)]) for s in range(6)]
    ratios=[]
    for s in range(6):
        seq=values[int((s+.1)*48000):int((s+.3)*48000)];hz=NOTES[(s+index)%6]
        power=lambda f: abs(sum(x*complex(math.cos(2*math.pi*f*i/48000),math.sin(2*math.pi*f*i/48000)) for i,x in enumerate(seq)))
        ratios.append(power(hz)/max(1,power(1700)))
    result=dict(sample_rate=48000,decoded_samples=len(values),audible_window_rms=windows,peak=max(map(abs,values)),tail_rms=rms(values[312000:336000]),motif_to_1700hz_ratios=ratios)
    result['first_audible_sample']=next(i for i,x in enumerate(values) if abs(x)>300)
    result['duration_s']=len(values)/48000
    assert result['first_audible_sample']<1600 and abs(result['duration_s']-7.2)<.05
    assert min(windows)>1000 and result['peak']<32000 and result['tail_rms']<10 and min(ratios)>20
    return result


def motion_stats(path):
    indices=(0,8,36,60,71,78,84,108,132,143,150,180,207,215)
    selection='+'.join('eq(n\\,%d)'%n for n in indices)
    raw=run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-vf','select='+selection+',scale=180:320','-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1','-f','rawvideo','-'])
    size=180*320*3
    assert len(raw)==size*len(indices)
    samples=[]
    for i,n in enumerate(indices):
        pixels=raw[i*size:(i+1)*size];points=[]
        for y in range(238,265):
            for x in range(15,165):
                r,g,b=pixels[(y*180+x)*3:(y*180+x)*3+3]
                if r>180 and g<130 and b<130:points.append((x,y))
        samples.append(dict(frame=n,sha256=hashlib.sha256(pixels).hexdigest(),marker_x=sum(x for x,y in points)/len(points) if points else None,mean_luma=sum(pixels)/len(pixels)))
    tracked={x['frame']:x['marker_x'] for x in samples}
    assert tracked[84] is not None and tracked[108] is not None and tracked[132] is not None
    assert tracked[84]+15<tracked[108]<tracked[132]-15
    return dict(sample_size=[180,320],samples=samples,clip_marker_moves_right=True,
                scope='Tracked self-drawn moving clip marker; sample hashes bind transition frames. Human rhythm/crop/text/listening review pending.')


def validate_manifest(m, directory):
    assert m['schema']=='voxdub.quick-demo.v1' and m['profile']['id'] in PROFILES
    assert m['review_status']=='pending-human-review' and m['label']==LABEL
    assert m['total_frames']==FRAMES and m['thumbnail_frame']==36
    assert m['provenance']['ai_origin'] is False and m['provenance']['provider'] is None
    assert m['status']=='demo_ready' and m['render']['requires_human_review'] is True
    assert set(m['files'])=={'sources/scene0.png','sources/scene2.png','sources/moving.mp4','sources/motif.wav','project.json','rights.json','plan.json','candidate.mp4','thumbnail.png'}
    for name, digest in m['files'].items():
        p=Path(name); assert not p.is_absolute() and '..' not in p.parts
        assert sha(directory/p)==digest, name
    p=json.loads((directory/'project.json').read_text())
    assert len(p['media'])==3 and p['profile']==m['profile']
    rights=json.loads((directory/'rights.json').read_text())
    assert rights['assets']==p['assets'] and rights['label']==LABEL
    assert p['profile']['sha256']==qt.PROFILE_HASHES[p['profile']['id']]
    for asset in p['assets'].values():
        assert sha(directory/asset['path'])==asset['sha256']
        assert asset['declaration']['consent'] and not asset['declaration']['ai_origin']
    plan=json.loads((directory/'plan.json').read_text())
    assert ts._hash(plan)==m['render']['plan_sha256'] and plan['total_frames']==FRAMES
    assert m['files']['candidate.mp4']==m['render']['output_sha256']
    assert len(plan['scenes'])==3
    return p


def verify(root, deep=False, profiles=PROFILES):
    for profile in profiles:
        index=PROFILES.index(profile)
        directory=root/profile;m=json.loads((directory/'manifest.json').read_text())
        p=validate_manifest(m,directory)
        if deep:
            evidence=qm.inspect_quick_assets(p,asset_root=directory)
            plan=qt.compile_quick_project(p,asset_root=directory,media_evidence=evidence)
            assert ts._hash(plan)==m['render']['plan_sha256']
            probe=json.loads(run(['ffprobe','-v','error','-threads','1','-count_frames','-show_streams','-of','json',str(directory/'candidate.mp4')]))
            v=[s for s in probe['streams'] if s['codec_type']=='video'];a=[s for s in probe['streams'] if s['codec_type']=='audio']
            assert len(v)==len(a)==1 and a[0]['codec_name']=='aac'
            assert (v[0]['width'],v[0]['height'],v[0]['pix_fmt'],v[0]['codec_name'],v[0]['avg_frame_rate'],int(v[0]['nb_read_frames']))==(1080,1920,'yuv420p','h264','30/1',FRAMES)
            run(['ffmpeg','-v','error','-xerror','-threads','1','-i',str(directory/'candidate.mp4'),'-threads','1','-f','null','-'])
            assert hashlib.sha256(poster(directory/'candidate.mp4')).hexdigest()==m['files']['thumbnail.png']
            assert audio_stats(directory/'candidate.mp4',index)==m['audio_checks']
            assert motion_stats(directory/'candidate.mp4')==m['motion_checks']
        print(profile+': verified'+(' full decode / AAC / poster' if deep else ' hashes / structure'))


def generate(root, profiles=PROFILES):
    root.mkdir(parents=True,exist_ok=False)
    for profile in profiles:
        index=PROFILES.index(profile)
        started=time.monotonic();directory=root/profile;directory.mkdir();(directory/'sources').mkdir()
        for scene in (0,2):art(profile,scene).save(directory/f'sources/scene{scene}.png')
        make_clip(directory/'sources/moving.mp4',profile);make_wav(directory/'sources/motif.wav',index)
        p=dict(schema_version='voxdub.quick-project.v1',revision=0,profile=dict(id=profile,version=1,sha256=qt.PROFILE_HASHES[profile]),media=['first','moving','last'],assets={},text={'headline':('Thiết kế tinh gọn','Từ ý tưởng đến sẻ chia','Một khởi đầu mới')[index]},brand={},edits={key:{'duration_frames':72} for key in ('first','moving','last')},audio={'mode':'wav','asset':'motif'})
        provenance=dict(source='Local deterministic Python geometric drawing and additive PCM synthesis',owner='QT2 self-generated fixture author',license='Self-owned demo fixture; permission to reuse within VoxDub tests and reference candidates',consent=True,ai_origin=False)
        for key,name,kind in [('first','scene0.png','image'),('moving','moving.mp4','video'),('last','scene2.png','image'),('motif','motif.wav','voice')]:
            path=directory/'sources'/name;p['assets'][key]=dict(path='sources/'+name,size=path.stat().st_size,sha256=sha(path),kind=kind,declaration=provenance.copy())
        write_json(directory/'project.json',p);write_json(directory/'rights.json',dict(label=LABEL,scope='Self-generated fixtures only; declaration is not legal verification',assets=p['assets']))
        evidence=qm.inspect_quick_assets(p,asset_root=directory)
        plan=qt.compile_quick_project(p,asset_root=directory,media_evidence=evidence);write_json(directory/'plan.json',plan)
        result=render_template_plan(plan,str(directory/'candidate.mp4'),asset_root=str(directory),quick_project=p,total_timeout_s=600,stage_timeout_s=180)
        result['output']='candidate.mp4';result['output_probe'].get('format',{}).pop('filename',None)
        (directory/'thumbnail.png').write_bytes(poster(directory/'candidate.mp4'))
        m=dict(schema='voxdub.quick-demo.v1',label=LABEL,status='demo_ready',review_status='pending-human-review',profile=p['profile'],total_frames=FRAMES,duration_s=7.2,thumbnail_frame=36,provenance=dict(**provenance,provider=None),render=result,audio_checks=audio_stats(directory/'candidate.mp4',index),motion_checks=motion_stats(directory/'candidate.mp4'),tool_versions=evidence['tool_versions'],tool_hashes={name:sha(shutil.which(name)) for name in ('ffmpeg','ffprobe')},audio_source=dict(sample_rate=48000,samples=288000,notes_hz=list(NOTES),note_rotation=index,method='original additive sine motif, one note/second, attack/release envelope'),generation_command='python3 scripts/render_quick_template_demos.py generate --output <fresh-directory>',limits=dict(ffmpeg_encode_threads=1,filter_complex_threads=1,sequential_profiles=True,render_timeout_s=600,stage_timeout_s=180),elapsed_s=round(time.monotonic()-started,3),code_hashes={name:sha(ROOT/name) for name in ('scripts/render_quick_template_demos.py','autodub/quick_template.py','autodub/quick_template_media.py','autodub/quick_template_renderer.py','storyboard_renderer.py')},files={str(f.relative_to(directory)):sha(f) for f in sorted(directory.rglob('*')) if f.is_file()})
        write_json(directory/'manifest.json',m);print(profile+': generated',flush=True)
    verify(root,profiles=profiles)


# Polished artwork is source media, never an extension of runtime capabilities.
POLISHED_FRAMES = 324
POLISHED_ROOT = ROOT/'templates/quick/demos/polished-v2'


@lru_cache(maxsize=16)
def polished_font(n,serif=False):
    return ImageFont.truetype(str(ROOT/'fonts'/('Merriweather-VariableFont_opsz,wdth,wght.ttf' if serif else 'BarlowCondensed-Medium.ttf')),n)


def polished_art(profile, scene, tick=0, *, text_safe=False):
    from PIL import ImageFilter
    import numpy as np
    w,h=720,1280
    idx=PROFILES.index(profile)
    palettes=[((236,229,209),(250,245,231),'#173f35','#b79a60'),
              ((19,34,53),(51,69,86),'#f6eedc','#e9b792'),
              ((46,19,34),(111,49,65),'#fff0db','#d6ae70')]
    base,light,ink,gold=palettes[idx]
    yy,xx=np.mgrid[0:h,0:w]
    glow=np.exp(-(((xx-(180+tick*45))/580)**2+((yy-390)/740)**2)*2)
    a=np.zeros((h,w,3),dtype=np.uint8)
    for c in range(3):a[:,:,c]=np.clip(base[c]+(light[c]-base[c])*glow,0,255)
    im=Image.fromarray(a);d=ImageDraw.Draw(im)
    font=polished_font
    def text(x,y,t,n=40,color=ink,serif=False):d.text((x,y),t,font=font(n,serif),fill=color,spacing=8)
    def shadow(box,blur=25,alpha=70):
        layer=Image.new('RGBA',im.size);ld=ImageDraw.Draw(layer);ld.ellipse(box,fill=(0,0,0,alpha));im.paste(layer.filter(ImageFilter.GaussianBlur(blur)),(0,0),layer.filter(ImageFilter.GaussianBlur(blur)))
    if not text_safe: text(68,94,['NHIÊN  /  CHĂM SÓC MỖI NGÀY','MỘC  /  XƯỞNG SÁNG TẠO','HIÊN  /  KHÔNG GIAN NGHỆ THUẬT'][idx],26)
    titles=[['Một chút dịu dàng.','Tinh giản để nâng niu.','Dành thời gian\ncho chính mình.'],['Ý tưởng bắt đầu\ntừ lắng nghe.','Từng nét,\nđúng tinh thần.','Để thương hiệu\nchạm đến mọi người.'],['Hẹn nhau\ndưới mái hiên.','Một khoảng dừng.\nNhiều cảm hứng.','Cuối tuần này,\nmình gặp nhau.']]
    if not text_safe: text(65,166,titles[idx][scene],57,serif=(idx!=1))
    if idx==0:
        # Layered stone pedestal, glass body, brushed cap, continuous highlights.
        d.ellipse((60,944,700,1130),fill='#cec8b4');d.rectangle((60,952,700,1040),fill='#d8d2bd');d.ellipse((60,880,700,1032),fill='#eee7d5')
        shadow((180,859,590,993),22,85)
        bx=265 if scene!=1 else 235;by=492 if scene!=1 else 422
        bw=205 if scene!=1 else 255;bh=957-by
        # Continuous cylindrical shading clipped to the shoulder/base silhouette.
        mask=Image.new('L',im.size);ImageDraw.Draw(mask).rounded_rectangle((bx,by,bx+bw,by+bh),radius=46,fill=255)
        glass=Image.new('RGB',im.size);gd=ImageDraw.Draw(glass)
        for k in range(bw+1):
            t=k/bw;v=math.exp(-((t-.29)/.24)**2);edge=math.sin(math.pi*t)**.45
            col=tuple(int(c*edge+v*b) for c,b in zip((18,47,33),(55,53,32)))
            gd.line((bx+k,by,bx+k,by+bh),fill=col,width=1)
        im.paste(glass,(0,0),mask);d=ImageDraw.Draw(im)
        highlight=Image.new('RGBA',im.size);hd=ImageDraw.Draw(highlight)
        hd.line((bx+27,by+46,bx+27,by+bh-55),fill=(225,239,203,135),width=5)
        hd.arc((bx+17,by+12,bx+bw-17,by+91),190,265,fill=(235,246,216,150),width=4)
        hd.arc((bx+12,by+bh-70,bx+bw-12,by+bh-12),20,135,fill=(130,153,108,120),width=4)
        highlight=highlight.filter(ImageFilter.GaussianBlur(3));im.paste(highlight,(0,0),highlight);d=ImageDraw.Draw(im)
        # Satin metallic closure: dark edge, broad warm reflection, fine machining.
        d.rounded_rectangle((bx+42,by-63,bx+bw-42,by+17),radius=12,fill='#917744')
        for k in range(bw-90):
            v=math.exp(-((k/(bw-90)-.35)/.38)**2)
            color=tuple(int(c+v*b) for c,b in zip((133,108,61),(76,69,44)))
            d.line((bx+45+k,by-54,bx+45+k,by+9),fill=color,width=1)
        d.ellipse((bx+43,by-68,bx+bw-43,by-51),fill='#cdb880')
        for k in range(0,bw-90,5):d.line((bx+45+k,by-49,bx+45+k,by+4),fill='#b9a06a',width=1)
        d.rectangle((bx+20,by+154,bx+bw-20,by+315),fill='#eee7d5')
        text(bx+40,by+171,'nhiên',43,color='#244d3c',serif=True)
        text(bx+40,by+232,'DƯỠNG ẨM',25,color='#244d3c');text(bx+40,by+268,'30 ml',22,color='#244d3c')
        # Botanical sprig with individual tapered leaves.
        d.line((95,953,133,816,183,697),fill='#59735a',width=4)
        for x,y,side in [(122,844,-1),(140,803,1),(156,761,-1),(173,722,1)]:
            d.ellipse((x-48 if side<0 else x,y-31,x if side<0 else x+52,y+5),fill='#648066')
    elif idx==1:
        # A tactile editorial desk; paper studies become a finished identity.
        d.polygon(((65,600),(630,547),(690,1000),(108,1080)),fill='#101e2c')
        shadow((120,840,660,1070),25,100)
        paper=Image.new('RGBA',(445,360),'#f2ead8');pd=ImageDraw.Draw(paper)
        if scene==0:
            pd.text((35,30),'Bắt đầu bằng một câu chuyện.',font=font(30),fill='#23364a')
            for j,length in enumerate((310,265,330,200)):pd.line((35,108+j*32,length,108+j*32),fill='#aaa696',width=2)
            pd.ellipse((270,195,405,330),outline='#c28f70',width=3)
            pd.line((293,310,379,217),fill='#c28f70',width=3)
        else:
            pd.text((35,30),'mộc',font=font(112,True),fill='#23364a')
            pd.text((40,178),'ít hơn, sâu hơn.',font=font(33),fill='#23364a')
            for j,c in enumerate(('#23364a','#e9b792','#bdbbaa')):pd.rectangle((40+j*113,260,139+j*113,306),fill=c)
        paper=paper.rotate(-7+tick*1.5,expand=True,resample=Image.Resampling.BICUBIC)
        im.paste(paper,(106,560),paper);d=ImageDraw.Draw(im)
        d.polygon(((503,1010),(514,1007),(599,707),(590,696)),fill='#dfae83')
        d.polygon(((503,1010),(514,1007),(501,1029)),fill='#f6eedc')
        d.ellipse((70,1000,200,1120),fill='#b77f5f');d.ellipse((81,1004,190,1098),fill='#ece0c6');d.ellipse((93,1015,178,1085),fill='#473b31')
    else:
        # Receding architectural arches and lit paper invitation.
        d.rectangle((70,494,650,1080),fill='#321522')
        for j in range(5):
            x=90+j*42;y=470+j*45;right=630-j*42
            col=['#a66972','#925461','#78414f','#61313f','#42212f'][j]
            d.rounded_rectangle((x,y,right,1130),radius=(right-x)//2,fill=col)
        d.rounded_rectangle((277,730,443,1110),radius=82,fill='#e1bb87')
        d.polygon(((277,1000),(443,1000),(612,1120),(117,1120)),fill='#a67565')
        if scene!=1:
            d.rectangle((186,593,534,985),fill='#f2e5cd')
            text(219,630,'HIÊN',65,color='#612d40',serif=True)
            text(220,735,'MỞ CỬA ĐÓN BẠN',30,color='#612d40')
            text(220,799,'12 — 13.12',49,color='#612d40')
            text(220,877,'09:00 – 18:00',31,color='#612d40')
        else:
            d.ellipse((319+tick*8,806,401+tick*8,890),fill='#f6d5a2')
            d.rectangle((318,916,402,1010),fill='#b48b71')
    captions=[['Dưỡng ẩm • Nhẹ nhàng mỗi ngày','Chăm chút từ những điều nhỏ','Khám phá nghi thức của bạn'],['Lắng nghe điều bạn muốn kể','Bản sắc có chiều sâu','Cùng viết câu chuyện tiếp theo'],['Một lời mời dành cho bạn','Ghé xem. Chậm lại. Cảm nhận.','Ghé Hiên • Hẹn một ngày thảnh thơi']]
    if not text_safe: text(68,1148,captions[idx][scene],32)
    text(68,1198,'Demo tự tạo • Không phải kết quả khách hàng',23)
    return im


def polished_wav(path,index,duration=10.8):
    samples=array('h');rate=48000
    chords=((174.61,220,261.63),(146.83,196,246.94),(164.81,220,293.66))
    for i in range(int(rate*duration)):
        t=i/rate;value=0
        for beat in range(math.ceil(duration/1.65)):
            age=t-beat*1.65
            if age<0:continue
            envelope=(1-math.exp(-age/0.11))*math.exp(-age/1.2)
            for j,hz in enumerate(chords[(beat+index)%3]):
                value+=envelope*(math.sin(2*math.pi*hz*age)+.16*math.sin(2*math.pi*hz*2.003*age))/(3*(1+j*.15))
        value*=.23*min(1,t/.12,max(0,(duration-t)/1.1))
        samples.append(round(max(-1,min(1,value))*32767))
    if sys.byteorder!='little':samples.byteswap()
    with wave.open(str(path),'wb') as f:f.setparams((1,2,rate,0,'NONE','uncompressed'));f.writeframes(samples.tobytes())


def polished_checks(path, directory=None, total_frames=324):
    from io import BytesIO
    indices=[0,8,36,96,114,162,210,228,270,315,323] if total_frames==324 else sorted(set([0,8,36,total_frames//3-6,total_frames//3+6,total_frames//2,2*total_frames//3-6,2*total_frames//3+6,total_frames-9,total_frames-1]))
    frames=[];checks=[]
    for n in indices:
        data=run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-vf',f'select=eq(n\\,{n}),scale=216:384','-frames:v','1','-threads','1','-f','image2pipe','-vcodec','png','-'])
        frame=Image.open(BytesIO(data)).convert('RGB');frames.append(frame)
        checks.append(dict(frame=n,sha256=hashlib.sha256(data).hexdigest(),mean_luma=sum(frame.resize((1,1)).getpixel((0,0)))/3))
    if directory:
        sheet=Image.new('RGB',(216*len(frames),414),'#eeeeee');d=ImageDraw.Draw(sheet)
        for i,frame in enumerate(frames):sheet.paste(frame,(i*216,30));d.text((i*216+8,8),f'{indices[i]/30:.2f}s',fill='black')
        sheet.save(directory/'contact-sheet.jpg')
    raw=run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-map','0:a:0','-ac','1','-ar','48000','-threads','1','-f','s16le','-'])
    a=array('h');a.frombytes(raw)
    if sys.byteorder!='little':a.byteswap()
    rms=lambda x:round(math.sqrt(sum(v*v for v in x)/len(x)),3)
    audio=dict(samples=len(a),peak=max(map(abs,a)),rms=rms(a),last_50ms_rms=rms(a[-2400:]),windows_rms=[rms(a[k*48000:(k+1)*48000]) for k in range(int(total_frames/30))])
    assert abs(len(a)/48000-total_frames/30)<.05 and 300<audio['rms']<10000 and audio['peak']<30000
    assert min(audio['windows_rms'])>100 and audio['last_50ms_rms']<100
    assert min(c['mean_luma'] for c in checks[1:-1])>15
    return dict(frames=checks,audio=audio)


def validate_polished(m,directory, *, variant='polished-v2'):
    assert m['schema']=='voxdub.quick-demo.'+variant and m['variant']==variant
    assert m['review_status']=='pending-human-review' and m['label']==LABEL
    total = 3*json.loads((ROOT/'templates/quick'/(m['profile']['id']+'.json')).read_text())['default_frames'] if variant in ('text-safe-v3', 'contrast-v4') else 324
    assert m['total_frames']==total and m['thumbnail_frame']==36 and m['duration_s']==total/30
    assert m['profile']['sha256']==qt.PROFILE_HASHES[m['profile']['id']]
    assert m['provenance']['ai_origin'] is False and m['provenance']['provider'] is None
    assert m['effects']['source'] and m['effects']['template'] and m['render']['requires_human_review']
    expected={'sources/scene0.png','sources/scene2.png','sources/moving.mp4','sources/motif.wav','project.json','rights.json','plan.json','candidate.mp4','thumbnail.png','contact-sheet.jpg'}
    assert set(m['files'])==expected
    for name,digest in m['files'].items():
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        assert sha(directory/name)==digest
    p=json.loads((directory/'project.json').read_text());plan=json.loads((directory/'plan.json').read_text())
    assert p['profile']==m['profile'] and len(p['media'])==3 and (bool(p['text']) if variant in ('text-safe-v3', 'contrast-v4') else p['text']=={})
    assert json.loads((directory/'rights.json').read_text())['assets']==p['assets']
    for a in p['assets'].values():
        assert sha(directory/a['path'])==a['sha256'] and a['declaration']['consent'] and not a['declaration']['ai_origin']
    assert ts._hash(plan)==m['render']['plan_sha256'] and plan['project_sha256']==ts._hash(p)
    assert plan['total_frames']==total and len(plan['scenes'])==3
    assert m['effects']['template']==plan['required_capabilities']
    v=[x for x in m['render']['output_probe']['streams'] if x['codec_type']=='video']
    assert len(v)==1 and (v[0]['width'],v[0]['height'],v[0]['pix_fmt'],v[0]['codec_name'],v[0]['avg_frame_rate'],int(v[0]['nb_read_frames']))==(1080,1920,'yuv420p','h264','30/1',total)
    assert m['files']['candidate.mp4']==m['render']['output_sha256']
    return p


def verify_polished(root,deep=False,profiles=PROFILES, *, variant='polished-v2'):
    for profile in profiles:
        directory=root/profile;m=json.loads((directory/'manifest.json').read_text());p=validate_polished(m,directory,variant=variant)
        if deep:
            e=qm.inspect_quick_assets(p,asset_root=directory)
            assert ts._hash(qt.compile_quick_project(p,asset_root=directory,media_evidence=e))==m['render']['plan_sha256']
            run(['ffmpeg','-v','error','-xerror','-threads','1','-i',str(directory/'candidate.mp4'),'-threads','1','-f','null','-'])
            actual=json.loads(run(['ffprobe','-v','error','-threads','1','-count_frames','-show_streams','-of','json',str(directory/'candidate.mp4')]))
            v=[x for x in actual['streams'] if x['codec_type']=='video'];a=[x for x in actual['streams'] if x['codec_type']=='audio']
            assert len(v)==len(a)==1 and int(v[0]['nb_read_frames'])==m['total_frames'] and a[0]['codec_name']=='aac'
            assert (v[0]['width'],v[0]['height'],v[0]['pix_fmt'],v[0]['avg_frame_rate'])==(1080,1920,'yuv420p','30/1')
            assert polished_checks(directory/'candidate.mp4',total_frames=m['total_frames'])==m['checks']
            assert hashlib.sha256(poster(directory/'candidate.mp4')).hexdigest()==m['files']['thumbnail.png']
        print(profile+': '+variant+' verified'+(' decode / recompile / frames / AAC' if deep else ' hashes / provenance'),flush=True)


def generate_polished(root,profiles=PROFILES, *, variant='polished-v2'):
    text_safe = variant in ('text-safe-v3', 'contrast-v4')
    if variant == 'contrast-v4' and not root.resolve().is_relative_to((ROOT/'templates/quick/demos/contrast-v4').resolve()):
        raise ValueError('contrast-v4 writes only within its own new artifact folder')
    if text_safe and (root.resolve() == (ROOT/'templates/quick/demos/polished-v2').resolve() or root.resolve() == (ROOT/'templates/quick/demos/candidates').resolve()):
        raise ValueError('text-safe-v3 requires its own fresh destination')
    # README is authored before generation. Never replace a profile or any artifact.
    root.mkdir(parents=True,exist_ok=True)
    if any((root/p).exists() for p in profiles) or ((root/'catalog.json').exists() and not text_safe):raise FileExistsError(root)
    for profile in profiles:
        started=time.monotonic();directory=root/profile;directory.mkdir();(directory/'sources').mkdir()
        scene_frames = json.loads((ROOT/'templates/quick'/(profile+'.json')).read_text())['default_frames'] if text_safe else 108
        total = 3*scene_frames
        for scene in (0,2):polished_art(profile,0 if text_safe else scene,text_safe=text_safe).save(directory/f'sources/scene{scene}.png')
        args=['ffmpeg','-v','error','-n','-f','rawvideo','-pixel_format','rgb24','-video_size','720x1280','-framerate','15','-i','pipe:0','-an','-vf','fps=30','-c:v','libx264','-threads','1','-filter_threads','1','-preset','veryfast','-crf','20','-pix_fmt','yuv420p',str(directory/'sources/moving.mp4')]
        with subprocess.Popen(args,stdin=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
            for n in range(math.ceil((scene_frames+12)/2) if text_safe else 60):proc.stdin.write(polished_art(profile,0 if text_safe else 1,0 if text_safe else n/59,text_safe=text_safe).tobytes())
            proc.stdin.close();error=proc.stderr.read();code=proc.wait(timeout=180)
            if code:raise RuntimeError(error.decode())
        polished_wav(directory/'sources/motif.wav',PROFILES.index(profile),total/30)
        provenance=dict(source='Original local Pillow raster/vector illustration and original enveloped additive chord composition',owner='VoxDub reference demo authors',license='Self-owned original demo artwork and music; reuse permitted within VoxDub',consent=True,ai_origin=False)
        p=dict(schema_version='voxdub.quick-project.v1',revision=0,profile=dict(id=profile,version=1,sha256=qt.PROFILE_HASHES[profile]),media=['first','moving','last'],assets={},text={},brand={},edits={k:dict(duration_frames=scene_frames) for k in ('first','moving','last')},audio=dict(mode='wav',asset='motif'))
        if text_safe:
            p['text'] = dict(headline=['Một chút dịu dàng','Kể câu chuyện của bạn','Hẹn nhau dưới mái hiên'][PROFILES.index(profile)], cta=['Chăm sóc mình mỗi ngày','Cùng tạo nên bản sắc','Ghé Hiên cuối tuần này'][PROFILES.index(profile)])
        for key,name,kind in [('first','scene0.png','image'),('moving','moving.mp4','video'),('last','scene2.png','image'),('motif','motif.wav','voice')]:
            path=directory/'sources'/name;p['assets'][key]=dict(path='sources/'+name,size=path.stat().st_size,sha256=sha(path),kind=kind,declaration=provenance.copy())
        write_json(directory/'project.json',p);write_json(directory/'rights.json',dict(label=LABEL,assets=p['assets'],scope='Author declaration, not independent legal verification'))
        e=qm.inspect_quick_assets(p,asset_root=directory);plan=qt.compile_quick_project(p,asset_root=directory,media_evidence=e);write_json(directory/'plan.json',plan)
        result=render_template_plan(plan,str(directory/'candidate.mp4'),asset_root=str(directory),quick_project=p,total_timeout_s=600,stage_timeout_s=180)
        result['output']='candidate.mp4';result['output_probe'].get('format',{}).pop('filename',None)
        (directory/'thumbnail.png').write_bytes(poster(directory/'candidate.mp4'))
        checks=polished_checks(directory/'candidate.mp4',directory,total_frames=total)
        m=dict(schema='voxdub.quick-demo.'+variant,variant=variant,label=LABEL,review_status='pending-human-review',profile=p['profile'],total_frames=total,duration_s=total/30,thumbnail_frame=36,provenance=dict(**provenance,provider=None),render=result,checks=checks,effects=dict(source=['Pillow lighting, shadows, detailed illustration and Vietnamese typography','Gentle original middle source clip animation, sampled at 15fps and encoded at 30fps'],template=plan['required_capabilities']),code_hashes={name:sha(ROOT/name) for name in ('scripts/render_quick_template_demos.py','autodub/quick_template.py','autodub/quick_template_media.py','autodub/quick_template_renderer.py','storyboard_renderer.py')},audio_source=dict(sample_rate=48000,samples=int(total/30*48000),method='Original three-note additive chords, 110ms attack, 1.2s exponential decay, 1.1s global release',provider=None),font_assets={str(x.relative_to(ROOT)):sha(x) for x in [ROOT/'fonts/BarlowCondensed-Medium.ttf',ROOT/'fonts/Merriweather-VariableFont_opsz,wdth,wght.ttf']},tool_versions=e['tool_versions'],limits=dict(ffmpeg_threads=1,sequential_profiles=True,total_render_timeout_s=600,stage_timeout_s=180),elapsed_s=round(time.monotonic()-started,3),generation_command='python3 scripts/render_quick_template_demos.py generate --variant polished-v2',files={str(f.relative_to(directory)):sha(f) for f in sorted(directory.rglob('*')) if f.is_file()})
        if text_safe:
            m['effects']['source'] = ['Static self-owned illustration; packaging and small demo label baked in; no advanced source motion']
            m['generation_command'] = '.venv-test/bin/python scripts/render_quick_template_demos.py generate --variant '+variant+' --profile '+profile
            m['limitations'] = ['Baked source text cannot be removed by renderer; no OCR/removal', 'Windows, human listening and aesthetic approval pending', 'Code hashes bind listed files only, not transitive runtime dependencies']
        write_json(directory/'manifest.json',m);print(profile+': '+variant+' generated',flush=True)
    write_json(root/'catalog.json',dict(variant=variant,review_status='pending-human-review',items=[dict(profile=dict(id=p,sha256=qt.PROFILE_HASHES[p]),video=p+'/candidate.mp4',thumbnail=p+'/thumbnail.png',manifest=p+'/manifest.json',sha256=sha(root/p/'candidate.mp4')) for p in PROFILES if (root/p/'manifest.json').exists()]))
    verify_polished(root,profiles=profiles,variant=variant)


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('generate','verify'));parser.add_argument('--output',type=Path,default=ROOT/'templates/quick/demos/candidates');parser.add_argument('--variant',choices=('legacy','polished-v2','text-safe-v3','contrast-v4'),default='legacy');parser.add_argument('--deep',action='store_true');parser.add_argument('--profile',choices=PROFILES,action='append',help='Explicit profile subset in a fresh destination');args=parser.parse_args()
    started=time.monotonic()
    if args.variant in ('polished-v2','text-safe-v3','contrast-v4'):
        target=(ROOT/'templates/quick/demos'/args.variant) if args.output==ROOT/'templates/quick/demos/candidates' else args.output
        if args.action=='generate':generate_polished(target,profiles=args.profile or PROFILES,variant=args.variant)
        else:verify_polished(target,args.deep,profiles=args.profile or PROFILES,variant=args.variant)
    elif args.action=='generate':generate(args.output,profiles=args.profile or PROFILES)
    else:verify(args.output,args.deep,profiles=args.profile or PROFILES)
    print(json.dumps(dict(elapsed_s=round(time.monotonic()-started,3),self_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,child_peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)))

if __name__=='__main__':main()
