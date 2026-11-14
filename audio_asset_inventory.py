"""Inventory approved local audio assets without guessing licenses."""
from __future__ import annotations

import hashlib,json
from pathlib import Path

EXTENSIONS={'.wav','.mp3','.m4a','.ogg','.flac'}

def inventory(directory: str, output: str) -> dict:
    root=Path(directory); rows=[]
    for p in sorted(root.iterdir() if root.is_dir() else []):
        if p.is_file() and p.suffix.lower() in EXTENSIONS:
            rows.append({'file':p.name,'path':str(p.resolve()),'size_bytes':p.stat().st_size,
                         'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'license_confirmed':False})
    result={'schema':'voxdub.audio-asset-inventory.v1','audio_assets':rows,
            'status':'needs_license_confirmation' if rows else 'blocked_no_assets'}
    Path(output).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result
