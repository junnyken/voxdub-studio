"""Convert a passed rea-video breakdown into a safe timeline.

This module deliberately refuses to return an auto-sync timeline until a
human-labeled benchmark gate has passed.  It is therefore usable by preview
and reporting now, while production dubbing remains unchanged until evidence
exists.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

from autodub.shot_benchmark import read_passed_gate


@dataclass(frozen=True)
class ShotInterval:
    shot_id: str
    start_s: float
    end_s: float
    duration_s: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _intervals(breakdown: dict[str, Any]) -> list[ShotInterval]:
    shots = breakdown.get("shots")
    if not isinstance(shots, list) or not shots:
        raise ValueError("breakdown.json thiếu shots")
    result: list[ShotInterval] = []
    previous_end = 0.0
    for index, shot in enumerate(shots, 1):
        try:
            start = float(shot["start"])
            end = float(shot["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"shot {index} thiếu start/end hợp lệ") from exc
        if start < previous_end - 0.01 or end <= start:
            raise ValueError(f"shot {index} có timeline không hợp lệ")
        result.append(ShotInterval(str(shot.get("id") or f"shot_{index:03d}"),
                                   start, end, end - start))
        previous_end = end
    return result


def build_auto_sync_timeline(breakdown: dict[str, Any], gate_path: str) -> dict[str, Any]:
    """Return a timeline only when the persisted benchmark gate passed."""
    gate = read_passed_gate(gate_path)
    intervals = _intervals(breakdown)
    return {
        "schema": "voxdub.shot-timeline.v1",
        "auto_sync": True,
        "benchmark_gate": gate,
        "shots": [item.to_dict() for item in intervals],
    }


def build_preview_timeline(breakdown: dict[str, Any]) -> dict[str, Any]:
    """Return a review-only timeline without enabling production auto-sync."""
    intervals = _intervals(breakdown)
    return {
        "schema": "voxdub.shot-timeline.v1",
        "auto_sync": False,
        "review_only": True,
        "shots": [item.to_dict() for item in intervals],
    }
