"""Validate and summarize real A/B platform observations."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


NUMERIC = ("impressions", "views", "watch_time_s", "completion_rate", "ctr", "conversions")


def validate_manifest(data: dict[str, Any]) -> list[str]:
    errors=[]
    if data.get("schema") != "voxdub.ab-measurement.v1": errors.append("schema không hợp lệ")
    variants=data.get("variants") or []
    if len(variants)<2: errors.append("cần ít nhất 2 variant")
    for v in variants:
        obs=v.get("observations")
        if obs is None: continue
        for key in NUMERIC:
            if key in obs:
                try:
                    value=float(obs[key])
                    if value < 0: errors.append(f"{v.get('id')}: {key} âm")
                except (TypeError,ValueError): errors.append(f"{v.get('id')}: {key} không phải số")
        if float(obs.get("completion_rate",0) or 0)>1: errors.append(f"{v.get('id')}: completion_rate phải 0..1")
        if float(obs.get("ctr",0) or 0)>1: errors.append(f"{v.get('id')}: ctr phải 0..1")
        if "views" in obs and "impressions" in obs and float(obs["views"])>float(obs["impressions"]):
            errors.append(f"{v.get('id')}: views lớn hơn impressions")
    return errors


def summarize_manifest(path: str) -> dict[str, Any]:
    data=json.loads(Path(path).read_text(encoding="utf-8"))
    errors=validate_manifest(data)
    observed=[v for v in data.get("variants",[]) if v.get("observations") is not None]
    result={"schema":"voxdub.ab-summary.v1","status":"blocked" if errors or len(observed)<2 else "ready_for_review",
            "observed_variants":len(observed),"total_variants":len(data.get("variants",[])),"errors":errors}
    if len(observed)>=2 and not errors:
        result["comparison"]=[{"id":v["id"],"observations":v["observations"]} for v in observed]
    return result
