"""Observations of the actual PCM merge, separate from timing/gate evidence."""
import hashlib
import math
import os
import wave

SCHEMA = "autodub.merge-evidence.v1"


def fingerprint(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class MergeMeasurement:
    def __init__(self, evidence, segments, output_path):
        self.evidence = evidence
        self.rows = {}
        evidence.clear()
        evidence.update(schema=SCHEMA, source="actual_merge_pcm_writes",
                        status="incomplete", blockers=["merge_not_finished"],
                        scope="dub_segment_pcm_placement_in_merge_wav",
                        output_path=os.path.abspath(output_path),
                        pcm_output_valid=False, segments_total=len(segments),
                        segments_measured=0, segments=[])
        ids = [seg.get("id") for seg in segments]
        self.unique = all(type(i) in (str, int) for i in ids) and len(set(
            (type(i).__name__, str(i)) for i in ids)) == len(ids)
        for seg in segments:
            start = seg.get("start")
            try:
                start = float(start)
                valid = math.isfinite(start)
            except (TypeError, ValueError, OverflowError):
                valid = False
            row = dict(id=seg.get("id"), placement_start_s=start if valid else None,
                       status="not_decoded" if valid else "invalid_start",
                       decoded_resampled_frames=None, placement_offset_frames=None,
                       applied_ranges=[], mixed_frames=0)
            evidence["segments"].append(row)
            self.rows[id(seg)] = row

    def finish(self, path, rate, channels, total_frames):
        evidence = self.evidence
        evidence.update(sample_rate=rate, channels=channels,
                        mix_start_frame=0, mix_end_frame=total_frames)
        # Read PCM payload too: a plausible WAV header alone is insufficient.
        try:
            with wave.open(path, "rb") as stream:
                valid = (stream.getframerate() == rate and stream.getnchannels() == channels
                         and stream.getsampwidth() == 2 and stream.getcomptype() == "NONE"
                         and stream.getnframes() == total_frames and total_frames > 0)
                size = 0
                while chunk := stream.readframes(65536):
                    size += len(chunk)
                valid = valid and size == total_frames * channels * 2
            evidence["pcm_output_valid"] = valid
            if valid:
                evidence["output_sha256"] = fingerprint(path)
        except (OSError, wave.Error, EOFError):
            pass
        for row in evidence["segments"]:
            count = row["decoded_resampled_frames"]
            start = row["placement_offset_frames"]
            if count is None or start is None:
                continue
            lo, hi = max(0, start), min(total_frames, start + count)
            expected = max(0, hi - lo)
            row.update(left_clipped_frames=min(count, max(0, -start)),
                       right_clipped_frames=min(count, max(0, start + count - total_frames)))
            ranges = row["applied_ranges"]
            consistent = (count > 0 and row["mixed_frames"] == expected
                          and (not ranges if expected == 0 else
                               ranges[0]["mix_start_frame"] == lo
                               and ranges[-1]["mix_end_frame"] == hi
                               and all(a["mix_end_frame"] == b["mix_start_frame"]
                                       for a, b in zip(ranges, ranges[1:]))))
            row["status"] = "measured" if consistent else "inconsistent_or_empty_decode"
        evidence["segments_measured"] = sum(
            row["status"] == "measured" for row in evidence["segments"])
        evidence["blockers"] = []
        if not self.unique:
            evidence["blockers"].append("duplicate_ids_or_inconsistent_decode")
        if not evidence["pcm_output_valid"]:
            evidence["blockers"].append("invalid_pcm_output")
        if not evidence["segments_total"]:
            evidence["blockers"].append("no_segments")
        if evidence["segments_measured"] != evidence["segments_total"]:
            evidence["blockers"].append("segments_unmeasured_or_inconsistent")
        if (self.unique and evidence["pcm_output_valid"] and evidence["segments_total"] > 0
                and evidence["segments_measured"] == evidence["segments_total"]):
            evidence["status"] = "complete"


def same_merge_output(evidence, path, segments):
    """Bind persisted observations to this exact output and segment order."""
    if not isinstance(evidence, dict) or evidence.get("schema") != SCHEMA:
        return False
    rows = evidence.get("segments")
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return False
    try:
        starts = [float(s.get("start")) for s in segments]
    except (TypeError, ValueError, OverflowError):
        return False
    if (evidence.get("output_path") != os.path.abspath(path)
            or [r.get("id") for r in rows]
            != [s.get("id") for s in segments]
            or [r.get("placement_start_s") for r in rows]
            != starts):
        return False
    try:
        return evidence.get("output_sha256") == fingerprint(path)
    except OSError:
        return False
