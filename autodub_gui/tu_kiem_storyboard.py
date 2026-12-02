"""Offline packaged renderer diagnostic; no GUI responsiveness claim.

Invoked only by the extracted Windows executable. Fixtures are generated colors,
not downloaded media. The renderer is the same function used by the GUI worker.
"""
from __future__ import annotations

import hashlib
import array
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

FLAG = "--tu-kiem-storyboard"


def exercise(root: Path) -> dict:
    """Run real media checks (also usable by focused Linux preparation tests)."""
    import storyboard_renderer
    render_storyboard = storyboard_renderer.render_storyboard

    root.mkdir(parents=True, exist_ok=True)
    assets = root / "local assets"
    assets.mkdir(exist_ok=True)
    tools = {name: shutil.which(name) for name in ("ffmpeg", "ffprobe")}
    if not all(tools.values()):
        raise RuntimeError("Missing ffmpeg/ffprobe")
    tools = {name: str(Path(path).resolve()) for name, path in tools.items()}
    if len({str(Path(path).parent) for path in tools.values()}) != 1:
        raise RuntimeError("Media tool pair belongs to different installations")
    tool_evidence = {}
    for name, path in tools.items():
        version = subprocess.check_output([path, "-version"], timeout=60).decode("utf-8", "replace")
        tool_evidence[name] = {"path": path, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
                               "version": version}
    voice = assets / "tone.wav"
    subprocess.run([tools["ffmpeg"], "-v", "error", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=1.2", str(voice)],
                   check=True, capture_output=True, timeout=60)
    scenes = []
    for color in ("red", "blue"):
        clip = assets / f"{color}.mp4"
        subprocess.run([tools["ffmpeg"], "-v", "error", "-y", "-f", "lavfi",
                        "-i", f"color=c={color}:s=160x90:r=30:d=1",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)],
                       check=True, capture_output=True, timeout=60)
        scenes.append({"asset": str(clip), "duration_s": 0.6})
    board = root / "storyboard.json"
    board.write_text(json.dumps({"scenes": scenes}), encoding="utf-8")
    output = root / "preview.mp4"
    output.unlink(missing_ok=True)
    result = render_storyboard(str(board), str(output), asset_root=str(assets),
                               width=160, height=90, voice_path=str(voice),
                               ffmpeg_path=tools["ffmpeg"], timeout_s=60)
    probe = json.loads(subprocess.check_output(
        [tools["ffprobe"], "-v", "error", "-show_streams", "-show_format",
         "-of", "json", str(output)], timeout=60))
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    if (video["width"], video["height"]) != (160, 90):
        raise RuntimeError("Wrong output dimensions")
    if abs(float(probe["format"]["duration"]) - 1.2) > 2 / 30:
        raise RuntimeError("Wrong output duration")
    if video["avg_frame_rate"] != "30/1":
        raise RuntimeError("Wrong output FPS")
    audio = subprocess.check_output(
        [tools["ffmpeg"], "-v", "error", "-i", str(output), "-map", "0:a:0",
         "-f", "s16le", "-ac", "1", "-"], timeout=60)
    samples = array.array("h", audio)
    if not samples or max(abs(value) for value in samples) < 100:
        raise RuntimeError("Missing/silent rendered audio")
    frames = []
    for timestamp, channel in ((0.3, 0), (0.9, 2)):
        pixel = subprocess.check_output(
            [tools["ffmpeg"], "-v", "error", "-ss", str(timestamp), "-i", str(output),
             "-frames:v", "1", "-vf", "scale=1:1", "-pix_fmt", "rgb24",
             "-f", "rawvideo", "-"], timeout=60)
        if len(pixel) != 3 or pixel[channel] < 180 or any(
                pixel[i] > 70 for i in range(3) if i != channel):
            raise RuntimeError("Wrong scene order/color")
        frames.append(list(pixel))
    if result["status"] != "ready_for_review" or not result["requires_human_review"]:
        raise RuntimeError("Missing human review status")
    return {"renderer": "storyboard_renderer.render_storyboard",
            "renderer_file": str(Path(storyboard_renderer.__file__).resolve()), "render": result,
            "tool_evidence": tool_evidence, "audio_peak": max(abs(v) for v in samples),
            "probe": probe, "frames_rgb": frames, "tools": tools}


def chay(argv) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(FLAG, action="store_true")
    parser.add_argument("--bang-chung", required=True)
    args = parser.parse_args(argv)
    root = Path(args.bang_chung).resolve()
    root.mkdir(parents=True, exist_ok=True)
    evidence = {"frozen": bool(getattr(sys, "frozen", False)),
                "executable": sys.executable, "meipass": getattr(sys, "_MEIPASS", None),
                "ok": False}
    try:
        if sys.platform != "win32" or not evidence["frozen"]:
            raise RuntimeError("Requires the frozen Windows executable; no source fallback")
        from autodub_gui import _frozen
        _frozen.init()
        evidence.update(exercise(root))
        evidence["ok"] = True
    except Exception as exc:
        evidence["loi"] = str(exc)
    (root / "result.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    return 0 if evidence["ok"] else 4
