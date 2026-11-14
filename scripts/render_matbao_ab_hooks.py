"""Render three clean-source Mắt Bão vertical hook variants for A/B review."""
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "benchmarks/assets/matbao/demo-videos/inbox/Cách đưa Website lên Live không cần viết code _ Giải pháp Vibe Hosting - Nền tảng Deploy Website.mp4"
VOICE = Path("/tmp/matbao-voice-preview/voiceover.wav")
OUT_ROOT = ROOT / "benchmarks/assets/matbao"
HOOKS = {
    "business": "Doanh nghiệp đang xây website?",
    "shop": "Chủ shop online, cần website gọn hơn?",
    "nocode": "Xây website mà không cần code?",
}


def render_variant(name: str, hook: str) -> Path:
    work = Path(f"/tmp/matbao-ab-{name}")
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    ranges = [(0.0, 3.0), (30.4, 4.0), (30.4, 8.0), (39.833, 4.0), (51.667, 4.0)]
    overlays = [hook, "DOMAIN · HOSTING · SERVER", "VIBE HOST · DASHBOARD", "ƯU ĐÃI 25%*", "KHÁM PHÁ MATBAO.NET"]
    for index, ((start, duration), text) in enumerate(zip(ranges, overlays), 1):
        clip = work / f"clip-{index:02d}.mp4"
        safe_text = text.replace(":", "\\:").replace("'", "\\'")
        vf = (
            "split=2[bg][fg];"
            "[bg]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,gblur=sigma=28,eq=brightness=-0.18[blur];"
            "[fg]scale=1080:1920:force_original_aspect_ratio=decrease[fit];"
            "[blur][fit]overlay=(W-w)/2:(H-h)/2,"
            "drawbox=x=0:y=80:w=iw:h=100:color=black@0.55:t=fill,"
            "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"text='{safe_text}':fontcolor=white:fontsize=34:x=(w-text_w)/2:y=112:"
            "borderw=1:bordercolor=black,format=yuv420p"
        )
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-ss", str(start), "-i", str(DEMO), "-t", str(duration),
                        "-map", "0:v:0", "-vf", vf, "-an", "-r", "30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
                        str(clip)], check=True)
        clips.append(clip)
    concat = work / "concat.txt"
    concat.write_text("".join(f"file '{clip}'\n" for clip in clips), encoding="utf-8")
    visual = work / "visual.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
                    "-safe", "0", "-i", str(concat), "-c:v", "libx264", "-preset",
                    "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(visual)], check=True)
    out = OUT_ROOT / f"matbao-demo-preview-vertical-{name}-23s.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(visual),
                    "-i", str(VOICE), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "128k", "-shortest", str(out)], check=True)
    return out


if __name__ == "__main__":
    for name, hook in HOOKS.items():
        print(render_variant(name, hook))
