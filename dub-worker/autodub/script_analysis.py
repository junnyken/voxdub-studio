"""Heuristic-first analysis of video narrative structure.

This is an evidence report, not an LLM claim. It only labels a role when there
is a measurable signal in transcript/timeline; otherwise it returns unknown.
It never invents product claims or copied source wording.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any


_QUESTION = re.compile(r"[?？]")
_CTA = re.compile(r"\b(mua|đặt|đăng ký|liên hệ|xem ngay|thử ngay|bấm|nhắn tin|follow|subscribe|buy|shop|click)\b", re.I)
_PROOF = re.compile(r"\b(chứng minh|bằng chứng|kết quả|test|thử|review|đo|so sánh|proof|before|after|trước|sau)\b", re.I)
_PROBLEM = re.compile(r"\b(lỗi|vấn đề|khó|tệ|đau|sợ|lo|không thể|không có|problem|pain|wrong)\b", re.I)
_EMOTION = re.compile(r"!|ôi|wow|bất ngờ|kinh ngạc|wow|shock", re.I)


def _text(segment: dict[str, Any]) -> str:
    for key in ("text", "text_original", "text_vi", "text_en"):
        if str(segment.get(key) or "").strip():
            return str(segment[key]).strip()
    return ""


def _role(text: str, position: float, duration_s: float) -> str:
    if not text:
        return "unknown"
    if position <= 0.2 and (_QUESTION.search(text) or _EMOTION.search(text) or len(text.split()) < 12):
        return "hook"
    if _CTA.search(text) or position >= 0.8 and len(text.split()) < 20:
        return "cta"
    if _PROOF.search(text):
        return "proof"
    if _PROBLEM.search(text) or _QUESTION.search(text):
        return "problem"
    return "explanation"


def analyze_script(segments: list[dict[str, Any]] | None,
                   shots: list[dict[str, Any]], *, source_path: str = "") -> dict[str, Any]:
    segments = segments or []
    duration = max((float(s.get("end", 0) or 0) for s in shots), default=0.0)
    rows = []
    roles = Counter()
    words = 0
    for index, segment in enumerate(segments):
        text = _text(segment)
        start = float(segment.get("start", 0) or 0)
        end = float(segment.get("end", start) or start)
        position = start / duration if duration else (index / max(1, len(segments)))
        role = _role(text, position, duration)
        roles[role] += 1
        words += len(text.split())
        rows.append({"segment_id": segment.get("id", index + 1), "start": start,
                     "end": end, "role": role, "text": text})
    shot_durations = [float(s.get("end", 0)) - float(s.get("start", 0)) for s in shots]
    return {
        "schema": "voxdub.script-analysis.v1",
        "source": source_path,
        "transcript_available": bool(segments),
        "evidence_mode": "heuristic" if segments else "timeline_only",
        "duration_s": round(duration, 3),
        "summary": {
            "segments": len(segments), "shots": len(shots), "words": words,
            "roles": dict(roles),
            "average_shot_duration_s": round(sum(shot_durations) / len(shot_durations), 3) if shot_durations else 0,
            "shot_cuts_per_minute": round(len(shots) / duration * 60, 3) if duration else 0,
        },
        "structure": {
            "hook": [r for r in rows if r["role"] == "hook"],
            "problem": [r for r in rows if r["role"] == "problem"],
            "proof": [r for r in rows if r["role"] == "proof"],
            "cta": [r for r in rows if r["role"] == "cta"],
        },
        "segments": rows,
        "visual_strategy": {
            "shot_count": len(shots),
            "average_shot_duration_s": round(sum(shot_durations) / len(shot_durations), 3) if shot_durations else 0,
            "needs_review": not bool(shots),
        },
        "limitations": (["Không có transcript; chưa kết luận hook/problem/proof/CTA"]
                        if not segments else ["Heuristic chưa thay thế review nghiệp vụ"]),
    }
