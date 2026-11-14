"""Approved local music/SFX mixer with voice ducking."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


class AudioMixError(RuntimeError):
    pass


def _approved(path: str, root: str) -> str:
    candidate = Path(path).resolve(); base = Path(root).resolve()
    try:
        candidate.relative_to(base)
    except ValueError as exc:
        raise AudioMixError(f"Audio asset nằm ngoài thư mục được duyệt: {path}") from exc
    if not candidate.is_file():
        raise AudioMixError(f"Thiếu audio asset: {candidate}")
    return str(candidate)


def validate_audio_assets(spec: dict[str, Any], asset_root: str) -> list[str]:
    errors: list[str] = []
    music = spec.get("music")
    if music:
        try: _approved(music["path"], asset_root)
        except (KeyError, AudioMixError) as exc: errors.append(str(exc))
    for sfx in spec.get("sfx") or []:
        try: _approved(sfx["path"], asset_root)
        except (KeyError, AudioMixError) as exc: errors.append(str(exc))
    return errors


def mix_audio(input_video: str, voice_path: str, output_path: str, *, asset_root: str,
              spec: dict[str, Any]) -> dict[str, Any]:
    if not os.path.isfile(input_video) or not os.path.isfile(voice_path):
        raise AudioMixError("Thiếu video hoặc voiceover")
    errors = validate_audio_assets(spec, asset_root)
    if errors: raise AudioMixError("; ".join(errors))
    music = spec.get("music")
    sfx = spec.get("sfx") or []
    if not music and not sfx:
        raise AudioMixError("Chưa có music/SFX asset được duyệt")
    inputs = ["-i", input_video, "-i", voice_path]
    labels = ["[voice]"]
    if music:
        inputs += ["-stream_loop", "-1", "-i", _approved(music["path"], asset_root)]
    for item in sfx:
        inputs += ["-i", _approved(item["path"], asset_root)]
    filters = []
    current = "[voice]"
    if music:
        duck_db = float(music.get("duck_db", -14.0))
        filters.append(f"[2:a]volume={duck_db}dB[music];[music]{current}sidechaincompress=threshold=0.03:ratio=8:attack=20:release=300[ducked]")
        current = "[ducked]"
        labels.append("[music]")
    for idx, item in enumerate(sfx):
        input_idx = 3 + idx if music else 2 + idx
        delay = max(0, int(float(item.get("start_s", 0)) * 1000))
        filters.append(f"[{input_idx}:a]adelay={delay}|{delay}[sfx{idx}]")
        filters.append(f"{current}[sfx{idx}]amix=inputs=2:duration=longest:normalize=0[mix{idx}]")
        current = f"[mix{idx}]"
    if filters:
        filter_complex = ";".join(filters) + f";{current}aresample=24000[aout]"
    else:
        filter_complex = "[1:a]aresample=24000[aout]"
    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *inputs,
               "-filter_complex", filter_complex, "-map", "0:v:0", "-map", "[aout]",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "128k", "-shortest", output_path]
    subprocess.run(command, check=True)
    return {"schema": "voxdub.audio-mix-result.v1", "status": "ready_for_review",
            "output": str(Path(output_path).resolve()), "music": bool(music),
            "sfx_count": len(sfx), "requires_human_review": True}
