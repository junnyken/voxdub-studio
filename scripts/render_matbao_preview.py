"""Render the local Mắt Bão branded preview from approved demo assets."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ASSET_ROOT = ROOT / "benchmarks/assets/matbao"
DEMO = ASSET_ROOT / "demo-videos/inbox/Cách đưa Website lên Live không cần viết code _ Giải pháp Vibe Hosting - Nền tảng Deploy Website.mp4"
LOGO = ASSET_ROOT / "matbao-corp-logo.png"
VOICE = Path("/tmp/matbao-voice-preview/voiceover.wav")
BOARD = Path("/tmp/matbao-demo-storyboard.json")
OUT = ASSET_ROOT / "matbao-demo-preview-branded-23s.mp4"


def run() -> None:
    board = json.loads(BOARD.read_text(encoding="utf-8"))
    scenes = board["scenes"]
    work = Path("/tmp/matbao-branded-render")
    work.mkdir(parents=True, exist_ok=True)
    clips = []
    overlays = [
        "VIBE HOST · XÂY WEBSITE KHÔNG CẦN CODE",
        "DOMAIN · HOSTING · SERVER · DNS",
        "VIBE HOST · DASHBOARD TRỰC QUAN",
        "ƯU ĐÃI 25% · VIBE HOST/SENDIFY*",
        "KHÁM PHÁ TẠI MATBAO.NET",
    ]
    for index, scene in enumerate(scenes, 1):
        clip = work / f"clip-{index:02d}.mp4"
        text = overlays[index - 1]
        disclaimer = "*Theo banner cung cấp · cần xác nhận điều kiện trước phát hành" if index == 4 else ""
        vf = (
            "scale=1080:1080:force_original_aspect_ratio=increase,"
            "crop=1080:1080,format=yuv420p,"
            "drawbox=x=0:y=0:w=iw:h=92:color=black@0.48:t=fill,"
            f"drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf:"
            f"text='{text}':fontcolor=white:fontsize=34:x=(w-text_w)/2:y=28:"
            "borderw=1:bordercolor=black@0.6"
        )
        if disclaimer:
            vf += (",drawbox=x=0:y=ih-58:w=iw:h=58:color=black@0.62:t=fill,"
                   "drawtext=fontfile=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf:"
                   f"text='{disclaimer}':fontcolor=white@0.92:fontsize=20:x=(w-text_w)/2:y=h-38")
        vf += ",format=yuv420p"
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-ss", str(scene["clip_start_s"]), "-i", str(DEMO),
            "-i", str(LOGO), "-t", str(scene["duration_s"]),
            "-filter_complex", f"[0:v]{vf}[base];[1:v]scale=210:-1[logo];"
                              "[base][logo]overlay=30:30:format=auto[v]",
            "-map", "[v]", "-an", "-r", "30", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "23", str(clip),
        ], check=True)
        clips.append(clip)
    concat = work / "concat.txt"
    concat.write_text("".join(f"file '{clip}'\n" for clip in clips), encoding="utf-8")
    visual = work / "visual.mp4"
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat",
        "-safe", "0", "-i", str(concat), "-c:v", "libx264", "-preset",
        "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-an", str(visual),
    ], check=True)
    subprocess.run([
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(visual),
        "-i", str(VOICE), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
        "-c:a", "aac", "-b:a", "128k", "-shortest", str(OUT),
    ], check=True)
    print(OUT)


if __name__ == "__main__":
    run()
