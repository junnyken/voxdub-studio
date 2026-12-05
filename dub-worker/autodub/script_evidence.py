"""Local evidence snapshots; caller data is inert, never instructions.

Media SHA-256 values are supplied by callers, never inferred or file-read here.
Text is stored exactly (including whitespace and Unicode normalization form);
JSON key order and numeric times are canonicalized, text bytes are not folded.
Reviewed means caller-declared review, not factual/legal/copy verification.
"""
from dataclasses import dataclass
import hashlib
import json
import math
import re
from collections.abc import Mapping

SCHEMA = "script-evidence-v1"
QUALITIES = frozenset({"declared", "missing", "unreviewed", "noisy", "reviewed"})
TYPES = frozenset({"transcript", "ocr", "shot"})


def _fields(value, required, optional=()):
    if not isinstance(value, Mapping):
        raise ValueError("expected object")
    if set(value) - set(required) - set(optional) or set(required) - set(value):
        raise ValueError("unknown or missing fields")


def _id(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("nonempty string ID required")
    return value


def _sha(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("lowercase SHA-256 required")
    return value


def _time(value):
    if type(value) not in (int, float):
        raise ValueError("numeric time required (not bool)")
    try:
        result = float(value)
    except OverflowError as exc:
        raise ValueError("finite time required") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError("finite nonnegative time required")
    return 0.0 if result == 0 else result


@dataclass(frozen=True)
class Source:
    source_id: str
    duration: float
    media_sha256: str | None = None

    def to_dict(self):
        data = {"source_id": self.source_id, "duration": self.duration}
        if self.media_sha256 is not None:
            data["media_sha256"] = self.media_sha256
        return data


@dataclass(frozen=True)
class EvidenceRecord:
    record_id: str
    source_id: str
    type: str
    start: float
    end: float
    quality: str
    text: str | None = None
    source_sha256: str | None = None

    @property
    def useful_reviewed(self):
        """Eligible for downstream selection, never automatically verified."""
        return (self.quality == "reviewed" and self.source_sha256 is not None
                and self.text is not None and bool(self.text.strip()))

    def to_dict(self):
        data = {key: getattr(self, key) for key in
                ("record_id", "source_id", "type", "start", "end", "quality")}
        for key in ("text", "source_sha256"):
            if getattr(self, key) is not None:
                data[key] = getattr(self, key)
        return data


@dataclass(frozen=True)
class EvidenceBundle:
    sources: tuple[Source, ...]
    records: tuple[EvidenceRecord, ...]
    schema: str = SCHEMA

    def to_dict(self):
        return {"schema": self.schema,
                "sources": [s.to_dict() for s in self.sources],
                "records": [r.to_dict() for r in self.records]}

    @property
    def content_available(self):
        """Text exists, not a statement of accuracy or spoken-word availability."""
        return any(r.text is not None and r.text.strip() and r.quality != "missing"
                   for r in self.records)

    @property
    def reviewed_records(self):
        return tuple(r for r in self.records if r.useful_reviewed)

    @property
    def limitations(self):
        notes = ["Caller-supplied evidence; correctness and rights are not verified."]
        if not self.content_available:
            notes.append("Missing content: timeline alone does not establish video meaning.")
        if not any(r.type == "transcript" and r.text and r.text.strip()
                   and r.quality != "missing" for r in self.records):
            notes.append("Spoken words missing; OCR is not a transcript.")
        if any(s.media_sha256 is None for s in self.sources):
            notes.append("Media hash missing; source bytes cannot be bound for review.")
        if not self.reviewed_records:
            notes.append("No usable caller-reviewed text evidence.")
        return tuple(notes)


def build_evidence(sources, records=()):
    """Build a validated immutable snapshot from supplied source/record objects.

    Optional text/hash fields must be omitted when missing; explicit null fails.
    Records carry source/type/time/hash provenance. No IO or model is used.
    """
    return validate_evidence({"schema": SCHEMA, "sources": sources, "records": records})


def validate_evidence(value):
    """Return canonical bundle or raise ValueError, including snapshot tampering.

    A serialized snapshot may include snapshot_hash; it must match its payload.
    Record/source order is canonical by ID; input collection order is immaterial.
    """
    if isinstance(value, EvidenceBundle):
        value = value.to_dict()
    _fields(value, ("schema", "sources", "records"), ("snapshot_hash",))
    if value["schema"] != SCHEMA:
        raise ValueError("unknown evidence schema")
    if not isinstance(value["sources"], (list, tuple)) or not isinstance(value["records"], (list, tuple)):
        raise ValueError("sources and records must be arrays")
    sources = {}
    for item in value["sources"]:
        _fields(item, ("source_id", "duration"), ("media_sha256",))
        sid = _id(item["source_id"])
        if sid in sources:
            raise ValueError("duplicate source ID")
        duration = _time(item["duration"])
        if duration == 0:
            raise ValueError("positive source duration required")
        sha = _sha(item["media_sha256"]) if "media_sha256" in item else None
        sources[sid] = Source(sid, duration, sha)
    records = {}
    for item in value["records"]:
        _fields(item, ("record_id", "source_id", "type", "start", "end", "quality"),
                ("text", "source_sha256"))
        rid, sid = _id(item["record_id"]), _id(item["source_id"])
        if rid in records or sid not in sources:
            raise ValueError("duplicate record ID or unknown source")
        kind, quality = item["type"], item["quality"]
        if not isinstance(kind, str) or kind not in TYPES:
            raise ValueError("unknown evidence type")
        if not isinstance(quality, str) or quality not in QUALITIES:
            raise ValueError("unknown quality")
        start, end = _time(item["start"]), _time(item["end"])
        if end <= start or end > sources[sid].duration:
            raise ValueError("invalid record interval")
        text = item.get("text")
        if "text" in item and not isinstance(text, str):
            raise ValueError("text must be a string or omitted")
        if quality == "missing" and text is not None and text.strip():
            raise ValueError("missing quality cannot carry content")
        sha = _sha(item["source_sha256"]) if "source_sha256" in item else None
        if sha != sources[sid].media_sha256:
            raise ValueError("record hash must match source hash (or both omitted)")
        records[rid] = EvidenceRecord(rid, sid, kind, start, end, quality, text, sha)
    bundle = EvidenceBundle(tuple(sources[k] for k in sorted(sources)),
                            tuple(records[k] for k in sorted(records)))
    if "snapshot_hash" in value:
        expected = _sha(value["snapshot_hash"])
        if expected != _digest(bundle):
            raise ValueError("snapshot hash mismatch")
    return bundle


def _digest(bundle):
    payload = json.dumps(bundle.to_dict(), ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def evidence_hash(value):
    """SHA-256 of validated canonical snapshot, not a hash of media bytes."""
    return _digest(validate_evidence(value))
