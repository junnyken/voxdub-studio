"""Container/stream observations only; never semantic A/V alignment evidence."""
import math
import os

from autodub.media.merge_evidence import fingerprint
from autodub.media.render_quality import _probe


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def capture_inputs(video_path, audio_path):
    """Capture exact mux inputs BEFORE invoking the producer."""
    result = {}
    for role, path in (("video", video_path), ("audio", audio_path)):
        try:
            result[role] = dict(path=os.path.abspath(path), sha256=fingerprint(path),
                                probe=_probe(path))
            if result[role]["sha256"] != fingerprint(path):
                # A probe from another file version cannot support this identity.
                result[role].pop("sha256", None)
        except OSError:
            result[role] = dict(path=os.path.abspath(path), probe={"ok": False})
    return result


def final_mux_evidence(output_path=None, *, inputs=None, skip_video=False,
                       timeline_ambiguous=False):
    """Compare stream headers with captured inputs, with fixed bounded tolerances.

    150ms duration / 100ms start-offset allowances cover small AAC/frame rounding
    in common files; these are diagnostic bounds, not calibrated sync thresholds.
    Hashes establish file identity, not decoded audio equivalence or speech presence.
    """
    evidence = dict(schema="autodub.final-mux-evidence.v1", status="incomplete",
                    scope="technical_container_stream_consistency",
                    unevaluated=["semantic_av_sync", "segment_placement", "speaker_identity",
                                 "translation", "naturalness", "decoded_audio_equivalence"],
                    tolerances_s=dict(duration=0.15, start_offset=0.10), blockers=[],
                    inputs=inputs or {})
    if skip_video:
        evidence["status"] = "not_applicable"
        return evidence
    blockers = evidence["blockers"]
    try:
        before = fingerprint(output_path)
        observed = _probe(output_path)
        evidence["output"] = dict(path=os.path.abspath(output_path), sha256=before,
                                  probe=observed)
        if before != fingerprint(output_path):
            blockers.append("output_changed_during_probe")
    except (OSError, TypeError):
        blockers.append("missing_or_unreadable_output")
        return evidence
    if not observed.get("ok"):
        blockers.append("output_unprobeable")
        return evidence
    if timeline_ambiguous:
        blockers.append("speed_or_retime_timeline_unverified")
    comparisons = evidence["comparisons"] = {}
    for role in ("video", "audio"):
        source = (inputs or {}).get(role, {})
        try:
            stable = source.get("sha256") == fingerprint(source["path"])
        except (OSError, KeyError, TypeError):
            stable = False
        if not stable or not source.get("probe", {}).get("ok"):
            blockers.append(role + "_input_identity_unverified")
        actual = [s for s in observed.get("streams", []) if s.get("codec_type") == role]
        expected = [s for s in source.get("probe", {}).get("streams", [])
                    if s.get("codec_type") == role]
        if len(actual) != 1 or len(expected) != 1:
            blockers.append(role + "_stream_missing_or_ambiguous")
            continue
        row = comparisons[role] = {}
        for field, tolerance in (("duration", 0.15), ("start_time", 0.10)):
            want, got = _number(expected[0].get(field)), _number(actual[0].get(field))
            # PCM WAV has a zero-based sample timeline, often no start_time tag.
            if (field == "start_time" and want is None and role == "audio"
                    and source.get("probe", {}).get("format", {}).get("format_name") == "wav"):
                want = 0.0
                row["source_start_basis"] = "wav_zero_based_sample_timeline"
            delta = got - want if want is not None and got is not None else None
            row[field] = dict(expected_s=want, observed_s=got, delta_s=delta,
                              within_tolerance=delta is not None and abs(delta) <= tolerance)
            if delta is None:
                blockers.append(role + "_" + field + "_unknown")
            elif abs(delta) > tolerance or (field == "duration" and min(want, got) <= 0):
                blockers.append(role + "_" + field + "_mismatch")
        if not actual[0].get("codec_name") or (role == "audio" and
                not _number(actual[0].get("sample_rate"))):
            blockers.append(role + "_codec_or_sample_rate_unknown")
    evidence["status"] = "consistent" if not blockers else "incomplete"
    return evidence
