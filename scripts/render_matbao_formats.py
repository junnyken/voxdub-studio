"""Render Mắt Bão approved storyboard into 16:9, 1:1 and vertical creative formats."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "benchmarks/assets/matbao/demo-videos/inbox/Cách đưa Website lên Live không cần viết code _ Giải pháp Vibe Hosting - Nền tảng Deploy Website.mp4"
VOICE = Path("/tmp/matbao-voice-preview/voiceover.wav")
OUT_ROOT = ROOT / "benchmarks/assets/matbao"
RANGES = [(0.0, 3.0), (30.4, 4.0), (30.4, 8.0), (39.833, 4.0), (51.667, 4.0)]
OVERLAYS = ["VIBE HOST · XÂY WEBSITE KHÔNG CẦN CODE", "DOMAIN · HOSTING · SERVER · DNS", "VIBE HOST · DASHBOARD TRỰC QUAN", "ƯU ĐÃI 25%*", "KHÁM PHÁ MATBAO.NET"]


def ffmpeg(args: list[str]) -> None:
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


def render_format(name: str, width: int, height: int, mode: str) -> Path:
    work = Path(f"/tmp/matbao-format-{name}"); work.mkdir(parents=True, exist_ok=True)
    clips=[]
    for i, ((start, duration), text) in enumerate(zip(RANGES, OVERLAYS), 1):
        clip=work/f"{i:02d}.mp4"
        safe=text.replace(":","\\:").replace("'","\\'")
        if mode == "landscape":
            vf=f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,drawbox=x=0:y=0:w=iw:h=80:color=black@0.48:t=fill,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{safe}':fontcolor=white:fontsize=32:x=(w-text_w)/2:y=23:borderw=1:bordercolor=black,format=yuv420p"
        elif mode == "square":
            vf=f"split=2[bg][fg];[bg]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},gblur=sigma=24,eq=brightness=-0.18[blur];[fg]scale={width}:{height}:force_original_aspect_ratio=decrease[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2,drawbox=x=0:y=0:w=iw:h=78:color=black@0.48:t=fill,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{safe}':fontcolor=white:fontsize=30:x=(w-text_w)/2:y=23:borderw=1:bordercolor=black,format=yuv420p"
        else:
            # Creative vertical: full frame retained for product UI, blurred backdrop fills canvas.
            vf=f"split=2[bg][fg];[bg]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},gblur=sigma=28,eq=brightness=-0.18[blur];[fg]scale={width}:{height}:force_original_aspect_ratio=decrease[fit];[blur][fit]overlay=(W-w)/2:(H-h)/2,drawbox=x=0:y=80:w=iw:h=100:color=black@0.55:t=fill,drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:text='{safe}':fontcolor=white:fontsize=34:x=(w-text_w)/2:y=112:borderw=1:bordercolor=black,format=yuv420p"
        ffmpeg(["-ss",str(start),"-i",str(DEMO),"-t",str(duration),"-map","0:v:0","-vf",vf,"-an","-r","30","-c:v","libx264","-preset","veryfast","-crf","22",str(clip)])
        clips.append(clip)
    concat=work/"concat.txt"; concat.write_text("".join(f"file '{p}'\n" for p in clips),encoding="utf-8")
    visual=work/"visual.mp4"
    ffmpeg(["-f","concat","-safe","0","-i",str(concat),"-c:v","libx264","-preset","veryfast","-crf","22","-pix_fmt","yuv420p",str(visual)])
    out=OUT_ROOT/f"matbao-demo-preview-{name}-23s.mp4"
    ffmpeg(["-i",str(visual),"-i",str(VOICE),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","128k","-shortest",str(out)])
    return out


if __name__ == "__main__":
    for name,w,h,mode in (("landscape",1920,1080,"landscape"),("square",1080,1080,"square"),("vertical-creative",1080,1920,"vertical")):
        print(render_format(name,w,h,mode))
