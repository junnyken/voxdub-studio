"""Map transcript segments to detected shot intervals without changing timing."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class SegmentShotMatch:
    segment_id: int | str
    shot_id: str
    overlap_s: float
    overlap_ratio: float
    confidence: str
    crosses_shot_boundary: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _valid_interval(row: dict[str, Any], label: str) -> tuple[float, float]:
    try:
        start, end = float(row["start"]), float(row["end"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{label} thiếu start/end hợp lệ") from exc
    if start < 0 or end <= start:
        raise ValueError(f"{label} có interval không hợp lệ")
    return start, end


def map_segments_to_shots(segments: list[dict[str, Any]],
                          shots: list[dict[str, Any]],
                          tolerance_s: float = 0.05) -> list[SegmentShotMatch]:
    if not segments or not shots:
        return []
    parsed_shots = []
    previous = 0.0
    for index, shot in enumerate(shots, 1):
        start, end = _valid_interval(shot, f"shot {index}")
        if start < previous - tolerance_s:
            raise ValueError("shot timeline bị chồng hoặc không tăng dần")
        parsed_shots.append((str(shot.get("id") or f"shot_{index:03d}"), start, end))
        previous = end
    output: list[SegmentShotMatch] = []
    for index, segment in enumerate(segments, 1):
        start, end = _valid_interval(segment, f"segment {index}")
        duration = end - start
        candidates = []
        for shot_id, shot_start, shot_end in parsed_shots:
            overlap = max(0.0, min(end, shot_end) - max(start, shot_start))
            if overlap > tolerance_s:
                candidates.append((overlap, shot_id, shot_start, shot_end))
        if not candidates:
            continue
        candidates.sort(reverse=True)
        overlap, shot_id, shot_start, shot_end = candidates[0]
        ratio = overlap / duration
        output.append(SegmentShotMatch(
            segment_id=segment.get("id", index), shot_id=shot_id,
            overlap_s=round(overlap, 3), overlap_ratio=round(ratio, 4),
            confidence="high" if ratio >= 0.8 else "review",
            crosses_shot_boundary=len(candidates) > 1,
        ))
    return output


def build_mapping(segments: list[dict[str, Any]],
                  breakdown: dict[str, Any]) -> dict[str, Any]:
    shots = breakdown.get("shots")
    if not isinstance(shots, list):
        raise ValueError("breakdown thiếu shots")
    matches = map_segments_to_shots(segments, shots)
    return {
        "schema": "voxdub.segment-shot-mapping.v1",
        "timing_changed": False,
        "segments_total": len(segments),
        "shots_total": len(shots),
        "matches": [item.to_dict() for item in matches],
        "unmatched_segments": [s.get("id", i + 1) for i, s in enumerate(segments)
                               if s.get("id", i + 1) not in {m.segment_id for m in matches}],
    }
