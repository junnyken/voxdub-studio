"""Build a compact review queue from automatic boundary suggestions."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_review_queue(summary_path: str, output_path: str) -> dict[str, Any]:
    rows = json.loads(Path(summary_path).read_text(encoding="utf-8"))
    queue = []
    for row in rows:
        source = Path(summary_path).parent / f"{int(row['index']):02d}.json"
        data = json.loads(source.read_text(encoding="utf-8"))
        for suggestion in data.get("suggestions", []):
            if suggestion["confidence"] != "high_confidence":
                queue.append({
                    "index": row["index"],
                    "file": row["file"],
                    "time_s": suggestion["time_s"],
                    "confidence": suggestion["confidence"],
                    "rea_time_s": suggestion.get("rea_time_s"),
                    "ffmpeg_time_s": suggestion.get("ffmpeg_time_s"),
                    "decision": None,
                })
    result = {
        "schema": "voxdub.shot-boundary-review-queue.v1",
        "ground_truth": False,
        "instructions": "Set decision to accept or reject after checking the video frame.",
        "items": queue,
        "counts": {"total": len(queue), "pending": len(queue)},
    }
    Path(output_path).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                  encoding="utf-8")
    return result
