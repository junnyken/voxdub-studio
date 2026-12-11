"""Versioned, narrow evidence contract; no media IO or gate thresholds.

v1 covers WAV-header input durations and uncompressed placement arithmetic.
It does not attest synthesis quality, speech presence, final mix or sync.
Missing legacy provenance is unknown, even when every metric is zero.
"""
import math

SCHEMA = "autodub.timing-evidence.v1"
SOURCE = "input_wav_headers_uncompressed_placement"
COUNTS = ("segments_shifted", "segments_compressed", "segments_overlapped")
SECONDS = ("max_shift_s", "total_overlap_s")


def finite_nonnegative(value):
    return (type(value) in (int, float)
            and (type(value) is int or math.isfinite(value)) and value >= 0)


def timing_evidence_complete(timing, evidence, total, segment_ids=None):
    """Fail closed on missing, partial, inconsistent or unknown-v1 evidence."""
    if not isinstance(evidence, dict):
        return False
    if (evidence.get("schema") != SCHEMA or evidence.get("source") != SOURCE
            or evidence.get("status") != "complete" or total <= 0):
        return False
    for key in ("segments_total", "segments_measured"):
        if type(evidence.get(key)) is not int or evidence[key] != total:
            return False
    ids = evidence.get("segment_ids")
    if (not isinstance(ids, list) or len(ids) != total
            or any(type(i) not in (int, str) for i in ids)
            or len(set(ids)) != total
            or (segment_ids is not None and ids != segment_ids)):
        return False
    if type(timing.get("segments_total")) is not int or timing["segments_total"] != total:
        return False
    for key in COUNTS:
        if type(timing.get(key)) is not int or not 0 <= timing[key] <= total:
            return False
    if timing["segments_compressed"] != 0:
        return False
    if any(not finite_nonnegative(timing.get(key)) for key in SECONDS):
        return False
    rows = timing.get("details")
    if not isinstance(rows, list):
        return False
    seen = set()
    shifts, overlaps = [], []
    for row in rows:
        if not isinstance(row, dict):
            return False
        ident = row.get("id")
        if type(ident) not in (int, str) or ident not in ids or ident in seen:
            return False
        seen.add(ident)
        if "atempo" in row:
            return False
        for key, values in (("shift_s", shifts), ("overlap_prev_s", overlaps)):
            if key in row:
                if not finite_nonnegative(row[key]) or row[key] == 0:
                    return False
                values.append(row[key])
    return (len(shifts) == timing["segments_shifted"]
            and len(overlaps) == timing["segments_overlapped"]
            and max(shifts, default=0) == timing["max_shift_s"]
            # Each detail and aggregate is rounded separately to milliseconds.
            and abs(sum(overlaps) - timing["total_overlap_s"])
            <= (len(overlaps) + 1) * 0.0005)


POSTPROCESS_SCHEMA = "autodub.timing-evidence.v2"


def postprocess_measurements(ids, placements, durations, outcomes, gap):
    """WAV-header measurements only; never gate certification.

    Merge resamples decoded audio (with a pydub fallback), quantizes starts
    and clips at mix boundaries. Decoded frame counts remain unmeasured.
    This does not attest final mux sync, speech or linguistic quality.
    Planned report metrics remain separate from these measured rows.
    """
    rows, measured = [], 0
    previous_end, prefix_known = 0.0, True
    for ident, placement, duration, outcome in zip(ids, placements, durations, outcomes):
        start = placement.get("start")
        known = finite_nonnegative(duration) and finite_nonnegative(start)
        end = start + duration if known else None
        known = known and finite_nonnegative(end)
        overlap = None
        if known and prefix_known and finite_nonnegative(gap):
            overlap = max(0.0, previous_end + gap - start) if rows else 0.0
        rows.append({"id": ident, "output_status": outcome,
                     "wav_duration_s": duration if finite_nonnegative(duration) else None,
                     "placement_start_s": start if finite_nonnegative(start) else None,
                     "wav_end_s": end if known else None,
                     "overlap_prev_with_gap_s": overlap})
        measured += int(known)
        prefix_known = prefix_known and known
        if known:
            previous_end = max(previous_end, end)
    return {"schema": POSTPROCESS_SCHEMA,
            "source": "postprocess_wav_headers_before_merge", "status": "incomplete",
            "blocker": "merge_resampled_frame_counts_and_boundaries_unmeasured",
            "segments_total": len(ids), "segments_measured": measured,
            "segment_ids": list(ids), "min_gap_s": gap if finite_nonnegative(gap) else None,
            "postprocess_probes": rows}
