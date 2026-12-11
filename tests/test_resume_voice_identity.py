"""Voice resume regressions: temporary artifacts and engine stubs only."""
import pytest

from autodub.config import Settings
from autodub.languages import get_target
from autodub.pipeline import DubPipeline
from autodub.speech import tts
from autodub.speech.tts import voices, capcut_catalog


@pytest.fixture
def catalog(monkeypatch):
    rows = {"A": {"voice_type": "id-a", "resource_id": "r"},
            "B": {"voice_type": "id-b", "resource_id": "r"}}
    monkeypatch.setattr(voices, "catalog", lambda settings, target=None: [
        voices.Voice(name=n) for n in rows])
    monkeypatch.setattr(capcut_catalog, "lookup", lambda name, lang: rows.get(name))
    return rows


@pytest.mark.parametrize("change", ["main", "override", "remove_override", "catalog_id"])
def test_resume_voice_change_invalidates_derived_audio(tmp_path, catalog, change):
    pipeline = DubPipeline(Settings())
    seg_dir = tmp_path / "segments"
    seg_dir.mkdir()
    original = tmp_path / "original.wav"
    original.write_bytes(b"original media")
    note = seg_dir / "user.txt"
    note.write_text("keep")
    segments = [{"id": 1, "voice": "B"}]
    def ensure(voice):
        pipeline._ensure_render_mode(str(tmp_path), str(seg_dir), get_target("vi"), voice, segments)
    ensure("A")
    wav = seg_dir / "0001.wav"
    wav.write_bytes(b"cached")
    ensure("A")
    assert wav.read_bytes() == b"cached"
    if change == "override":
        segments[0]["voice"] = "A"
    elif change == "remove_override":
        segments[0].pop("voice")
    elif change == "catalog_id":
        catalog["B"]["voice_type"] = "replacement-id"
    ensure("B" if change == "main" else "A")
    assert not wav.exists()
    assert original.read_bytes() == b"original media"
    assert note.read_text() == "keep"
    # Failed/cancelled render leaves the marker ready for a retry.
    ensure("B" if change == "main" else "A")
    wav.write_bytes(b"retry")
    ensure("B" if change == "main" else "A")
    assert wav.read_bytes() == b"retry"


def test_label_rename_same_engine_id_keeps_audio(tmp_path, catalog):
    pipeline = DubPipeline(Settings())
    seg_dir = tmp_path / "segments"
    seg_dir.mkdir()
    pipeline._ensure_render_mode(str(tmp_path), str(seg_dir), get_target("vi"), "A")
    wav = seg_dir / "0001.wav"
    wav.write_bytes(b"cached")
    catalog["New label"] = catalog.pop("A")
    pipeline._ensure_render_mode(str(tmp_path), str(seg_dir), get_target("vi"), "New label")
    assert wav.read_bytes() == b"cached"


def test_synth_cache_target_and_resolved_id(monkeypatch, catalog):
    created = []
    def factory(target, settings, voice):
        result = object()
        created.append((target.code, voice, result))
        return result
    monkeypatch.setattr(tts, "get_synthesizer", factory)
    cache = tts.SynthCache()
    settings = Settings()
    vi, en = get_target("vi"), get_target("en")
    first = cache.get(vi, settings, "A")
    assert cache.get(vi, settings, "A") is first
    assert cache.get(en, settings, "A") is not first
    catalog["A"]["voice_type"] = "new-id"
    assert cache.get(vi, settings, "A") is not first
    assert len(created) == 3


def test_synth_cache_resolves_in_target_catalog(monkeypatch):
    monkeypatch.setattr(voices, "catalog", lambda settings, target=None: [
        voices.Voice("English" if target and target.code == "en-US" else "Vietnamese")])
    monkeypatch.setattr(capcut_catalog, "lookup", lambda name, lang: None)
    monkeypatch.setattr(tts, "get_synthesizer", lambda target, settings, voice: voice)
    assert tts.SynthCache().get(get_target("en"), Settings(), "English") == "English"
